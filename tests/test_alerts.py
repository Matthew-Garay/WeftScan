"""Visible alerts: title marker and taskbar flash for new devices, risk rises, hosts down."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from weftscan.actions import history
from weftscan.core.models import Device, Port, ScannerEvent

try:
    from weftscan.interface import settings as settings_module
    from weftscan.interface import ui
    from weftscan.interface.settings import Settings
    from weftscan.nettools.monitor import MonitorEvent
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class Alerts(unittest.TestCase):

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
        flash = mock.patch.object(ui, "flash_taskbar")
        self.flash = flash.start()
        self.addCleanup(flash.stop)
        # A withdrawn test window never has focus, like a minimised one.
        focus = mock.patch.object(self.app, "focus_displayof", return_value=None)
        focus.start()
        self.addCleanup(focus.stop)

    def tearDown(self):
        self.app.destroy()
        settings_module.SETTINGS_FILE = self._saved
        self._tmp.cleanup()

    def _scan(self, *devices):
        self.app._scanning = True
        self.app._last_range = "10.0.0.0/24"
        self.app._devices.clear()
        self.app._tree.clear()
        for device in devices:
            self.app._events.put(ScannerEvent("Device", device=device))
        self.app._events.put(ScannerEvent("Finished", ""))
        self.app._events.put(ScannerEvent(ui.WORKER_DONE))
        self.app._poll_queue()

    def test_first_scan_is_quiet_then_a_new_device_alerts(self):
        nas = Device(ip_address="10.0.0.9", mac_address="AA:00:00:00:00:09")
        self._scan(nas)
        self.flash.assert_not_called()
        self.assertEqual(self.app.title(), ui.APP_NAME)
        self._scan(nas, Device(ip_address="10.0.0.40", mac_address="AA:00:00:00:00:40"))
        self.flash.assert_called_once()
        self.assertTrue(self.app.title().startswith("(!) " + ui.APP_NAME))
        self.assertIn("1", self.app.title())

    def test_risk_rise_alerts(self):
        before = Device(ip_address="10.0.0.9", mac_address="AA:00:00:00:00:09", risk_score=0)
        after = Device(ip_address="10.0.0.9", mac_address="AA:00:00:00:00:09", risk_score=22,
                       open_ports=[Port(3389, "open")])
        folder = Path(self._tmp.name) / "history"
        history.save_scan([before], {"range": "10.0.0.0/24"}, folder=folder,
                          when=datetime(2026, 12, 1, 9))
        history.save_scan([after], {"range": "10.0.0.0/24"}, folder=folder,
                          when=datetime(2026, 12, 1, 10))
        self.assertEqual(self.app._risk_rises("10.0.0.0/24"), ["10.0.0.9"])
        self.assertEqual(self.app._risk_rises("192.168.1.0/24"), [])   # other range: no claim

    def test_focus_clears_the_marker(self):
        self.app._alert("2 new devices")
        self.assertTrue(self.app.title().startswith("(!)"))
        self.app._clear_alert()
        self.assertEqual(self.app.title(), ui.APP_NAME)

    def test_a_watched_host_going_down_alerts(self):
        self.app._monitor._events.put(MonitorEvent("down", "10.0.0.9", "NAS",
                                                   "NAS stopped responding", "alert"))
        with mock.patch.object(self.app._monitor, "bell"):
            self.app._monitor._refresh()
        self.flash.assert_called_once()
        self.assertIn("NAS", self.app.title())


if __name__ == "__main__":
    unittest.main()
