"""Command-line interface and the engine's retry of silent hosts.

The scanner is replaced by a fake that emits the same events as the real
one, so these tests send no traffic beyond localhost.
"""

import io
import json
import queue
import socket
import tempfile
import threading
import unittest
from unittest import mock
from pathlib import Path

from weftscan import cli
from weftscan.core.models import Device, Port, ScannerEvent, ScanRequest
from weftscan.core.network import NetworkScanner


class FakeScanner:
    """Stands in for NetworkScanner: records the request, returns fixed devices."""

    def __init__(self, devices):
        self.event_queue = queue.Queue()
        self.devices = devices
        self.request = None

    def scan(self, request, stop_event=None):
        self.request = request
        self.event_queue.put(ScannerEvent("Discovery", "Scanning", 0, 1))
        self.event_queue.put(ScannerEvent("Ports", "", 1, 1))
        self.event_queue.put(ScannerEvent("Finished", "done"))
        return self.devices


def _devices():
    return [
        Device(ip_address="10.0.0.1", mac_address="AA:BB:CC:00:00:01", hostname="router",
               open_ports=[Port(53, "open", "DNS"), Port(80, "open", "HTTP")]),
        Device(ip_address="10.0.0.9", hostname="nas",
               open_ports=[Port(23, "open", "Telnet"), Port(445, "open", "SMB")]),
        Device(ip_address="10.0.0.20", open_ports=[Port(22, "closed")]),
    ]


