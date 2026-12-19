"""Passive security checks: offline rules and small probes against fake local servers.

No test touches the real network: every probe talks to a throwaway server on
127.0.0.1 that plays the device (an FTP greeting, an SMB1 reply, a login
page, a router's UPnP service, a DNS answer) or stays silent.
"""

import http.server
import socket
import struct
import threading
import time
import unittest
from unittest import mock

from weftscan.analysis import checks
from weftscan.core.models import Device, Port, TlsReport


def _device(ip="10.0.0.5", mac="", ports=(), banners=None):
    banners = banners or {}
    return Device(ip_address=ip, mac_address=mac,
                  open_ports=[Port(n, "open", banner=banners.get(n, "")) for n in ports])


def _keys(findings):
    return [f.title_key for f in findings]


class TcpServer:
    """Accept one connection at a time on 127.0.0.1 and run ``handler(conn)``."""

    def __init__(self, handler):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.handler = handler
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                try:
                    self.handler(conn)
                except OSError:
                    pass

    def close(self):
        self.sock.close()


class Banners(unittest.TestCase):

    def test_outdated_versions_are_reported(self):
        device = _device(ports=(21, 22, 80), banners={
            21: "220 (vsFTPd 2.3.4)", 22: "SSH-2.0-OpenSSH_7.4", 80: "Apache/2.2.15 (CentOS)"})
        findings = checks.banner_findings(device)
        self.assertEqual(sorted(_keys(findings)), ["chk.old_version.title"] * 3)
        severities = {f.params["product"]: f.severity for f in findings}
        self.assertEqual(severities, {"vsFTPd 2.3.4": "high", "OpenSSH 7.4": "medium",
                                      "Apache 2.2": "medium"})

    def test_current_versions_are_quiet(self):
        device = _device(ports=(22, 80), banners={22: "SSH-2.0-OpenSSH_9.6p1",
                                                  80: "Apache/2.4.58"})
        self.assertEqual(checks.banner_findings(device), [])


class Arp(unittest.TestCase):

    def test_gateway_mac_change_is_high(self):
        gateway = _device("192.168.1.1", mac="AA:AA:AA:00:00:02")
        found = checks.arp_findings([gateway], "192.168.1.1", "aa:aa:aa:00:00:01")
        [finding] = found["192.168.1.1"]
        self.assertEqual((finding.title_key, finding.severity), ("chk.gateway_mac.title", "high"))

    def test_same_gateway_mac_in_another_case_is_fine(self):
        gateway = _device("192.168.1.1", mac="AA:AA:AA:00:00:01")
        self.assertEqual(checks.arp_findings([gateway], "192.168.1.1", "aa:aa:aa:00:00:01"), {})

    def test_one_mac_on_two_ips_is_flagged_on_both(self):
        devices = [_device("10.0.0.2", mac="BB:00:00:00:00:01"),
                   _device("10.0.0.3", mac="bb:00:00:00:00:01"),
                   _device("10.0.0.4", mac="BB:00:00:00:00:09")]
        found = checks.arp_findings(devices, "", "")
        self.assertEqual(sorted(found), ["10.0.0.2", "10.0.0.3"])
        self.assertEqual(found["10.0.0.2"][0].severity, "medium")

    def test_two_macs_answering_one_ip_is_a_conflict(self):
        from weftscan.core.network import arp_answers
        table, conflicts = arp_answers([("10.0.0.7", "aa:00:00:00:00:01"),
                                        ("10.0.0.7", "AA:00:00:00:00:01"),
                                        ("10.0.0.7", "cc:00:00:00:00:02"),
                                        ("10.0.0.8", "dd:00:00:00:00:03")])
        self.assertEqual(table, {"10.0.0.7": "AA:00:00:00:00:01", "10.0.0.8": "DD:00:00:00:00:03"})
        self.assertEqual(conflicts, {"10.0.0.7": ["AA:00:00:00:00:01", "CC:00:00:00:00:02"]})
        device = _device("10.0.0.7", mac="AA:00:00:00:00:01")
        device.details["IP conflict"] = ", ".join(conflicts["10.0.0.7"])
        [finding] = checks.arp_findings([device], "", "")["10.0.0.7"]
        self.assertEqual((finding.title_key, finding.severity), ("chk.ip_conflict.title", "high"))


