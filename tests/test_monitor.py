"""The Monitor tab's summary line."""

import unittest

try:
    from weftscan.interface.monitor_tab import summary
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class MonitorReadouts(unittest.TestCase):

    def test_summary_counts_each_state(self):
        rows = [{"status": "up", "avg": 10.0}, {"status": "up", "avg": 30.0},
                {"status": "down", "avg": None}, {"status": "unknown", "avg": None}]
        self.assertEqual(summary(rows),
                         "4 watched  ·  2 up  ·  1 down  ·  1 checking  ·  average 20 ms")
        self.assertEqual(summary([]), "Nothing watched yet.")


if __name__ == "__main__":
    unittest.main()


class LatencyMetrics(unittest.TestCase):
    """p95 and jitter per watched host, and the CSV export of the table."""

    def _host(self, *samples):
        from weftscan.nettools.monitor import WatchedHost
        host = WatchedHost(ip="10.0.0.5", label="NAS")
        host.history.extend(samples)
        return host

    def test_p95_and_jitter_ignore_lost_checks(self):
        snap = self._host(10.0, 20.0, None, 30.0, 40.0).snapshot()
        self.assertEqual(snap["p95"], 40.0)          # nearest rank of 4 answers
        self.assertEqual(snap["jitter"], 10.0)       # mean change between answers

    def test_too_few_answers_leave_the_metrics_blank(self):
        snap = self._host(None, 12.0, None).snapshot()
        self.assertIsNone(snap["p95"])
        self.assertIsNone(snap["jitter"])

    def test_csv_export(self):
        import csv
        import tempfile
        from pathlib import Path

        from weftscan.nettools.monitor import export_csv
        host = self._host(10.0, 20.0, 30.0)
        host.checks, host.losses, host.status = 4, 1, "up"
        with tempfile.TemporaryDirectory() as folder:
            path = export_csv([host.snapshot()], Path(folder) / "monitor.csv")
            rows = list(csv.reader(path.open(encoding="utf-8-sig")))
        self.assertEqual(rows[0], ["ip", "label", "status", "last_ms", "avg_ms", "p95_ms",
                                   "jitter_ms", "min_ms", "max_ms", "uptime_pct", "checks", "lost"])
        self.assertEqual(rows[1][:2] + rows[1][5:7] + rows[1][9:], ["10.0.0.5", "NAS", "30.0", "10.0",
                                                                    "75.0", "4", "1"])
