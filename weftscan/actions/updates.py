"""Is there a newer WeftScan? One request to GitHub's public releases API.

Runs once per start (it can be turned off in Settings) and from
*Help › Check for updates*. Sends nothing but the request itself.
"""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Callable

LATEST = "https://api.github.com/repos/Matthew-Garay/WeftScan/releases/latest"
RELEASES_PAGE = "https://github.com/Matthew-Garay/WeftScan/releases/latest"


def parse_version(text: str) -> tuple[int, ...]:
    """'v5.3.0' -> (5, 3, 0); anything unreadable -> ()."""
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", text.strip())
    return tuple(int(part) for part in match[1].split(".")) if match else ()


def _fetch() -> dict:
    request = urllib.request.Request(LATEST, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "WeftScan update check"})
    with urllib.request.urlopen(request, timeout=8) as response:  # noqa: S310 - fixed https URL
        return json.loads(response.read(200_000).decode("utf-8"))


def newer_release(current: str, fetch: Callable[[], dict] = _fetch) -> str | None:
    """The newer version, "" when ``current`` is the latest, None when GitHub could not be asked."""
    try:
        latest = parse_version(str(fetch().get("tag_name", "")))
    except Exception:  # noqa: BLE001 - offline, rate-limited or a proxy in the way
        return None
    if not latest:
        return None
    return ".".join(map(str, latest)) if latest > parse_version(current) else ""