class Probes(unittest.TestCase):

    def test_anonymous_ftp(self):
        def ftp(conn):
            conn.sendall(b"220 ready\r\n")
            while (line := conn.recv(256)):
                reply = {b"USER": b"331 send password\r\n", b"PASS": b"230 welcome\r\n",
                         b"QUIT": b"221 bye\r\n"}.get(line[:4], b"500 ?\r\n")
                conn.sendall(reply)
                if line.startswith(b"QUIT"):
                    return
        server = TcpServer(ftp)
        self.addCleanup(server.close)
        [finding] = checks.check_ftp_anonymous("127.0.0.1", port=server.port)
        self.assertEqual((finding.title_key, finding.severity), ("chk.ftp_anon.title", "high"))

    def test_ftp_that_refuses_anonymous_is_quiet(self):
        def ftp(conn):
            conn.sendall(b"220 ready\r\n")
            while (line := conn.recv(256)):
                conn.sendall(b"530 login incorrect\r\n" if line[:4] in (b"USER", b"PASS")
                             else b"221 bye\r\n")
        server = TcpServer(ftp)
        self.addCleanup(server.close)
        self.assertEqual(checks.check_ftp_anonymous("127.0.0.1", port=server.port), [])

    def test_smb1_accepted(self):
        def smb(conn):
            conn.recv(1024)
            words = struct.pack("<H", 0) + b"\x00" * 32          # dialect 0 = NT LM 0.12
            body = b"\xffSMB\x72" + b"\x00" * 27 + bytes([17]) + words
            conn.sendall(b"\x00" + len(body).to_bytes(3, "big") + body)
        server = TcpServer(smb)
        self.addCleanup(server.close)
        [finding] = checks.check_smb1("127.0.0.1", port=server.port)
        self.assertEqual((finding.title_key, finding.severity), ("chk.smb1.title", "high"))

    def test_smb1_refused_by_closing(self):
        server = TcpServer(lambda conn: conn.recv(1024))      # reads, then closes
        self.addCleanup(server.close)
        self.assertEqual(checks.check_smb1("127.0.0.1", port=server.port), [])

    def test_a_silent_service_is_bounded_by_the_timeout(self):
        server = TcpServer(lambda conn: time.sleep(4))
        self.addCleanup(server.close)
        started = time.monotonic()
        self.assertEqual(checks.check_smb1("127.0.0.1", port=server.port, timeout=0.5), [])
        self.assertLess(time.monotonic() - started, 2.0)

    def _http(self, body, location=None):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                payload = body.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_args):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def test_login_page_over_plain_http(self):
        port = self._http('<form><input name="u"><input type="password" name="p"></form>')
        [finding] = checks.check_http_login("127.0.0.1", port)
        self.assertEqual((finding.title_key, finding.severity), ("chk.http_login.title", "medium"))

    def test_page_without_password_field_is_quiet(self):
        port = self._http("<h1>Status</h1>")
        self.assertEqual(checks.check_http_login("127.0.0.1", port), [])

    def test_upnp_port_mappings_are_listed(self):
        mappings = [("3074", "UDP", "192.168.1.79", "3074", "Xbox")]

        class Router(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self._send(b"""<root><device><deviceList><device><serviceList><service>
<serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType>
<controlURL>/ctl/IPConn</controlURL></service></serviceList></device></deviceList>
</device></root>""")

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                index = int(body.split("<NewPortMappingIndex>")[1].split("<")[0])
                if index >= len(mappings):
                    self.send_response(500)
                    self.end_headers()
                    return
                ext, proto, client, internal, desc = mappings[index]
                self._send(f"""<s:Envelope><s:Body><u:R>
<NewExternalPort>{ext}</NewExternalPort><NewProtocol>{proto}</NewProtocol>
<NewInternalPort>{internal}</NewInternalPort><NewInternalClient>{client}</NewInternalClient>
<NewPortMappingDescription>{desc}</NewPortMappingDescription></u:R></s:Body></s:Envelope>""".encode())

            def _send(self, payload):
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *_args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Router)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        location = f"http://127.0.0.1:{server.server_address[1]}/desc.xml"
        [finding] = checks.check_upnp_mappings("127.0.0.1", location)
        self.assertEqual((finding.title_key, finding.severity), ("chk.upnp_maps.title", "medium"))
        self.assertIn("3074/UDP", finding.params["mappings"])
        self.assertIn("192.168.1.79:3074 (Xbox)", finding.params["mappings"])

    def test_dns_resolver_answering_recursively(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        self.addCleanup(sock.close)

        def answer():
            query, addr = sock.recvfrom(512)
            header = query[:2] + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0)
            record = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + bytes([93, 184, 216, 34])
            sock.sendto(header + query[12:] + record, addr)
        threading.Thread(target=answer, daemon=True).start()
        [finding] = checks.check_dns_resolver("127.0.0.1", port=sock.getsockname()[1])
        self.assertEqual((finding.title_key, finding.severity), ("chk.dns.title", "low"))

    def test_tls_findings(self):
        report = TlsReport(host="10.0.0.5", port=443, supported=True, protocol="TLSv1",
                           subject="CN=router", issuer="CN=router", days_remaining=-3)
        with mock.patch.object(checks, "inspect_tls", return_value=report):
            findings = checks.check_tls("10.0.0.5", 443)
        self.assertEqual({f.title_key: f.severity for f in findings},
                         {"chk.tls_old.title": "medium", "chk.tls_expired.title": "medium",
                          "chk.tls_self_signed.title": "low"})


