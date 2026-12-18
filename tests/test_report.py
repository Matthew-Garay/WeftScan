"""Security reports: both formats build, and follow the interface language.

The bug that started this file: after the rebrand the report asked the theme
for colour names it no longer had, so the Report button failed for HTML and
PDF alike, and no test ever built a report.
"""

import tempfile
import unittest
from pathlib import Path

from weftscan import i18n
from weftscan.core.models import Device, Port

try:
    from weftscan.analysis import report
    _GUI = True
except Exception:  # pragma: no cover - the report borrows the window's palette
    _GUI = False


@unittest.skipUnless(_GUI, "the report needs the interface palette")
class Reports(unittest.TestCase):

    def setUp(self):
        self.devices = [Device(ip_address="10.0.0.5", vendor="Seiko Epson Corporation",
                               model="L6370", open_ports=[Port(80, "open", "HTTP")])]

    def tearDown(self):
        i18n.set_language("en")

    def test_html_and_pdf_are_written(self):
        with tempfile.TemporaryDirectory() as folder:
            html = report.build_html(self.devices, Path(folder, "r.html"),
                                     target_range="10.0.0.0/24")
            pdf = report.build_pdf(self.devices, Path(folder, "r.pdf"),
                                   target_range="10.0.0.0/24")
            self.assertIn("10.0.0.5", html.read_text(encoding="utf-8"))
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))

    def test_open_ports_tile_counts_only_open_ports(self):
        # open_ports also keeps closed/filtered answers; they are not exposure.
        quiet = Device(ip_address="10.0.0.9", open_ports=[Port(80, "closed"),
                                                          Port(443, "filtered")])
        with tempfile.TemporaryDirectory() as folder:
            text = report.build_html(self.devices + [quiet], Path(folder, "r.html")).read_text(
                encoding="utf-8")
        self.assertIn('<b>1</b><span>Open ports</span>', text)

    def test_statistics_section(self):
        printer = Device(ip_address="10.0.0.7", category="printer",
                         open_ports=[Port(9100, "open"), Port(80, "open")])
        with tempfile.TemporaryDirectory() as folder:
            text = report.build_html(self.devices + [printer], Path(folder, "r.html")).read_text(
                encoding="utf-8")
            pdf = report.build_pdf(self.devices + [printer], Path(folder, "r.pdf")).read_bytes()
        self.assertIn("<h3>Devices by type</h3>", text)
        self.assertIn("<h3>Most exposed services</h3>", text)
        self.assertIn("<td>80 HTTP</td><td>2</td>", text)          # both devices serve web
        self.assertIn(b"Most exposed services", pdf)

    def test_table_headings_follow_the_interface_language(self):
        i18n.set_language("es")
        with tempfile.TemporaryDirectory() as folder:
            text = report.build_html(self.devices, Path(folder, "r.html")).read_text(
                encoding="utf-8")
        self.assertIn("<th>Estado</th>", text)
        self.assertNotIn("<th>Status</th>", text)


if __name__ == "__main__":
    unittest.main()
