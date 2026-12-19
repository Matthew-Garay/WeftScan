import unittest

from weftscan.analysis.portinfo import explain


class ExplainTests(unittest.TestCase):
    def test_usual_port_is_explained_without_a_warning(self):
        text = explain(9100, "printer")
        self.assertIn("printing", text.lower())
        self.assertNotIn("Unusual", text)

    def test_port_out_of_place_is_flagged(self):
        self.assertIn("Unusual", explain(3389, "printer"))

    def test_unknown_category_and_unknown_port(self):
        self.assertNotIn("Unusual", explain(3389, "unknown"))
        self.assertEqual(explain(41234, "printer"), "")


if __name__ == "__main__":
    unittest.main()
