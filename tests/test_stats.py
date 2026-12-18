"""Statistics of one scan: what the Overview page and the reports summarise."""

import unittest

from weftscan.analysis.stats import network_stats
from weftscan.core.models import Device, Port


def _device(ip, category="", vendor="", ports=(), closed=(), risk=0):
    return Device(ip_address=ip, category=category, vendor=vendor, risk_score=risk,
                  open_ports=[Port(n, "open") for n in ports] + [Port(n, "closed") for n in closed])


class NetworkStats(unittest.TestCase):

    def test_counts(self):
        stats = network_stats([
            _device("10.0.0.1", "router", "TP-Link", ports=(53, 80), risk=45),
            _device("10.0.0.2", "printer", "HP Inc.", ports=(80, 9100)),
            _device("10.0.0.3", "printer", "HP Inc.", ports=(9100,), risk=75),
            _device("10.0.0.4", "phone", "", closed=(80, 443), risk=10),
        ])
        self.assertEqual((stats.total, stats.with_open_ports, stats.at_risk), (4, 3, 2))
        self.assertEqual(stats.by_category, [("printer", 2), ("phone", 1), ("router", 1)])
        self.assertEqual(stats.by_vendor, [("HP Inc.", 2), ("TP-Link", 1)])
        self.assertEqual(stats.by_risk, {"high": 1, "medium": 1, "low": 1, "none": 1})
        # Only open ports count; closed answers are not exposure.
        self.assertEqual(stats.top_ports, [(80, 2), (9100, 2), (53, 1)])

    def test_empty(self):
        stats = network_stats([])
        self.assertEqual((stats.total, stats.with_open_ports, stats.at_risk), (0, 0, 0))
        self.assertEqual((stats.by_category, stats.by_vendor, stats.top_ports), ([], [], []))
        self.assertEqual(stats.by_risk, {"high": 0, "medium": 0, "low": 0, "none": 0})


if __name__ == "__main__":
    unittest.main()
