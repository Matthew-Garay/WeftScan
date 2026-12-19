"""Remote shut down / restart: the command, its error handling and a window that stays alive.

The bugs that started this file: the target was passed as ``\\ip`` with a
single backslash, which ``shutdown /m`` rejects, and the window waited for
``shutdown.exe`` on its own thread, frozen for up to 30 seconds.

No test touches the network or runs shutdown.exe: ``subprocess.run`` and
``remote_power`` are replaced by fakes, some of which block on an Event to
play a slow host.
"""

import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from weftscan.actions import menu
from weftscan.core.models import Device, Port

#: Upper bound for anything that must return "at once" (generous for slow CI).
QUICK = 0.5


class RemotePower(unittest.TestCase):
    """The command itself; subprocess.run is a fake."""

    def _run(self, action, **result):
        completed = mock.Mock(**{"returncode": 0, "stdout": "", "stderr": "", **result})
        with mock.patch.object(menu.sys, "platform", "win32"), \
                mock.patch.object(menu.subprocess, "run", return_value=completed) as run:
            outcome = menu.remote_power("192.168.1.5", action)
        return outcome, run.call_args

    def test_the_target_is_named_with_two_backslashes(self):
        (ok, _message), call = self._run("restart")
        self.assertTrue(ok)
        command = call.args[0]
        self.assertEqual(command[command.index("/m") + 1], r"\\192.168.1.5")

    def test_console_output_is_decoded_without_raising(self):
        # Spanish Windows prints accents in the OEM code page; strict decoding raised.
        _outcome, call = self._run("shutdown")
        self.assertEqual(call.kwargs.get("errors"), "replace")

    def test_failures_come_back_as_a_result(self):
        for error in (subprocess.TimeoutExpired("shutdown", 30), OSError("not found")):
            with mock.patch.object(menu.sys, "platform", "win32"), \
                    mock.patch.object(menu.subprocess, "run", side_effect=error):
                ok, message = menu.remote_power("192.168.1.5", "shutdown")
            self.assertFalse(ok, error)
            self.assertTrue(message, error)

    def test_a_refusal_from_shutdown_exe_is_reported(self):
        (ok, message), _call = self._run("shutdown", returncode=5, stderr="Access is denied.")
        self.assertEqual((ok, message), (False, "Access is denied."))


class RemotePowerAsync(unittest.TestCase):
    """The worker-thread helper; remote_power is a fake that can be held back."""

    def test_the_caller_gets_control_back_while_the_command_runs(self):
        release, done = threading.Event(), threading.Event()
        seen = {}

        def slow_power(ip, action, **_kwargs):
            seen["thread"] = threading.current_thread()
            release.wait(5)                                  # a host that takes its time
            return True, f"{action} sent to {ip}"

        def on_complete(result):
            seen["result"] = result
            done.set()

        with mock.patch.object(menu, "remote_power", side_effect=slow_power):
            started = time.monotonic()
            thread = menu.remote_power_async("10.0.0.5", "restart", on_complete)
            self.assertLess(time.monotonic() - started, QUICK)
            self.assertTrue(thread.is_alive())              # still waiting on the host
            self.assertNotIn("result", seen)                # and nothing reported yet
            release.set()
            self.assertTrue(done.wait(2))
        self.assertIsNot(seen["thread"], threading.current_thread())
        self.assertEqual(seen["result"], (True, "restart sent to 10.0.0.5"))

    def test_options_reach_remote_power(self):
        done = threading.Event()
        with mock.patch.object(menu, "remote_power", return_value=(True, "")) as power:
            menu.remote_power_async("10.0.0.5", "shutdown", lambda _r: done.set(), delay=60)
            self.assertTrue(done.wait(2))
        power.assert_called_once_with("10.0.0.5", "shutdown", delay=60)


try:
    from weftscan.interface import settings as settings_module
    from weftscan.interface import device_actions, ui
    from weftscan.interface.settings import Settings
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False

POWER_LABELS = ("Shut down…", "Restart…", "Cancel shutdown")


