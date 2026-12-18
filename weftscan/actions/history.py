"""History of complete scans, one JSON file each, for trends and comparisons.

Files use the normal results format (:func:`exporter.export_json`), so any of
them also opens with *File › Open results*. Only complete scans are saved by
the window, so every point of a trend covers the whole range.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable

from ..analysis.stats import network_stats
from ..core.models import Device
from .exporter import export_json, load_json

logger = logging.getLogger(__name__)

HISTORY_DIR = Path.home() / ".weftscan" / "history"
#: Files kept; at one scan an hour that is over a week of trend.
KEEP = 200
_STAMP = "%Y%m%d-%H%M%S"


@dataclass(frozen=True)
class ScanSummary:
    when: datetime
    range: str
    total: int
    with_open_ports: int
    at_risk: int


def save_scan(devices: Iterable[Device], session: dict, folder: Path | None = None,
              keep: int = KEEP, when: datetime | None = None) -> Path:
    """Write one scan to the history and drop the oldest files beyond ``keep``."""
    folder = folder or HISTORY_DIR
    when = when or datetime.now()
    # Two scans in the same second must not overwrite each other; a later
    # stamp keeps the files in the order they were taken.
    while (folder / f"scan-{when.strftime(_STAMP)}.json").exists():
        when += timedelta(seconds=1)
    path = export_json(devices, folder / f"scan-{when.strftime(_STAMP)}.json", extra=session)
    for old in sorted(folder.glob("scan-*.json"))[:-keep]:
        try:
            old.unlink()
        except OSError:
            logger.warning("Could not remove old history file %s", old)
    return path


def load_history(folder: Path | None = None, limit: int = 30) -> list[ScanSummary]:
    """Summaries of the newest ``limit`` scans, oldest first; unreadable files skipped."""
    folder = folder or HISTORY_DIR
    summaries: list[ScanSummary] = []
    for path in sorted(folder.glob("scan-*.json"))[-limit:]:
        try:
            when = datetime.strptime(path.stem[len("scan-"):], _STAMP)
            devices, session = load_json(path)
        except ValueError:
            logger.warning("Skipping unreadable history file %s", path)
            continue
        stats = network_stats(devices)
        summaries.append(ScanSummary(when, str(session.get("range", "")), stats.total,
                                     stats.with_open_ports, stats.at_risk))
    return summaries
