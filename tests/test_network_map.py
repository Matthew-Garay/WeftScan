"""The network map: router in the middle, devices around it, click to select."""

import unittest
from unittest import mock

from weftscan.core.models import Device

try:
    import tkinter as tk

    from weftscan.interface import theme
    from weftscan.interface.network_map import NetworkMap, layout
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


def _devices(count, gateway="10.0.0.1"):
    router = Device(ip_address=gateway, category="router", details={"Role": "Default gateway"})
    others = [Device(ip_address=f"10.0.0.{i}", category="printer" if i % 2 else "phone")
              for i in range(2, count + 2)]
    return [router, *others]


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class Layout(unittest.TestCase):

    def test_router_in_the_centre_others_on_a_ring_grouped_by_type(self):
        placed = layout(_devices(6), 800, 600)
        centre = placed["10.0.0.1"]
        self.assertEqual(centre, (400, 300))
        ring = [ip for ip in placed if ip != "10.0.0.1"]
        self.assertEqual(len(ring), 6)
        # Coordinates are whole pixels: compare radii to the nearest 10 px.
        distances = {round(((x - 400) ** 2 + (y - 300) ** 2) ** 0.5 / 10) for x, y in
                     (placed[ip] for ip in ring)}
        self.assertEqual(len(distances), 1)                    # one ring for a small network
        # Grouped: the three phones sit next to each other on the ring, then the printers.
        self.assertEqual(list(placed)[1:4], ["10.0.0.2", "10.0.0.4", "10.0.0.6"])

    def test_a_large_network_uses_two_rings(self):
        placed = layout(_devices(40), 900, 700)
        distances = {round(((x - 450) ** 2 + (y - 350) ** 2) ** 0.5 / 10)
                     for ip, (x, y) in placed.items() if ip != "10.0.0.1"}
        self.assertEqual(len(distances), 2)

    def test_without_a_router_the_first_device_is_the_centre(self):
        devices = [Device(ip_address="10.0.0.9", category="computer"),
                   Device(ip_address="10.0.0.8", category="phone")]
        self.assertEqual(layout(devices, 400, 400)["10.0.0.8"], (200, 200))


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class Clicks(unittest.TestCase):

    def test_clicking_a_device_selects_it(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover - CI without a display
            self.skipTest(f"no display: {exc}")
        self.addCleanup(root.destroy)
        root.withdraw()
        theme.setup_style(root)
        chosen = mock.Mock()
        view = NetworkMap(root, theme.Icons(), on_select=chosen)
        view.pack()
        view.configure(width=800, height=600)
        view.show(_devices(4))
        view.redraw(800, 600)
        x, y = view.positions["10.0.0.3"]
        view.click_at(x + 3, y + 3)
        chosen.assert_called_once_with("10.0.0.3")
        view.click_at(5, 5)                                    # empty space: nothing
        chosen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
