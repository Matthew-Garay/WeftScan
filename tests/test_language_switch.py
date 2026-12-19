"""Changing the interface language without restarting and without losing state.

Settings › Language used to save the choice and restart the program, which
stopped the monitor and dropped the results. The window now rebuilds its
widgets in place; these tests pin what must survive the rebuild.
"""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from weftscan import i18n

try:
    from weftscan.interface import theme
    from weftscan.interface.monitor_tab import MonitorTab
    from weftscan.interface.tools_tab import ToolsTab
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class TabTestCase(unittest.TestCase):

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover - CI without a display
            self.skipTest(f"no display: {exc}")
        self.root.withdraw()
        theme.setup_style(self.root)
        self.icons = theme.Icons()

    def tearDown(self):
        i18n.set_language("en")
        self.root.destroy()


class MonitorHandover(TabTestCase):

    def test_engine_log_and_hosts_survive(self):
        old = MonitorTab(self.root, self.icons)
        old.add_host("10.0.0.9", label="NAS", start=False, category="storage")
        old._log_line("first check")
        state = old.handover()
        old_job = old._job
        old.destroy()

        new = MonitorTab(self.root, self.icons, state=state)
        try:
            self.assertIs(new.monitor, state["monitor"])
            self.assertIs(new._events, state["events"])
            self.assertEqual([row["ip"] for row in new.monitor.snapshot()], ["10.0.0.9"])
            self.assertEqual(new._categories, {"10.0.0.9": "storage"})
            self.assertIn("first check", new._log.get("1.0", "end"))
            # The destroyed tab's refresh job must not fire on dead widgets.
            self.assertNotIn(old_job, self.root.tk.call("after", "info"))
        finally:
            new.shutdown()


class ToolsHandover(TabTestCase):

    def test_running_tool_reports_to_the_new_tab(self):
        from weftscan.nettools.tools import ToolResult

        old = ToolsTab(self.root)
        old.select_tool("Subnet calculator")
        old._write("earlier output\n")
        old._running = True                       # a tool still working in its thread
        state = old.handover()
        old.destroy()

        new = ToolsTab(self.root, state=state)
        self.assertEqual(new._tool.name, "Subnet calculator")
        self.assertTrue(new.running)
        self.assertIn("earlier output", new.console_text())
        tool = new._tool
        state["results"].put((tool, ToolResult(name=tool.name, output="late result"), 0.1))
        new._poll()
        self.assertIn("late result", new.console_text())
        self.assertFalse(new.running)
        new.destroy()


try:
    from unittest import mock

    from weftscan.core.models import Device, Port
    from weftscan.interface import settings as settings_module
    from weftscan.interface import ui
    from weftscan.interface.settings import Settings
except Exception:  # pragma: no cover - no tkinter, no interface
    pass


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class LiveSwitch(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._saved = settings_module.SETTINGS_FILE
        settings_module.SETTINGS_FILE = Path(self._tmp.name) / "settings.json"
        try:
            self.app = ui.ScannerApp(settings=Settings(last_range="10.0.0.0/24"))
        except Exception as exc:  # pragma: no cover - CI without a display
            settings_module.SETTINGS_FILE = self._saved
            self._tmp.cleanup()
            self.skipTest(f"no display: {exc}")
        self.app.withdraw()
        popen = mock.patch("subprocess.Popen")
        self.popen = popen.start()
        self.addCleanup(popen.stop)
        # The old code asked "restart now?"; a modal dialog would hang the test.
        ask = mock.patch.object(ui.messagebox, "askyesno", return_value=False)
        self.ask = ask.start()
        self.addCleanup(ask.stop)

    def tearDown(self):
        self.app.destroy()
        i18n.set_language("en")
        settings_module.SETTINGS_FILE = self._saved
        self._tmp.cleanup()

    def _switch(self, code):
        self.app._language_var.set(code)
        self.app._change_language()
        self.app.update_idletasks()

    def _first_menu(self) -> str:
        bar = self.app.nametowidget(self.app["menu"])
        first = next(i for i in range(bar.index("end") + 1) if bar.type(i) == "cascade")
        return bar.entrycget(first, "label")

    def _add(self, *ips):
        for ip in ips:
            self.app._events.put(ui.ScannerEvent("Device", device=Device(
                ip_address=ip, mac_address="AA:BB:CC:00:00:0" + ip[-1],
                open_ports=[Port(80, "open", "HTTP")])))
        self.app._poll_queue()

    def test_switch_relabels_without_restart(self):
        self.assertEqual(self._first_menu(), "File")
        self._switch("es")
        # Other pages run tools (the Wi-Fi page asks netsh); none may relaunch WeftScan.
        relaunches = [c for c in self.popen.call_args_list
                      if "weftscan" in " ".join(map(str, c.args[0] if c.args else []))]
        self.assertEqual(relaunches, [])
        self.assertEqual(self._first_menu(), "Archivo")
        self.assertEqual(self.app._summary_label.cget("text"),
                         "Presione Escanear para encontrar los dispositivos de su red.")
        self.assertEqual(self.app.settings.language, "es")

    def test_devices_selection_and_range_survive(self):
        self._add("10.0.0.2", "10.0.0.3")
        self.app._tree.select("10.0.0.3")
        self.app.update()
        self.app._range_entry.set("10.0.0.0/24")
        # As if typed: a typed range stops the automatic network detection, which
        # runs in the background and would otherwise put this PC's own LAN here.
        self.app._on_range_typed()
        self.app._filter_entry.insert(0, "10.0")
        self._switch("es")
        self.app.update()
        self.assertEqual(sorted(self.app._devices), ["10.0.0.2", "10.0.0.3"])
        self.assertEqual(self.app._tree.row_count(), 2)
        self.assertEqual(self.app._tree.get_selected_ips(), ["10.0.0.3"])
        self.assertEqual(self.app._detail.device.ip_address, "10.0.0.3")
        self.assertEqual(self.app._range_entry.get(), "10.0.0.0/24")
        self.assertEqual(self.app._filter_entry.get(), "10.0")

    def test_monitor_keeps_running_through_the_switch(self):
        engine = self.app._monitor.monitor
        self.app._monitor.add_host("10.0.0.9", start=False)
        self._switch("es")
        self.assertIs(self.app._monitor.monitor, engine)
        self.assertEqual([row["ip"] for row in engine.snapshot()], ["10.0.0.9"])

    def test_switch_twice_and_back_to_english(self):
        self._add("10.0.0.2")
        for code, label in (("es", "Archivo"), ("de", "Datei"), ("en", "File")):
            self._switch(code)
            self.assertEqual(self._first_menu(), label, code)
        self.assertEqual(self.app._tree.row_count(), 1)

    def test_during_a_scan_it_waits_for_the_end(self):
        self.app._scanning = True
        self._switch("es")
        self.assertEqual(self._first_menu(), "File")
        self.assertEqual(self.app._status_label.cget("text"),
                         i18n.tr("The new language will apply when the scan ends"))
        self.app._scan_started = 0.0
        self.app._outcome = "Stopped"
        self.app._scan_finished()
        self.assertEqual(self._first_menu(), "Archivo")


if __name__ == "__main__":
    unittest.main()
