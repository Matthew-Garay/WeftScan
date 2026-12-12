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
