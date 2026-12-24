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

    def test_a_file_is_read_once_until_it_changes(self):
        import os
        from unittest import mock
        path = history.save_scan(_devices(2), {}, folder=self.folder)
        with mock.patch.object(history, "load_json", wraps=history.load_json) as load:
            history.load_history(folder=self.folder)
            history.inventory(folder=self.folder)
            self.assertEqual(load.call_count, 1)
            history.export_json(_devices(5), path)               # rewritten in place
            os.utime(path, ns=(1, 1))
            self.assertEqual(history.load_history(folder=self.folder)[0].total, 5)
            self.assertEqual(load.call_count, 2)

    def test_inventory_follows_each_device_across_scans(self):
        nas = Device(ip_address="10.0.0.9", mac_address="aa:bb:cc:00:00:09")
        moved = Device(ip_address="10.0.0.20", mac_address="AA:BB:CC:00:00:09")
        phone = Device(ip_address="10.0.0.30")                      # no MAC: keyed by IP
        history.save_scan([nas, phone], {}, folder=self.folder, when=datetime(2026, 12, 1, 9))
        history.save_scan([nas], {}, folder=self.folder, when=datetime(2026, 12, 2, 9))
        history.save_scan([moved], {}, folder=self.folder, when=datetime(2026, 12, 3, 9))
        records = history.inventory(folder=self.folder)
        record = records["AA:BB:CC:00:00:09"]
        self.assertEqual((record.first_seen, record.last_seen, record.times_seen),
                         (datetime(2026, 12, 1, 9), datetime(2026, 12, 3, 9), 3))
        self.assertEqual(record.ips, ["10.0.0.9", "10.0.0.20"])
        self.assertEqual(record.device.ip_address, "10.0.0.20")      # the latest sighting
        self.assertEqual(records["10.0.0.30"].times_seen, 1)
        self.assertEqual(history.device_identity(phone), "10.0.0.30")

    def test_compare_two_scans(self):
        def dev(ip, mac, ports=(), risk=0):
            return Device(ip_address=ip, mac_address=mac, risk_score=risk,
                          open_ports=[Port(n, "open") for n in ports])
        before = [dev("10.0.0.1", "AA:00:00:00:00:01", (80, 22), risk=7),
                  dev("10.0.0.2", "AA:00:00:00:00:02"),
                  dev("10.0.0.3", "AA:00:00:00:00:03")]
        after = [dev("10.0.0.1", "aa:00:00:00:00:01", (80, 443, 3389), risk=22),
                 dev("10.0.0.3", "AA:00:00:00:00:03"),
                 dev("10.0.0.4", "AA:00:00:00:00:04")]
        diff = history.compare_scans(before, after)
        self.assertEqual([d.ip_address for d in diff.new], ["10.0.0.4"])
        self.assertEqual([d.ip_address for d in diff.gone], ["10.0.0.2"])
        self.assertEqual(diff.opened, {"10.0.0.1": [443, 3389]})
        self.assertEqual(diff.closed, {"10.0.0.1": [22]})
        self.assertEqual(diff.risk, {"10.0.0.1": (7, 22)})
        self.assertTrue(history.compare_scans(after, after).is_empty)

    def test_inventory_csv(self):
        import csv
        tv = Device(ip_address="10.0.0.79", mac_address="AA:00:00:00:00:79", category="tv",
                    vendor="Sony Corporation", model="BRAVIA 4K VH2")
        history.save_scan([tv], {}, folder=self.folder, when=datetime(2026, 12, 1, 9))
        history.save_scan([tv], {}, folder=self.folder, when=datetime(2026, 12, 2, 9))
        path = history.export_inventory(history.inventory(folder=self.folder),
                                        self.folder / "inventory", names={"AA:00:00:00:00:79": "Living room TV"},
                                        present={"AA:00:00:00:00:79"})
        rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
        self.assertEqual(path.suffix, ".csv")
        self.assertEqual(rows[0]["name"], "Living room TV")
        self.assertEqual((rows[0]["first_seen"], rows[0]["last_seen"], rows[0]["times_seen"]),
                         ("2026-12-01 09:00", "2026-12-02 09:00", "2"))
        self.assertEqual((rows[0]["ips"], rows[0]["in_last_scan"], rows[0]["model"]),
                         ("10.0.0.79", "yes", "BRAVIA 4K VH2"))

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

    def test_inventory_in_the_panel_and_unseen_devices_on_demand(self):
        nas = Device(ip_address="10.0.0.9", mac_address="AA:00:00:00:00:09")
        phone = Device(ip_address="10.0.0.30", mac_address="AA:00:00:00:00:30")
        self._scan_devices("Finished", nas, phone)
        self._scan_devices("Finished", nas)               # the phone went away
        self.app._on_device_selected("10.0.0.9")
        self.assertEqual(self.app._detail.value_of("Times seen"), "2")
        self.assertEqual(self.app._tree.row_count(), 1)
        self.app._show_unseen_var.set(True)
        self.app._apply_unseen()
        self.assertEqual(self.app._tree.row_count(), 2)
        self.app._on_device_selected("10.0.0.30")
        self.assertEqual(self.app._detail.value_of("Status"), "Not seen in this scan")
        self.app._show_unseen_var.set(False)
        self.app._apply_unseen()
        self.assertEqual(self.app._tree.row_count(), 1)

    def _scan_devices(self, outcome, *devices):
        self.app._scanning = True
        self.app._last_range = "10.0.0.0/24"
        self.app._devices.clear()
        self.app._tree.clear()
        for device in devices:
            self.app._events.put(ScannerEvent("Device", device=device))
        self.app._events.put(ScannerEvent(outcome, ""))
        self.app._events.put(ScannerEvent(ui.WORKER_DONE))
        self.app._poll_queue()

    def test_compare_dialog_lists_changes_between_two_saved_scans(self):
        from weftscan.interface.compare_dialog import CompareDialog
        folder = Path(self._tmp.name) / "history"
        empty = CompareDialog(self.app, folder)
        self.assertEqual(empty.rows, [])                      # explains, does not fail
        empty.destroy()
        nas = Device(ip_address="10.0.0.9", mac_address="AA:00:00:00:00:09")
        cam = Device(ip_address="10.0.0.40", mac_address="AA:00:00:00:00:40",
                     open_ports=[Port(554, "open")])
        self._scan_devices("Finished", nas)
        self._scan_devices("Finished", nas, cam)
        dialog = CompareDialog(self.app, folder)
        self.assertEqual([row[0] for row in dialog.rows], ["New"])
        self.assertIn("10.0.0.40", dialog.rows[0][1])
        dialog.destroy()

    def test_file_menu_exports_the_inventory(self):
        from unittest import mock
        target = Path(self._tmp.name) / "out" / "inventory.csv"
        with mock.patch.object(ui.messagebox, "showinfo") as info:
            self.app._export_inventory()                    # nothing saved yet: explains
        info.assert_called_once()
        self._scan_devices("Finished", Device(ip_address="10.0.0.9", mac_address="AA:00:00:00:00:09"))
        with mock.patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)):
            self.app._export_inventory()
        self.assertIn("AA:00:00:00:00:09", target.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()


class CsvSafety(unittest.TestCase):

    def test_a_hostile_device_name_is_not_a_formula_in_excel(self):
        import csv
        from weftscan.actions.exporter import export_csv
        from weftscan.core.models import csv_safe
        self.assertEqual(csv_safe('=HYPERLINK("http://x")'), '\'=HYPERLINK("http://x")')
        self.assertEqual((csv_safe("-"), csv_safe(-3), csv_safe("TV")), ("-", -3, "TV"))
        with tempfile.TemporaryDirectory() as folder:
            path = export_csv([Device(ip_address="10.0.0.9", hostname="=cmd|' /C calc'!A0")],
                              Path(folder) / "out.csv")
            rows = list(csv.reader(path.open(encoding="utf-8-sig"), delimiter=";"))
        self.assertTrue(rows[1][2].startswith("'="))
