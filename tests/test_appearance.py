"""Light and dark appearance: readable palettes and a live switch that keeps state."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from weftscan.core.models import Device, Port, ScannerEvent
    from weftscan.interface import settings as settings_module
    from weftscan.interface import theme, ui
    from weftscan.interface.settings import Settings
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


def _contrast(a: str, b: str) -> float:
    def luminance(colour):
        channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class Palettes(unittest.TestCase):

    def test_text_is_readable_in_both_palettes(self):
        for palette in (theme.LIGHT, theme.DARK):
            for ink in (palette.ink, palette.ink_2, palette.ink_3):
                for surface in (palette.paper, palette.chrome, palette.row_alt):
                    self.assertGreaterEqual(_contrast(ink, surface), 4.5, (ink, surface))
            self.assertGreaterEqual(_contrast("#FFFFFF", palette.accent), 4.5)  # button text
            self.assertGreaterEqual(_contrast(palette.accent, palette.paper), 3.0)  # bars, marks

    def test_dark_icons_exist_for_every_light_icon(self):
        light = sorted(p.name for p in theme.ICON_DIR.glob("*.png"))
        dark = sorted(p.name for p in theme.ICON_DIR_DARK.glob("*.png"))
        self.assertEqual(light, dark)

    def test_use_picks_the_palette(self):
        self.addCleanup(theme.use, "light")
        self.assertIs(theme.use("dark"), theme.DARK)
        self.assertIs(theme.use("light"), theme.LIGHT)
        with mock.patch.object(theme, "system_prefers_dark", return_value=True):
            self.assertIs(theme.use("system"), theme.DARK)


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class LiveAppearance(unittest.TestCase):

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
        theme.use("light")                    # global state: never leak into other tests
        settings_module.SETTINGS_FILE = self._saved
        self._tmp.cleanup()

    def _switch(self, code):
        self.app._appearance_var.set(code)
        self.app._change_appearance()

    def test_dark_and_back_keep_the_results(self):
        self.app._events.put(ScannerEvent("Device", device=Device(
            ip_address="10.0.0.5", open_ports=[Port(80, "open")])))
        self.app._poll_queue()
        self._switch("dark")
        self.assertIs(theme.PALETTE, theme.DARK)
        self.assertEqual(self.app.icons._folder, theme.ICON_DIR_DARK)
        self.assertEqual(str(self.app._overview._canvas.cget("background")).upper(),
                         theme.DARK.paper.upper())
        self.assertEqual(self.app._tree.row_count(), 1)
        self.assertEqual(self.app.settings.appearance, "dark")
        self._switch("light")
        self.assertIs(theme.PALETTE, theme.LIGHT)
        self.assertEqual(self.app.icons._folder, theme.ICON_DIR)
        self.assertEqual(self.app._tree.row_count(), 1)


if __name__ == "__main__":
    unittest.main()
