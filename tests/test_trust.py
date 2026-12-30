import json
import tempfile
import unittest
from pathlib import Path

from weftscan.actions import trust


class Normalize(unittest.TestCase):

    def test_any_notation_becomes_lowercase_with_hyphens(self):
        for text in ("AA:BB:CC:DD:EE:0F", "aa-bb-cc-dd-ee-0f", "aabb.ccdd.ee0f",
                     "AABBCCDDEE0F", " aa:bb:cc:dd:ee:0f "):
            self.assertEqual(trust.normalize(text), "aa-bb-cc-dd-ee-0f", text)

    def test_invalid_text_is_rejected(self):
        for text in ("", None, "aa:bb:cc:dd:ee", "aa:bb:cc:dd:ee:0f:11",
                     "zz:bb:cc:dd:ee:0f", "192.168.1.10", "aa:bb:cc:dd:ee:0g"):
            self.assertIsNone(trust.normalize(text), text)


class Watchable(unittest.TestCase):

    def test_broadcast_and_multicast_are_ignored(self):
        for mac in ("ff-ff-ff-ff-ff-ff", "01-00-5e-00-00-fb", "33-33-00-00-00-01"):
            self.assertFalse(trust.watchable(mac), mac)

    def test_a_normal_device_is_watched(self):
        self.assertTrue(trust.watchable("aa-bb-cc-dd-ee-0f"))
        self.assertTrue(trust.watchable("00-11-22-33-44-55"))


class Unknown(unittest.TestCase):

    def test_only_untrusted_real_devices_are_unknown(self):
        trusted = {"aa-bb-cc-dd-ee-01": "Phone"}
        macs = ["AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02", "FF:FF:FF:FF:FF:FF",
                "01:00:5E:00:00:FB", None, "not a mac"]
        self.assertEqual(trust.unknown(macs, trusted), ["aa-bb-cc-dd-ee-02"])

    def test_each_unknown_is_announced_once_per_session(self):
        announced = set()
        trusted = {}
        first = trust.fresh_unknown(["AA:BB:CC:DD:EE:02"], trusted, announced)
        again = trust.fresh_unknown(["AA:BB:CC:DD:EE:02"], trusted, announced)
        both = trust.fresh_unknown(["AA:BB:CC:DD:EE:02", "AA:BB:CC:DD:EE:03"],
                                   trusted, announced)
        self.assertEqual(first, ["aa-bb-cc-dd-ee-02"])
        self.assertEqual(again, [])
        self.assertEqual(both, ["aa-bb-cc-dd-ee-03"])

    def test_a_device_trusted_later_is_not_announced(self):
        announced = set()
        self.assertEqual(trust.fresh_unknown(["AA:BB:CC:DD:EE:04"],
                                             {"aa-bb-cc-dd-ee-04": "TV"}, announced), [])
        self.assertEqual(announced, set())


class File(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "trusted.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_save_and_load_keep_vigia_format(self):
        trust.save({"aa-bb-cc-dd-ee-01": "Teléfono"}, self.path)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")),
                         {"aa-bb-cc-dd-ee-01": "Teléfono"})
        self.assertEqual(trust.load(self.path), {"aa-bb-cc-dd-ee-01": "Teléfono"})

    def test_a_copied_vigia_list_is_cleaned_on_load(self):
        self.path.write_text(json.dumps({"AA:BB:CC:DD:EE:01": "PC", "rubbish": "x",
                                         "aa-bb-cc-dd-ee-02": 5}), encoding="utf-8")
        self.assertEqual(trust.load(self.path), {"aa-bb-cc-dd-ee-01": "PC"})

    def test_missing_or_broken_file_means_empty_list(self):
        self.assertEqual(trust.load(self.path), {})
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(trust.load(self.path), {})
        self.path.write_text("[1, 2]", encoding="utf-8")
        self.assertEqual(trust.load(self.path), {})


if __name__ == "__main__":
    unittest.main()