class Cli(unittest.TestCase):

    def setUp(self):
        # The fake scanner's 10.0.0.x hosts must never be probed for real.
        patcher = mock.patch.object(cli, "run_checks")
        self.run_checks = patcher.start()
        self.addCleanup(patcher.stop)

    def _run(self, *argv, devices=None):
        out, err = io.StringIO(), io.StringIO()
        scanner = FakeScanner(devices if devices is not None else _devices())
        code = cli.run(list(argv), out=out, err=err, scanner=scanner)
        return code, out.getvalue(), err.getvalue(), scanner

    def test_a_legacy_console_encoding_never_crashes_the_scan(self):
        # A Windows console is often cp1252: a hostname with an emoji or CJK
        # characters must not raise UnicodeEncodeError, and progress lines
        # must stay plain ASCII so UTF-8 terminals do not show "�".
        raw_out, raw_err = io.BytesIO(), io.BytesIO()
        # main() wraps the console this way before calling run().
        out = cli._tolerant(io.TextIOWrapper(raw_out, encoding="cp1252", errors="strict"))
        err = cli._tolerant(io.TextIOWrapper(raw_err, encoding="cp1252", errors="strict"))
        devices = [Device(ip_address="10.0.0.7", hostname="salón-\U0001f4fa-客厅")]
        code = cli.run(["10.0.0.0/24"], out=out, err=err, scanner=FakeScanner(devices))
        out.flush()
        err.flush()
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn(b"10.0.0.7", raw_out.getvalue())
        raw_err.getvalue().decode("ascii")      # progress output is pure ASCII

    def test_prints_a_table_and_a_summary(self):
        code, out, _err, _scanner = self._run("10.0.0.0/24", "-q")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("10.0.0.9", out)
        self.assertIn("53, 80", out)
        self.assertIn("3 device(s), 2 with open ports", out)

    def test_profile_and_options_reach_the_request(self):
        _code, _out, _err, scanner = self._run(
            "10.0.0.0/24", "-q", "-p", "quick", "-t", "1.5", "-T", "300", "--no-resolve")
        request: ScanRequest = scanner.request
        self.assertEqual(request.profile, "quick")
        self.assertEqual((request.port_timeout, request.concurrency), (1.5, 300))
        self.assertFalse(request.resolve_hostnames)

    def test_custom_ports(self):
        _code, _out, _err, scanner = self._run("10.0.0.1", "-q", "--ports", "22,8000-8002")
        self.assertEqual(scanner.request.ports, (22, 8000, 8001, 8002))
        self.assertEqual(scanner.request.profile, "custom")

    def test_scheduled_run_keeps_history_and_writes_a_report(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch("weftscan.actions.history.HISTORY_DIR", Path(folder, "history")):
            code, out, _err, _scanner = self._run(
                "10.0.0.0/24", "-q", "--save-history", "--report-dir", folder, "--lang", "es")
            self.assertEqual(code, cli.EXIT_OK)
            self.assertEqual(len(list(Path(folder, "history").glob("scan-*.json"))), 1)
            [report] = Path(folder).glob("weftscan-*.html")
            self.assertIn('lang="es"', report.read_text(encoding="utf-8"))
        cli.i18n.set_language("en")

    def test_only_open_hides_silent_hosts(self):
        _code, out, _err, _scanner = self._run("10.0.0.0/24", "-q", "--only-open")
        self.assertNotIn("10.0.0.20", out)

    def test_bad_input_exits_with_usage_code(self):
        for argv in (["not-a-range", "-q"], ["10.0.0.1", "--ports", "x"],
                     ["10.0.0.1", "-o", "out.txt"], ["10.0.0.1", "-T", "0"]):
            code, _out, err, _scanner = self._run(*argv)
            self.assertEqual(code, cli.EXIT_USAGE, argv)
            self.assertIn("error", err)

    def test_fail_on_risk(self):
        code, _out, err, _scanner = self._run("10.0.0.0/24", "-q", "--fail-on-risk", "30")
        self.assertEqual(code, cli.EXIT_RISK)
        self.assertIn("10.0.0.9", err)

    def test_writes_csv_and_json(self):
        with tempfile.TemporaryDirectory() as folder:
            csv_path, json_path = Path(folder, "r.csv"), Path(folder, "r.json")
            code, _out, _err, _scanner = self._run(
                "10.0.0.0/24", "-q", "-o", str(csv_path), "-o", str(json_path))
            self.assertEqual(code, cli.EXIT_OK)
            self.assertIn("10.0.0.9", csv_path.read_text(encoding="utf-8-sig"))
            data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(data["device_count"], 3)

    def test_checks_run_unless_disabled(self):
        self._run("10.0.0.0/30", "-q")
        self.assertEqual(self.run_checks.call_count, 1)
        self._run("10.0.0.0/30", "-q", "--no-checks")
        self.assertEqual(self.run_checks.call_count, 1)

    def test_list_profiles(self):
        code, out, _err, _scanner = self._run("--list-profiles")
        self.assertEqual(code, cli.EXIT_OK)
        for key in ("quick", "standard", "full", "iot", "discovery", "custom"):
            self.assertIn(key, out)

    def test_table_handles_no_devices(self):
        code, out, _err, _scanner = self._run("10.0.0.0/24", "-q", devices=[])
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("0 device(s)", out)


class SilentHostRetry(unittest.TestCase):
    """
    On Wi-Fi the router sometimes stalled for a moment during the 0.4 s Quick
    sweep, every probe timed out, and it was listed with no open ports while
    53 and 80 were open. Live hosts that answered nothing get a second pass.
    """

    def test_a_host_that_timed_out_everywhere_is_probed_again(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(8)
        port = server.getsockname()[1]
        accepting = threading.Event()

        def serve():
            while True:
                try:
                    conn, _ = server.accept()
                except OSError:
                    return
                conn.close()

        threading.Thread(target=serve, daemon=True).start()
        scanner = NetworkScanner()
        calls = []
        real_probe = scanner._probe_port_sync

        def flaky_probe(ip, number, timeout):
            calls.append(timeout)
            if len(calls) == 1:                 # first pass: simulated stall
                return Port(number, "filtered")
            accepting.set()
            return real_probe(ip, number, timeout)

        scanner._probe_port_sync = flaky_probe
        device = Device(ip_address="127.0.0.1")
        try:
            scanner._scan_ports_threaded(
                [device], ScanRequest("127.0.0.1", ports=(port,), port_timeout=0.4))
        finally:
            server.close()
        self.assertEqual([p.state for p in device.open_ports], ["open"])
        self.assertEqual(calls, [0.4, 0.8])

    def test_a_full_sweep_retries_the_common_ports_of_a_silent_host(self):
        # Seen on a real LAN: a dozing Wi-Fi printer answered nothing during a
        # Full (1-1024) sweep and was listed with no ports while 80, 443, 515
        # and 631 were open, because large sweeps skipped the retry entirely.
        scanner = NetworkScanner()
        second = []

        def probe(ip, number, timeout):
            if timeout > 0.4:
                second.append(number)
                return Port(number, "open" if number == 515 else "filtered")
            return Port(number, "filtered")

        scanner._probe_port_sync = probe
        device = Device(ip_address="10.0.0.9")
        scanner._scan_ports_threaded(
            [device], ScanRequest("10.0.0.9", ports=tuple(range(1, 1025)), port_timeout=0.4))
        self.assertIn(515, second)
        self.assertLess(len(second), 256)
        self.assertEqual(len(device.open_ports), 1024)
        self.assertEqual([p.number for p in device.open_ports if p.is_open], [515])

    def test_hosts_with_any_answer_are_not_retried(self):
        scanner = NetworkScanner()
        calls = []
        scanner._probe_port_sync = lambda ip, n, t: calls.append(n) or Port(n, "closed")
        scanner._scan_ports_threaded(
            [Device(ip_address="10.0.0.1")], ScanRequest("10.0.0.1", ports=(1, 2, 3)))
        self.assertEqual(len(calls), 3)


class TypeColumn(unittest.TestCase):

    def test_type_column_shows_the_category_not_the_ttl_guess(self):
        """An Epson printer answers with a Linux TTL; the table must say Printer."""
        printer = Device(ip_address="192.168.1.68", vendor="Seiko Epson Corporation",
                         device_type="Linux Server", category="printer")
        self.assertIn("Printer", cli.format_table([printer]))
        self.assertNotIn("Linux Server", cli.format_table([printer]))

    def test_type_column_falls_back_to_the_fingerprint(self):
        device = Device(ip_address="10.0.0.9", device_type="Linux Server")
        self.assertIn("Linux Server", cli.format_table([device]))


if __name__ == "__main__":
    unittest.main()
