"""Interface language: catalogue loading, fallback and the shipped translations."""

import json
import string
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from weftscan import i18n


class Language(unittest.TestCase):

    def tearDown(self):
        i18n.set_language("en")

    def test_a_catalogue_translates_and_unknown_text_passes_through(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "es.json").write_text(
                json.dumps({"Scan": "Escanear", "{0} devices": "{0} dispositivos"}),
                encoding="utf-8")
            with mock.patch.object(i18n, "_locales_dir", return_value=Path(folder)):
                self.assertEqual(i18n.set_language("es"), "es")
        self.assertEqual(i18n.tr("Scan"), "Escanear")
        self.assertEqual(i18n.tr("{0} devices").format(3), "3 dispositivos")
        self.assertEqual(i18n.tr("MatthewGaray"), "MatthewGaray")    # data, not UI text

    def test_unknown_or_broken_languages_fall_back_to_english(self):
        self.assertEqual(i18n.set_language("xx"), "en")
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "fr.json").write_text("{not json", encoding="utf-8")
            with mock.patch.object(i18n, "_locales_dir", return_value=Path(folder)), \
                    self.assertLogs("weftscan.i18n", "WARNING"):
                self.assertEqual(i18n.set_language("fr"), "en")
        self.assertEqual(i18n.tr("Scan"), "Scan")

    def test_shipped_translations_keep_every_placeholder(self):
        # A translation that drops "{0}" would raise or lose data in .format().
        def fields(text):
            return sorted(f"{n}:{s}" for _, n, s, _ in string.Formatter().parse(text)
                          if n is not None)

        for code in i18n.LANGUAGES:
            if code == "en":
                continue
            path = Path(i18n.__file__).parent / "locales" / f"{code}.json"
            catalog = json.loads(path.read_text(encoding="utf-8"))
            self.assertGreater(len(catalog), 400, code)
            for english, translated in catalog.items():
                self.assertEqual(fields(english), fields(translated), (code, english))


if __name__ == "__main__":
    unittest.main()
