"""Network tools that parse Windows console output or talk HTTPS.

No real traffic: the console and urllib are replaced with recorded output.
"""

import ssl
import unittest
import urllib.error
from email.message import Message
from unittest import mock

from weftscan.analysis import audit
from weftscan.nettools import tools

# ``nslookup -type=NS`` as printed by a Spanish Windows; only the
# ``nameserver =`` lines matter and they are not translated.
NS_OUTPUT = (
    "Servidor:  router.local\n"
    "Address:  192.168.1.1\n\n"
    "Respuesta no autoritativa:\n"
    "zonetransfer.me\tnameserver = nsztm2.digi.ninja\n"
    "zonetransfer.me\tnameserver = nsztm1.digi.ninja\n"
)

# Interactive ``ls -d`` on a server that allows the transfer.
AXFR_OPEN = (
    "Default Server:  router.local\n"
    "> Default Server:  nsztm1.digi.ninja\n"
    "Address:  81.4.108.41\n\n"
    "> [nsztm1.digi.ninja]\n"
    " zonetransfer.me.               SOA    nsztm1.digi.ninja robin.digi.ninja. (2019100801)\n"
    " zonetransfer.me.               MX     0    ASPMX.L.GOOGLE.COM\n"
    " www                            A      5.196.105.14\n"
    "> "
)

# Interactive ``ls -d`` on a server that refuses it (wording is localised).
AXFR_REFUSED = (
    "> Servidor predeterminado:  ns1.example.com\n"
    "*** No se puede mostrar el dominio example.com: Query refused\n"
    "> [ns1.example.com]\n"
    "> "
)


class ZoneTransfer(unittest.TestCase):

    def run_with(self, axfr_output):
        calls = []

        def fake_run(command, timeout=20.0, input=None):
            calls.append((command, input))
            if "-type=NS" in command:
                return 0, NS_OUTPUT, ""
            return 0, axfr_output, ""

        with mock.patch.object(tools, "_run", fake_run):
            return tools.zone_transfer("zonetransfer.me"), calls

    def test_name_servers_are_read_from_nameserver_lines(self):
        _result, calls = self.run_with(AXFR_REFUSED)
        asked = [stdin for _cmd, stdin in calls if stdin]
        self.assertTrue(any("server nsztm2.digi.ninja" in s for s in asked), asked)
        self.assertTrue(any("ls -d zonetransfer.me" in s for s in asked), asked)

    def test_open_transfer_lists_the_records(self):
        result, _calls = self.run_with(AXFR_OPEN)
        self.assertTrue(result.ok, result.error)
        self.assertIn("SOA", result.output)
        self.assertIn("5.196.105.14", result.output)
        self.assertIn("nsztm2.digi.ninja", result.output)

    def test_refused_transfer_is_reported_in_english(self):
        result, _calls = self.run_with(AXFR_REFUSED)
        self.assertTrue(result.ok, result.error)
        self.assertIn("refused", result.output.lower())
        self.assertNotIn("Transferencia", result.output)


class HttpHeadersWithUnverifiedCertificate(unittest.TestCase):
    """A certificate Python cannot verify must not hide the headers."""

    def test_headers_are_still_read_and_the_problem_is_a_finding(self):
        headers = Message()
        headers["Server"] = "nginx"
        response = mock.MagicMock(status=200, headers=headers)
        response.__enter__.return_value = response
        failure = urllib.error.URLError(ssl.SSLCertVerificationError(
            1, "certificate verify failed: unable to get local issuer certificate"))

        with mock.patch.object(audit.urllib.request, "urlopen",
                               side_effect=[failure, response]) as urlopen:
            report = audit.audit_http("https://device.local")

        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.server, "nginx")
        self.assertEqual(urlopen.call_count, 2)
        self.assertTrue(any("certificate" in text.lower() for _sev, text in report.findings),
                        report.findings)

    def test_plain_connection_errors_are_not_retried(self):
        with mock.patch.object(audit.urllib.request, "urlopen",
                               side_effect=urllib.error.URLError("refused")) as urlopen:
            report = audit.audit_http("https://device.local")
        self.assertIsNone(report.status_code)
        self.assertEqual(urlopen.call_count, 1)


class EnglishOnly(unittest.TestCase):

    def test_tool_messages_are_english(self):
        result = tools.subnet_details("192.168.1.0/24")
        self.assertFalse(result.name.startswith("Subred"), result.name)
        for name in ("dns_lookup", "traceroute", "whois_lookup"):
            with mock.patch.object(tools, "_run", return_value=(1, "", "")):
                args = ("example.com",)
                failed = getattr(tools, name)(*args)
            self.assertNotIn("fallo", failed.error or "", name)


if __name__ == "__main__":
    unittest.main()