@unittest.skipUnless(_GUI, "the interface needs tkinter")
@unittest.skipUnless(sys.platform == "win32", "remote power is offered on Windows only")
class PowerKeepsTheWindowAlive(unittest.TestCase):
    """
    ScannerApp._power with a fake remote_power.

    The result reaches the window through ScannerApp._call_soon, whose queue
    the window drains in _poll_queue, the callback it keeps scheduled with
    after(). The tests call _poll_queue the same way, so no mainloop runs.
    """

    IP = "10.0.0.5"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._saved = settings_module.SETTINGS_FILE
        settings_module.SETTINGS_FILE = Path(self._tmp.name) / "settings.json"
        try:
            self.app = ui.ScannerApp(settings=Settings())
        except Exception as exc:  # pragma: no cover - CI without a display
            settings_module.SETTINGS_FILE = self._saved
            self._tmp.cleanup()
            self.skipTest(f"no display: {exc}")
        self.app.withdraw()
        # A Windows host: SMB open is what makes the power commands available.
        self.app._on_device_event(Device(ip_address=self.IP, mac_address="AA:BB:CC:00:00:05",
                                         open_ports=[Port(445, "open")]))
        self.release = threading.Event()
        self.result = (True, "Restart sent to 10.0.0.5 in 30 s")
        patches = (
            mock.patch.object(menu, "remote_power", self._slow_power),
            mock.patch.object(ui.messagebox, "askyesno", return_value=True),
            mock.patch.object(ui.messagebox, "showerror"),
        )
        _power, _ask, self.showerror = (p.start() for p in patches)
        for patch in patches:
            self.addCleanup(patch.stop)

    def tearDown(self):
        self.release.set()                       # never leave a worker waiting
        self.app.destroy()
        settings_module.SETTINGS_FILE = self._saved
        self._tmp.cleanup()

    def _slow_power(self, ip, action, **_kwargs):
        self.release.wait(5)
        return self.result

    def _power_states(self) -> dict[str, str]:
        """State of each power command in the device's context menu, as built now."""
        context = ui.tk.Menu(self.app, tearoff=0)
        self.app._fill_device_menu(context, [self.IP])
        power = self.app.nametowidget(context.entrycget(context.index(ui.tr("Power")), "menu"))
        return {label: power.entrycget(power.index(ui.tr(label)), "state")
                for label in POWER_LABELS}

    def _drain_until_done(self) -> None:
        for _ in range(100):
            self.app._poll_queue()
            if self.IP not in self.app._power_busy:
                return
            time.sleep(0.02)
        self.fail("the result never reached the window")

    def _start(self, action="restart") -> None:
        started = time.monotonic()
        self.app._power(self.IP, action)
        self.assertLess(time.monotonic() - started, QUICK, "the window waited for shutdown.exe")

    def test_controls_are_disabled_while_running_and_restored_after(self):
        self.assertEqual(set(self._power_states().values()), {"normal"})
        self._start()
        self.assertEqual(set(self._power_states().values()), {"disabled"})
        self.assertIn(self.IP, self.app._status_label.cget("text"))      # "Sending…"
        self.release.set()
        self._drain_until_done()
        self.assertEqual(set(self._power_states().values()), {"normal"})

    def test_a_slow_success_ends_with_its_message_in_the_status_bar(self):
        self._start()
        self.app._poll_queue()                          # nothing to deliver yet
        self.assertIn(self.IP, self.app._power_busy)
        self.release.set()
        self._drain_until_done()
        self.assertEqual(self.app._status_label.cget("text"), self.result[1])
        self.showerror.assert_not_called()

    def test_a_failure_is_shown_and_the_controls_come_back(self):
        self.result = (False, "Access is denied.")
        self._start("shutdown")
        self.release.set()
        self._drain_until_done()
        self.showerror.assert_called_once()
        self.assertIn("Access is denied.", self.showerror.call_args.args[1])
        self.assertEqual(set(self._power_states().values()), {"normal"})

    def test_a_second_click_while_running_starts_nothing(self):
        with mock.patch.object(device_actions, "remote_power_async") as launch, \
                mock.patch.object(menu, "remote_power") as power:
            self.app._power_busy.add(self.IP)
            self.app._power(self.IP, "restart")
        launch.assert_not_called()
        power.assert_not_called()


if __name__ == "__main__":
    unittest.main()
