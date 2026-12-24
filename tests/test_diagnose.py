"""'Diagnose my connection' with every probe faked: no real network."""

import json
import unittest
from unittest import mock

from weftscan.core.utils import NetworkAdapter
from weftscan.nettools import diagnose as dg

WIFI = NetworkAdapter("Wi-Fi", "192.168.1.5", "255.255.255.0", "192.168.1.0/24")
SETTINGS = json.dumps({
    "ip": [{"a": "192.168.1.5", "o": "Dhcp", "i": "Wi-Fi"},
           {"a": "127.0.0.1", "o": "WellKnown", "i": "Loopback"}],
    "dns": [{"i": "Wi-Fi", "s": ["192.168.1.1"]}, {"i": "Loopback", "s": []}],
})


def run(adapter=WIFI, settings=SETTINGS, gateway="192.168.1.1", router=3.0,
        resolves=True, v4=20.0, web="ok", v6=None):
    with mock.patch.object(dg, "_adapter", return_value=adapter), \
            mock.patch.object(dg, "_ip_settings_raw", return_value=settings), \
            mock.patch.object(dg, "default_gateway", return_value=gateway), \
            mock.patch.object(dg, "_reach_ms", return_value=router), \
            mock.patch.object(dg, "_resolves", return_value=resolves), \
            mock.patch.object(dg, "_web_check", return_value=web), \
            mock.patch.object(dg, "_tcp_ms", side_effect=lambda a, **_: v4 if a == dg.PUBLIC_V4 else v6):
        return {step.name: step for step in dg.diagnose()}


class DiagnoseTests(unittest.TestCase):
    def test_healthy_connection(self):
        steps = run()
        self.assertEqual([s.status for s in steps.values()],
                         ["ok"] * 7 + ["info"])
        self.assertIn("DHCP", steps["IP address"].detail)
        self.assertEqual(steps["DNS servers"].detail, "192.168.1.1")

    def test_no_dhcp_address_stops_at_the_ip(self):
        steps = run(adapter=NetworkAdapter("Wi-Fi", "169.254.3.4", "255.255.0.0", "169.254.0.0/16"))
        self.assertEqual(list(steps), ["Network adapter", "IP address"])
        self.assertEqual(steps["IP address"].status, "fail")
        self.assertIn("ipconfig /renew", steps["IP address"].fix)

    def test_silent_router(self):
        steps = run(router=None)
        self.assertEqual(steps["Router"].status, "fail")
        self.assertNotIn("Internet", steps)

    def test_broken_dns_with_working_internet_points_at_dns(self):
        steps = run(resolves=False)
        self.assertEqual(steps["Name resolution"].status, "fail")
        self.assertIn("1.1.1.1", steps["Name resolution"].fix)
        self.assertEqual(steps["Internet"].status, "ok")

    def test_captive_portal_and_slow_line(self):
        steps = run(web="portal", v4=400.0)
        self.assertEqual(steps["Internet"].status, "warn")
        self.assertEqual(steps["Latency"].status, "warn")

    def test_no_internet_past_the_router(self):
        steps = run(resolves=False, v4=None, web="")
        self.assertEqual(steps["Internet"].status, "fail")
        self.assertNotIn("Latency", steps)

    def test_unreadable_settings_do_not_invent_a_dns_problem(self):
        self.assertNotIn("DNS servers", run(settings="not json"))

    def test_tool_output_counts_problems(self):
        with mock.patch.object(dg, "diagnose", return_value=[
                dg.Step("Router", "fail", "x", "restart it"), dg.Step("IPv6", "info", "y")]):
            text = dg.diagnosis().output
        self.assertIn("-> restart it", text)
        self.assertIn("1 problem(s)", text)

    def test_steps_are_reported_as_they_finish(self):
        heard = []
        with mock.patch.object(dg, "diagnose", side_effect=lambda on_step: [
                on_step(step) or step for step in (dg.Step("Router", "ok", "answers-fast"),
                                                   dg.Step("IPv6", "info", "no"))]):
            result = dg.diagnosis(heard.append)
        self.assertEqual(len(heard), 2)
        self.assertIn("answers-fast", heard[0])
        self.assertNotIn("answers-fast", result.output)   # already printed live
        self.assertIn("Everything looks fine.", result.output)


if __name__ == "__main__":
    unittest.main()