class Snmp(unittest.TestCase):

    def _agent(self, reply_for):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        self.addCleanup(sock.close)

        def serve():
            try:
                request, addr = sock.recvfrom(1500)
                sock.sendto(reply_for(request), addr)
            except OSError:
                pass
        threading.Thread(target=serve, daemon=True).start()
        return sock.getsockname()[1]

    @staticmethod
    def _response(error=0, values=(b"HP LaserJet Pro M404dn, FW 002.2149A", b"NPI8F2A1C")):
        varbinds = b"".join(
            checks._tlv(0x30, checks._oid(oid) + checks._tlv(0x04, value))
            for oid, value in zip((checks.SYS_DESCR, checks.SYS_NAME), values))
        pdu = (checks._int(checks.SNMP_REQUEST_ID) + checks._int(error) + checks._int(0)
               + checks._tlv(0x30, varbinds))
        return checks._tlv(0x30, checks._int(1) + checks._tlv(0x04, b"public")
                           + checks._tlv(0xA2, pdu))

    def test_default_community_answers(self):
        port = self._agent(lambda _request: self._response())
        [finding] = checks.check_snmp("127.0.0.1", port=port)
        self.assertEqual((finding.title_key, finding.severity), ("chk.snmp.title", "medium"))
        self.assertEqual(finding.params["name"], "NPI8F2A1C")
        self.assertTrue(finding.params["description"].startswith("HP LaserJet Pro M404dn"))

    def test_request_asks_for_both_values_as_v2c_get(self):
        request = checks._snmp_get()
        self.assertEqual(request[0], 0x30)
        self.assertIn(checks._oid(checks.SYS_DESCR), request)
        self.assertIn(checks._oid(checks.SYS_NAME), request)
        self.assertIn(b"\xa0", request)                   # GetRequest, never a SetRequest

    def test_error_or_truncated_replies_are_quiet(self):
        port = self._agent(lambda _request: self._response(error=2))
        self.assertEqual(checks.check_snmp("127.0.0.1", port=port), [])
        port = self._agent(lambda _request: self._response()[:20])
        self.assertEqual(checks.check_snmp("127.0.0.1", port=port), [])

    def test_no_agent_is_quiet(self):
        free = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        self.assertEqual(checks.check_snmp("127.0.0.1", port=port, timeout=0.3), [])


