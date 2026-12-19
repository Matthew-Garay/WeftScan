"""Internet test: figures computed from fake responses, no traffic to Cloudflare."""

import io
import unittest
from unittest import mock

from weftscan.nettools import speedtest


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


class Measure(unittest.TestCase):

    def test_figures_from_meta_pings_download_and_upload(self):
        seen = []

        def opener(url, data=None, timeout=15.0):
            seen.append((url.rsplit("/", 1)[-1], len(data) if data else 0))
            if url.endswith("/cdn-cgi/trace"):
                return FakeResponse(b"fl=1\nip=203.0.113.7\nts=1\ncolo=QRO\nloc=MX\n")
            if "__down" in url:
                return FakeResponse(b"x" * 300_000)
            return FakeResponse(b"ok")

        pings = iter([20.0, 24.0, 22.0, 30.0])
        result = speedtest.measure(opener=opener, connect=lambda: next(pings), pings=4,
                                   download_bytes=300_000, upload_bytes=200_000)
        self.assertEqual((result.ip, result.country, result.datacentre),
                         ("203.0.113.7", "MX", "QRO"))
        self.assertEqual(result.latency_ms, 23.0)                 # median of the four
        self.assertEqual(result.jitter_ms, round((4 + 2 + 8) / 3, 1))
        self.assertGreater(result.down_mbps, 0)
        self.assertGreater(result.up_mbps, 0)
        self.assertEqual(seen[-1], ("__up", 200_000))

    def test_offline_is_reported_not_raised(self):
        with mock.patch.object(speedtest, "measure", side_effect=OSError("no route")):
            tool = speedtest.internet_test()
        self.assertFalse(tool.ok)
        self.assertIn("speed.cloudflare.com", tool.error)


if __name__ == "__main__":
    unittest.main()
