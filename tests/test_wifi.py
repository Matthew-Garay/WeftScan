"""Wi-Fi analyzer: netsh output in any Windows language, channel advice, weak security."""

import unittest
from unittest import mock

from weftscan.nettools import wifi

SPANISH_INTERFACES = """Hay 1 interfaces en el sistema:

    Nombre                   : Wi-Fi
    Descripción            : Realtek 8852BE Wireless LAN WiFi 6 PCI-E NIC
    Dirección       : 94:bb:43:50:4a:5c
    Estado                  : conectado
    SSID                   : INFINITUM8BBA
    AP BSSID               : 82:f1:a4:65:27:9c
    Banda                 : 2,4 GHz
    Canal: 11
    Tipo de radio          : 802.11ax
    Autenticación          : WPA2-Personal
    Cifrado                : CCMP
    Velocidad de recepción (Mbps)   : 286.5
    Velocidad de transmisión (Mbps) : 229
    Señal                           : 100%
    Rssi           : -62
"""

ENGLISH_NETWORKS = """Interface name : Wi-Fi
There are 3 networks currently visible.

SSID 1 : HomeNet
    Network type            : Infrastructure
    Authentication          : WPA2-Personal
    Encryption              : CCMP
    BSSID 1                 : 82:f1:a4:65:27:9c
         Signal             : 100%
         Radio type         : 802.11ax
         Band               : 2.4 GHz
         Channel            : 11
         Bss Load:
             Connected Stations:        5
             Channel Utilization:       85 (33 %)
    BSSID 2                 : 82:f1:a4:65:27:a0
         Signal             : 80%
         Radio type         : 802.11ax
         Band               : 5 GHz
         Channel            : 36

SSID 2 : CoffeeShop
    Network type            : Infrastructure
    Authentication          : Open
    Encryption              : None
    BSSID 1                 : 10:71:b3:c4:8d:e1
         Signal             : 40%
         Radio type         : 802.11n
         Band               : 2.4 GHz
         Channel            : 9

SSID 3 :
    Network type            : Infrastructure
    Authentication          : WPA-Personal
    Encryption              : TKIP
    BSSID 1                 : 22:22:22:22:22:22
         Signal             : 30%
         Radio type         : 802.11g
         Band               : 2.4 GHz
         Channel            : 1
"""


class Parse(unittest.TestCase):

    def test_current_connection_in_spanish(self):
        [link] = wifi.parse_interfaces(SPANISH_INTERFACES)
        self.assertEqual((link.name, link.ssid, link.bssid), ("Wi-Fi", "INFINITUM8BBA",
                                                              "82:f1:a4:65:27:9c"))
        self.assertEqual((link.band, link.channel, link.radio), ("2.4 GHz", 11, "802.11ax"))
        self.assertEqual((link.auth, link.cipher), ("WPA2-Personal", "CCMP"))
        self.assertEqual((link.signal, link.rssi, link.rx_mbps, link.tx_mbps), (100, -62, 286.5, 229.0))

    def test_networks_and_their_access_points(self):
        networks = wifi.parse_networks(ENGLISH_NETWORKS)
        self.assertEqual([n.ssid for n in networks], ["HomeNet", "CoffeeShop", ""])
        home = networks[0]
        self.assertEqual([(b.channel, b.band, b.signal) for b in home.bssids],
                         [(11, "2.4 GHz", 100), (36, "5 GHz", 80)])
        self.assertEqual(home.auth, "WPA2-Personal")

    def test_location_message_gives_no_networks(self):
        self.assertEqual(wifi.parse_networks("The wireless local area network interface is "
                                             "powered down. Location permission required."), [])


class Decoding(unittest.TestCase):
    """netsh answered UTF-8 on a Spanish Windows whose console page is cp850."""

    def test_utf8_output_keeps_accents_and_band(self):
        raw = SPANISH_INTERFACES.replace("2,4 GHz", "2,4\u00a0GHz").encode("utf-8")
        with mock.patch.object(wifi.subprocess, "run",
                               return_value=mock.Mock(returncode=0, stdout=raw, stderr=b"")):
            _code, text = wifi._netsh("show", "interfaces")
        [link] = wifi.parse_interfaces(text)
        self.assertEqual((link.auth, link.band), ("WPA2-Personal", "2.4 GHz"))

    def test_oem_output_still_reads(self):
        raw = SPANISH_INTERFACES.encode("cp850")
        with mock.patch.object(wifi.subprocess, "run",
                               return_value=mock.Mock(returncode=0, stdout=raw, stderr=b"")), \
                mock.patch.object(wifi, "console_encoding", return_value="cp850"):
            _code, text = wifi._netsh("show", "interfaces")
        self.assertEqual(wifi.parse_interfaces(text)[0].auth, "WPA2-Personal")


class Analysis(unittest.TestCase):

    def test_weak_security_is_flagged(self):
        networks = {n.ssid: n for n in wifi.parse_networks(ENGLISH_NETWORKS)}
        self.assertEqual(wifi.weakness(networks["HomeNet"]), "")
        self.assertEqual(wifi.weakness(networks["CoffeeShop"]), "open")
        self.assertEqual(wifi.weakness(networks[""]), "outdated")

    def test_channel_advice_avoids_crowded_channels(self):
        networks = wifi.parse_networks(ENGLISH_NETWORKS)
        usage = wifi.channel_usage(networks)
        self.assertEqual(usage["2.4 GHz"][11], 1)
        self.assertEqual(usage["5 GHz"][36], 1)
        # Interference weighs by signal: 11 carries a strong network and 9 overlaps 6;
        # channel 1 only hears one weak network, so it is the quietest of 1/6/11.
        self.assertEqual(wifi.best_channel(networks, "2.4 GHz"), 1)
        self.assertEqual(wifi.best_channel(networks, "5 GHz"), 40)


try:
    import tkinter as tk

    from weftscan.interface import theme
    from weftscan.interface.wifi_tab import WifiTab
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class Page(unittest.TestCase):

    def test_page_lists_networks_flags_weak_ones_and_advises(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover - CI without a display
            self.skipTest(f"no display: {exc}")
        self.addCleanup(root.destroy)
        root.withdraw()
        theme.setup_style(root)
        with mock.patch.object(wifi, "scan", return_value=([], [], "")):
            page = WifiTab(root, theme.Icons())
        page.show(wifi.parse_interfaces(SPANISH_INTERFACES), wifi.parse_networks(ENGLISH_NETWORKS))
        rows = [page._tree.item(iid) for iid in page._tree.get_children()]
        self.assertEqual([r["values"][0] for r in rows], ["HomeNet", "CoffeeShop", "(hidden)"])
        self.assertEqual([r["tags"] for r in rows][1:], [["weak"], ["weak"]])
        advice = page._advice.cget("text")
        self.assertIn("11", advice)                   # the router's channel is named
        self.assertIn("1", advice)                    # and the better one
        self.assertIn("INFINITUM8BBA", page._connection.cget("text"))


if __name__ == "__main__":
    unittest.main()