class RunChecks(unittest.TestCase):

    def test_findings_are_added_and_risk_recomputed(self):
        router = _device("10.0.0.1", mac="AA:00:00:00:00:01", ports=(53, 21))
        nas = _device("10.0.0.2", mac="AA:00:00:00:00:02", ports=(445,),
                      banners={})
        fake = mock.Mock(return_value=[checks._finding("10.0.0.2", "high", "chk.smb1",)])
        with mock.patch.object(checks, "check_smb1", fake), \
                mock.patch.object(checks, "check_ftp_anonymous", return_value=[]), \
                mock.patch.object(checks, "check_snmp", return_value=[]), \
                mock.patch.object(checks, "check_dns_resolver") as dns:
            checks.run_checks([router, nas], gateway="10.0.0.1")
        dns.assert_not_called()                       # the gateway resolving is normal
        self.assertEqual(_keys(nas.findings), ["chk.smb1.title"])
        self.assertEqual(nas.risk_score, 15)

    def test_snmp_answer_fills_the_details(self):
        printer = _device("10.0.0.30")
        answer = checks._finding("10.0.0.30", "medium", "chk.snmp", port=161,
                                 name="NPI8F2A1C", description="HP LaserJet Pro M404dn")
        with mock.patch.object(checks, "check_snmp", return_value=[answer]):
            checks.run_checks([printer])
        self.assertEqual(printer.details["SNMP description"], "HP LaserJet Pro M404dn")
        self.assertEqual(printer.risk_score, 7)

    def test_a_stop_request_skips_the_probes(self):
        stop = threading.Event()
        stop.set()
        with mock.patch.object(checks, "check_smb1") as smb, \
                mock.patch.object(checks, "check_snmp") as snmp:
            checks.run_checks([_device(ports=(445,))], stop=stop)
        smb.assert_not_called()
        snmp.assert_not_called()


try:
    import tempfile
    from pathlib import Path

    from weftscan.interface import settings as settings_module
    from weftscan.interface import ui
    from weftscan.interface.settings import Settings
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class WindowRunsChecks(unittest.TestCase):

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

    def tearDown(self):
        self.app.destroy()
        settings_module.SETTINGS_FILE = self._saved
        self._tmp.cleanup()

    def test_scan_worker_runs_checks_before_publishing_devices(self):
        nas = _device("10.0.0.2", mac="AA:00:00:00:00:02", ports=(445,))
        self.app._scanner = mock.Mock(scan=mock.Mock(return_value=[nas]))

        def fake_checks(devices, gateway, previous_gateway_mac, stop, progress):
            devices[0].findings.append(checks._finding("10.0.0.2", "high", "chk.smb1"))
            devices[0].risk_score = 15
            progress(1, 1)

        with mock.patch.object(ui, "run_checks", side_effect=fake_checks), \
                mock.patch.object(ui, "default_gateway", return_value="10.0.0.1"):
            self.app._run_scan(mock.Mock(target_range="10.0.0.0/24"), threading.Event())
        events = []
        while not self.app._events.empty():
            events.append(self.app._events.get_nowait())
        phases = [e.phase for e in events]
        self.assertLess(phases.index("Checks"), phases.index("Device"))
        published = next(e.device for e in events if e.phase == "Device")
        self.assertEqual(_keys(published.findings)[-1], "chk.smb1.title")
        self.assertEqual(published.risk_score, 15)


if __name__ == "__main__":
    unittest.main()
