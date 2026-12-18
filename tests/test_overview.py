"""The Overview page: tiles, breakdowns and the trend over the scan history."""

import tempfile
import unittest
from pathlib import Path

from weftscan import i18n
from weftscan.core.models import Device, Port, ScannerEvent

try:
    from weftscan.interface import settings as settings_module
    from weftscan.interface import ui
    from weftscan.interface.settings import Settings
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class Overview(unittest.TestCase):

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

    def tearDown(self):
        self.app.destroy()
        i18n.set_language("en")
        settings_module.SETTINGS_FILE = self._saved
        self._tmp.cleanup()

    def _scan(self, *devices):
        self.app._scanning = True
        self.app._last_range = "10.0.0.0/24"
        for device in devices:
            self.app._events.put(ScannerEvent("Device", device=device))
        self.app._events.put(ScannerEvent("Finished", ""))
        self.app._events.put(ScannerEvent(ui.WORKER_DONE))
        self.app._poll_queue()

    def _tile(self, key):
        return self.app._overview._tiles[key].cget("text")

    def test_empty_window_shows_zeros_and_no_trend(self):
        self.assertEqual(self._tile("devices"), "0")
        self.assertEqual(self.app._overview._trend._points, [])

    def test_tiles_breakdowns_and_trend_after_scans(self):
        printer = Device(ip_address="10.0.0.5", category="printer", vendor="HP Inc.",
                         open_ports=[Port(9100, "open")], risk_score=45)
        phone = Device(ip_address="10.0.0.6", category="phone")
        self._scan(printer, phone)
        self._scan(printer, phone)
        self.assertEqual((self._tile("devices"), self._tile("open"), self._tile("risk")),
                         ("2", "1", "1"))
        rows = dict((label, value) for label, value, _colour in
                    self.app._overview._charts["services"].rows)
        self.assertEqual(rows, {"9100 Raw-Print": 1})
        self.assertEqual([count for _when, count in self.app._overview._trend._points], [2, 2])

    def test_survives_a_language_switch(self):
        self._scan(Device(ip_address="10.0.0.7", category="router"))
        self.app._language_var.set("es")
        self.app._change_language()
        self.assertEqual(self._tile("devices"), "1")
        types = [label for label, _v, _c in self.app._overview._charts["types"].rows]
        self.assertEqual(types, ["Router"])


if __name__ == "__main__":
    unittest.main()
