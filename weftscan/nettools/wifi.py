"""Wi-Fi analyzer: the current connection, the networks around and channel advice.

Everything comes from Windows' ``netsh wlan``, whose labels are translated
("Signal", "Señal", "Signal"…). The parser leans on what never changes —
"SSID", "BSSID", MAC addresses, "%", "802.11…", "GHz", "(Mbps)", "Rssi" — and
on a short list of channel/authentication/cipher labels in the five languages
the app ships.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field

import subprocess

from ..core.ping import console_encoding

_CHANNEL = {"channel", "canal", "kanal", "canale"}
_AUTH = {"authentication", "autenticacion", "autenticacao", "authentification",
         "authentifizierung"}
_CIPHER = {"encryption", "cipher", "cifrado", "codificacao", "criptografia", "chiffrement",
           "verschlusselung"}
_MAC = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$", re.I)
#: Non-overlapping 2.4 GHz channels, and 5 GHz channels every client supports (no DFS).
CHANNELS_24 = (1, 6, 11)
CHANNELS_5 = (36, 40, 44, 48, 149, 153, 157, 161)


@dataclass
class Link:
    """The adapter's current connection (one per Wi-Fi adapter)."""

    name: str = ""
    ssid: str = ""
    bssid: str = ""
    band: str = ""
    channel: int | None = None
    radio: str = ""
    auth: str = ""
    cipher: str = ""
    signal: int | None = None
    rssi: int | None = None
    rx_mbps: float | None = None
    tx_mbps: float | None = None


@dataclass
class AccessPoint:
    bssid: str
    signal: int | None = None
    radio: str = ""
    band: str = ""
    channel: int | None = None


@dataclass
class Network:
    ssid: str
    auth: str = ""
    cipher: str = ""
    bssids: list[AccessPoint] = field(default_factory=list)


def _plain(text: str) -> str:
    """Lower case without accents: 'Autenticación' -> 'autenticacion'."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower())
                   if not unicodedata.combining(c)).strip()


def _split(line: str) -> tuple[str, str]:
    key, _, value = line.partition(":")
    return key.strip(), value.strip()


def _band(value: str) -> str:
    match = re.search(r"(\d+)(?:[.,](\d+))?\s*GHz", value, re.I)
    if not match:
        return ""
    return f"{match[1]}.{match[2]} GHz" if match[2] else f"{match[1]} GHz"


def _number(value: str, kind=int):
    match = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", "."))
    return kind(float(match[0])) if match else None


def _fill(target, key: str, value: str) -> None:
    """Set whichever field this line carries, recognised by label or by value."""
    plain = _plain(key)
    if plain == "ssid":
        target.ssid = value
    elif "bssid" in plain and _MAC.match(value):
        target.bssid = value.lower()
    elif plain in _CHANNEL:
        target.channel = _number(value)
    elif plain in _AUTH:
        target.auth = value
    elif plain in _CIPHER:
        target.cipher = value
    elif plain == "rssi":
        target.rssi = _number(value)
    elif re.fullmatch(r"\d+\s*%", value):
        target.signal = _number(value)
    elif re.match(r"802\.11", value):
        target.radio = value
    elif _band(value) and len(value) < 12:
        target.band = _band(value)
    elif "(mbps)" in plain and isinstance(target, Link):
        speed = _number(value, float)
        if target.rx_mbps is None:
            target.rx_mbps = speed          # netsh lists receive before transmit
        elif target.tx_mbps is None:
            target.tx_mbps = speed


def parse_interfaces(text: str) -> list[Link]:
    """Connected Wi-Fi adapters from ``netsh wlan show interfaces``."""
    links, current = [], None
    for line in text.splitlines():
        if not line.strip():
            if current is not None and current.ssid:
                links.append(current)
            current = None
            continue
        if ":" not in line or not line.startswith("    "):
            continue
        key, value = _split(line)
        if current is None:
            current = Link(name=value)          # the first line of a block names it
            continue
        _fill(current, key, value)
    if current is not None and current.ssid:
        links.append(current)
    return links


def parse_networks(text: str) -> list[Network]:
    """Visible networks and their access points from ``netsh wlan show networks mode=bssid``."""
    networks: list[Network] = []
    point: AccessPoint | None = None
    for line in text.splitlines():
        header = re.match(r"^SSID \d+\s*:\s?(.*)$", line)
        if header:
            networks.append(Network(ssid=header[1].strip()))
            point = None
            continue
        if not networks or ":" not in line:
            continue
        key, value = _split(line)
        if "bssid" in _plain(key) and _MAC.match(value):
            point = AccessPoint(bssid=value.lower())
            networks[-1].bssids.append(point)
        elif point is None:
            _fill(networks[-1], key, value)
        else:
            _fill(point, key, value)
    return networks


def weakness(network: Network) -> str:
    """"open", "outdated" (WEP, WPA1, TKIP) or "" for WPA2/WPA3 with CCMP/GCMP."""
    auth, cipher = network.auth.upper(), network.cipher.upper()
    if "WPA" not in auth and "SAE" not in auth and "OWE" not in auth:
        return "open" if "WEP" not in (auth + cipher) else "outdated"
    if re.search(r"\bWPA-|WPA\b(?!2|3)", auth) or "TKIP" in cipher or "WEP" in cipher:
        return "outdated"
    return ""


def channel_usage(networks: list[Network]) -> dict[str, dict[int, int]]:
    """Access points per channel, by band ("2.4 GHz", "5 GHz", "6 GHz")."""
    usage: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for network in networks:
        for point in network.bssids:
            if point.channel and point.band:
                usage[point.band][point.channel] += 1
    return {band: dict(sorted(counts.items())) for band, counts in usage.items()}


def best_channel(networks: list[Network], band: str) -> int | None:
    """The least crowded standard channel: neighbours weigh by their signal."""
    candidates = CHANNELS_24 if band.startswith("2.4") else CHANNELS_5
    points = [p for n in networks for p in n.bssids if p.band == band and p.channel]
    # 2.4 GHz channels 20 MHz wide overlap up to four channels away; 5 GHz ones do not.
    reach = 4 if band.startswith("2.4") else 0
    load = {c: sum(p.signal or 0 for p in points if abs(p.channel - c) <= reach)
            for c in candidates}
    return min(candidates, key=lambda c: (load[c], candidates.index(c)))


def _netsh(*args: str) -> tuple[int, str]:
    """Run ``netsh wlan …``; its output is UTF-8 on some builds and the OEM page on others."""
    try:
        done = subprocess.run(["netsh", "wlan", *args], capture_output=True, timeout=15,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    raw = done.stdout or done.stderr
    try:
        return done.returncode, raw.decode("utf-8")
    except UnicodeDecodeError:
        return done.returncode, raw.decode(console_encoding(), "replace")


def scan() -> tuple[list[Link], list[Network], str]:
    """Run netsh; returns (links, networks, problem) where problem explains no data."""
    code, interfaces = _netsh("show", "interfaces")
    if code != 0 and not parse_interfaces(interfaces):
        return [], [], interfaces.strip() or "netsh wlan is not available"
    _code, around = _netsh("show", "networks", "mode=bssid")
    networks = parse_networks(around)
    problem = "" if networks else around.strip().splitlines()[0] if around.strip() else ""
    return parse_interfaces(interfaces), networks, problem
