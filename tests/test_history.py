"""History of complete scans: saved as JSON, summarised for trends, kept bounded."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from weftscan.actions import history
from weftscan.core.models import Device, Port


def _devices(count, open_port=True):
    return [Device(ip_address=f"10.0.0.{i}", risk_score=50 if i == 1 else 0,
                   open_ports=[Port(80, "open" if open_port else "closed")])
            for i in range(1, count + 1)]


class History(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_round_trip_summary(self):
        path = history.save_scan(_devices(3), {"range": "10.0.0.0/24"}, folder=self.folder,
                                 when=datetime(2026, 12, 17, 9, 30, 0))
        self.assertEqual(path.name, "scan-20261217-093000.json")
        [summary] = history.load_history(folder=self.folder)
        self.assertEqual((summary.range, summary.total, summary.with_open_ports, summary.at_risk),
                         ("10.0.0.0/24", 3, 3, 1))
        self.assertEqual(summary.when, datetime(2026, 12, 17, 9, 30, 0))

    def test_oldest_first_and_limited(self):
        for minute in range(5):
            history.save_scan(_devices(minute + 1), {}, folder=self.folder,
                              when=datetime(2026, 12, 17, 9, minute))
        summaries = history.load_history(folder=self.folder, limit=3)
        self.assertEqual([s.total for s in summaries], [3, 4, 5])

    def test_retention_keeps_the_newest(self):
        for minute in range(5):
            history.save_scan(_devices(1), {}, folder=self.folder, keep=3,
                              when=datetime(2026, 12, 17, 9, minute))
        names = sorted(p.name for p in self.folder.glob("scan-*.json"))
        self.assertEqual(names, [f"scan-20261217-09{m:02d}00.json" for m in (2, 3, 4)])

    def test_two_scans_in_the_same_second_are_both_kept(self):
        when = datetime(2026, 12, 17, 9, 0, 0)
        history.save_scan(_devices(1), {}, folder=self.folder, when=when)
        history.save_scan(_devices(2), {}, folder=self.folder, when=when)
        self.assertEqual([s.total for s in history.load_history(folder=self.folder)], [1, 2])

    def test_unreadable_files_are_skipped(self):
        history.save_scan(_devices(2), {}, folder=self.folder, when=datetime(2026, 12, 17, 9, 0))
        (self.folder / "scan-20261217-100000.json").write_text("{broken", encoding="utf-8")
        self.assertEqual([s.total for s in history.load_history(folder=self.folder)], [2])

    def test_no_folder_means_no_history(self):
        self.assertEqual(history.load_history(folder=self.folder / "missing"), [])



try:
    from weftscan.core.models import ScannerEvent
    from weftscan.interface import settings as settings_module
    from weftscan.interface import ui
    from weftscan.interface.settings import Settings
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class WindowSavesCompleteScans(unittest.TestCase):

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
        settings_module.SETTINGS_FILE = self._saved
        self._tmp.cleanup()

    def _scan(self, outcome):
        self.app._scanning = True
        self.app._last_range = "10.0.0.0/24"
        for event in (ScannerEvent("Device", device=_devices(1)[0]),
                      ScannerEvent(outcome, ""), ScannerEvent(ui.WORKER_DONE)):
            self.app._events.put(event)
        self.app._poll_queue()

    def test_a_complete_scan_is_kept_and_a_cancelled_one_is_not(self):
        folder = Path(self._tmp.name) / "history"
        self._scan("Cancelled")
        self.assertEqual(list(folder.glob("scan-*.json")), [])
        self._scan("Finished")
        [summary] = history.load_history(folder=folder)
        self.assertEqual((summary.range, summary.total), ("10.0.0.0/24", 1))


if __name__ == "__main__":
    unittest.main()
