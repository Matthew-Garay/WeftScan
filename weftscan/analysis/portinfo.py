"""Plain-language meaning of common ports, and whether they suit the device.

Shown under each open port in the details panel, for readers who do not know
what "9100/tcp" means. ``usual`` lists the device categories where the port is
expected; an open port outside them is worth a second look, not an alarm.
"""

from __future__ import annotations

from ..core import devicetype as dt
from ..i18n import tr

_ANY = frozenset()
_PCS = frozenset({dt.COMPUTER, dt.LAPTOP, dt.SERVER, dt.THIS_COMPUTER})
_NET = dt.INFRASTRUCTURE
_WEB = _NET | dt.EMBEDDED | frozenset({dt.SERVER})

#: port -> (meaning, categories where it is usual; empty = anywhere).
PORTS: dict[int, tuple[str, frozenset[str]]] = {
    21: ("File transfer (FTP). Sends passwords unencrypted.", _NET | {dt.STORAGE, dt.SERVER}),
    22: ("Remote command line (SSH), encrypted.", _NET | _PCS | {dt.STORAGE}),
    23: ("Remote command line (Telnet), unencrypted. Should be off.", _ANY),
    25: ("Mail server (SMTP).", frozenset({dt.SERVER})),
    53: ("Name service (DNS): turns names into addresses.", _NET | {dt.SERVER}),
    80: ("Web page (HTTP), often a settings page. Unencrypted.", _WEB),
    110: ("Mail download (POP3).", frozenset({dt.SERVER})),
    135: ("Windows remote services (RPC).", _PCS),
    139: ("Windows file and printer sharing (older NetBIOS).", _PCS | {dt.STORAGE}),
    143: ("Mail access (IMAP).", frozenset({dt.SERVER})),
    443: ("Encrypted web page (HTTPS), often a settings page.", _WEB | _PCS),
    445: ("Windows file sharing (SMB): shared folders.", _PCS | {dt.STORAGE}),
    515: ("Printing (LPD).", frozenset({dt.PRINTER})),
    548: ("Mac file sharing (AFP).", frozenset({dt.STORAGE, dt.COMPUTER, dt.LAPTOP})),
    554: ("Video stream (RTSP), typical of cameras and TVs.",
          frozenset({dt.CAMERA, dt.TV, dt.MEDIA})),
    631: ("Printing over the network (IPP).", frozenset({dt.PRINTER}) | _PCS),
    1900: ("Automatic device discovery (UPnP).", _ANY),
    1883: ("Smart-home messaging (MQTT), often unencrypted.", frozenset({dt.SMART_HOME, dt.SERVER})),
    3306: ("Database (MySQL). Should not face the whole network.", frozenset({dt.SERVER})),
    3389: ("Remote desktop (RDP): control of the whole PC.", _PCS),
    5000: ("Web settings or media service (UPnP, NAS).", _WEB),
    5353: ("Local name announcements (mDNS).", _ANY),
    5432: ("Database (PostgreSQL). Should not face the whole network.", frozenset({dt.SERVER})),
    5900: ("Remote screen (VNC): control of the whole device.", _PCS),
    7000: ("Screen mirroring (AirPlay).", frozenset({dt.TV, dt.MEDIA, dt.SPEAKER, dt.COMPUTER})),
    8008: ("Casting (Chromecast / Google Cast).", frozenset({dt.TV, dt.MEDIA, dt.SPEAKER})),
    8009: ("Casting (Chromecast / Google Cast).", frozenset({dt.TV, dt.MEDIA, dt.SPEAKER})),
    8080: ("Alternative web page, often a settings page.", _WEB | _PCS),
    8443: ("Alternative encrypted web page.", _WEB | _PCS),
    9100: ("Direct printing (raw/JetDirect).", frozenset({dt.PRINTER})),
}


def explain(port: int, category: str = "") -> str:
    """One or two sentences about ``port``; "" for ports not in the table."""
    entry = PORTS.get(port)
    if entry is None:
        return ""
    meaning, usual = entry
    text = tr(meaning)
    if usual and category and category not in (dt.UNKNOWN, "") and category not in usual:
        text += " " + tr("Unusual on this type of device: check whether it is needed.")
    return text
