import unittest

from weftscan.actions.updates import newer_release, parse_version


class UpdateTests(unittest.TestCase):
    def test_versions_compare_as_numbers(self):
        self.assertGreater(parse_version("v5.10.0"), parse_version("5.9.1"))
        self.assertEqual(parse_version("nightly"), ())

    def test_newer_same_and_offline(self):
        self.assertEqual(newer_release("5.3.0", lambda: {"tag_name": "v5.4.0"}), "5.4.0")
        self.assertEqual(newer_release("5.3.0", lambda: {"tag_name": "v5.3.0"}), "")
        self.assertEqual(newer_release("5.3.0", lambda: {"tag_name": "v5.2.0"}), "")
        self.assertIsNone(newer_release("5.3.0", lambda: {"message": "rate limited"}))

        def offline():
            raise OSError("no network")
        self.assertIsNone(newer_release("5.3.0", offline))


if __name__ == "__main__":
    unittest.main()
