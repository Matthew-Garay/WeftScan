"""Trusted devices for watch mode: MAC -> the name the user chose.

The file uses the format of Vigía Wi-Fi's ``conocidos.json`` (MAC in
lowercase with hyphens -> name), so that list can be copied in as it is.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Iterable

logger = logging.getLogger(__name__)

TRUST_NAME = "trusted.json"
_SEPARATORS = re.compile(r"[\s:.\-]")
_HEX12 = re.compile(r"[0-9a-f]{12}")


def normalize(mac: str | None) -> str | None:
    """Any MAC notation -> ``aa-bb-cc-dd-ee-ff``; None when it is not a MAC."""
    digits = _SEPARATORS.sub("", (mac or "").lower())
    if not _HEX12.fullmatch(digits):
        return None
    return "-".join(digits[i:i + 2] for i in range(0, 12, 2))


def watchable(mac: str) -> bool:
    """False for broadcast and multicast (ff-ff-…, 01-00-5e-…, 33-33-…): the group bit is set."""
    return not int(mac[:2], 16) & 1


def unknown(macs: Iterable[str | None], trusted: dict[str, str]) -> list[str]:
    """Normalised MACs of real devices that are not on the trusted list, in order."""
    found = []
    for mac in map(normalize, macs):
        if mac and watchable(mac) and mac not in trusted and mac not in found:
            found.append(mac)
    return found


def fresh_unknown(macs: Iterable[str | None], trusted: dict[str, str],
                  announced: set[str]) -> list[str]:
    """Unknown devices not announced yet this session; marks them as announced."""
    fresh = [mac for mac in unknown(macs, trusted) if mac not in announced]
    announced.update(fresh)
    return fresh


def load(path: Path) -> dict[str, str]:
    """The trusted list; entries that are not a valid MAC with a text name are dropped."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("Could not read the trusted list %s", path, exc_info=True)
        return {}
    if not isinstance(data, dict):
        return {}
    return {mac: name for mac, name in ((normalize(k), v) for k, v in data.items())
            if mac and isinstance(name, str)}


def save(trusted: dict[str, str], path: Path) -> None:
    """Write through a temporary file so a crash never leaves half a list."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(sorted(trusted.items())), indent=2, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(path)
