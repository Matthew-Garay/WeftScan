"""History of complete scans, one JSON file each, for trends and comparisons.

Files use the normal results format (:func:`exporter.export_json`), so any of
them also opens with *File › Open results*. Only complete scans are saved by
the window, so every point of a trend covers the whole range.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable

from ..analysis.stats import network_stats
from ..core.models import Device, csv_safe
from ..core.paths import data_dir
from .exporter import export_json, load_json

logger = logging.getLogger(__name__)

HISTORY_DIR = data_dir() / "history"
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
            _parsed.pop(old, None)
        except OSError:
            logger.warning("Could not remove old history file %s", old)
    return path


def scans(folder: Path | None = None, limit: int = KEEP):
    """``(when, path, devices, session)`` of the newest ``limit`` scans, oldest first."""
    folder = folder or HISTORY_DIR
    for path in sorted(folder.glob("scan-*.json"))[-limit:]:
        try:
            when = datetime.strptime(path.stem[len("scan-"):], _STAMP)
            devices, session = _load(path)
        except (ValueError, OSError):
            logger.warning("Skipping unreadable history file %s", path)
            continue
        yield when, path, devices, session


#: path -> (modification time, devices, session). Opening a file costs ~20 ms
#: (antivirus), so 200 files froze the window for seconds after every scan;
#: now only a new or changed file is read. Callers copy before changing a device.
_parsed: dict[Path, tuple[int, list[Device], dict]] = {}


def _load(path: Path) -> tuple[list[Device], dict]:
    stamp = path.stat().st_mtime_ns
    cached = _parsed.get(path)
    if cached is None or cached[0] != stamp:
        cached = _parsed[path] = (stamp, *load_json(path))
    return cached[1], cached[2]


def load_history(folder: Path | None = None, limit: int = 30) -> list[ScanSummary]:
    """Summaries of the newest ``limit`` scans, oldest first; unreadable files skipped."""
    summaries: list[ScanSummary] = []
    for when, _path, devices, session in scans(folder, limit):
        stats = network_stats(devices)
        summaries.append(ScanSummary(when, str(session.get("range", "")), stats.total,
                                     stats.with_open_ports, stats.at_risk))
    return summaries


def device_identity(device: Device) -> str:
    """The same device across scans: its MAC (upper case), else its IP."""
    return (device.mac_address or "").upper() or device.ip_address


@dataclass
class SeenRecord:
    """One device's track record over the saved scans."""

    first_seen: datetime
    last_seen: datetime
    times_seen: int
    ips: list[str]
    device: Device            # as seen in the latest scan that found it


def inventory(folder: Path | None = None, limit: int = KEEP) -> dict[str, SeenRecord]:
    """Every device the history has seen, keyed by :func:`device_identity`."""
    records: dict[str, SeenRecord] = {}
    for when, _path, devices, _session in scans(folder, limit):
        for device in devices:
            key = device_identity(device)
            record = records.get(key)
            if record is None:
                records[key] = SeenRecord(when, when, 1, [device.ip_address], device)
                continue
            record.last_seen, record.device = when, device
            record.times_seen += 1
            if device.ip_address not in record.ips:
                record.ips.append(device.ip_address)
    return records


@dataclass
class ScanDiff:
    """What changed between two scans, matched by :func:`device_identity`."""

    new: list[Device]
    gone: list[Device]
    opened: dict[str, list[int]]          # IP (newer scan) -> ports now open
    closed: dict[str, list[int]]          # IP (newer scan) -> ports no longer open
    risk: dict[str, tuple[int, int]]      # IP (newer scan) -> (before, after)

    @property
    def is_empty(self) -> bool:
        return not (self.new or self.gone or self.opened or self.closed or self.risk)


def compare_scans(older: list[Device], newer: list[Device]) -> ScanDiff:
    """Devices that appeared or left, ports opened or closed, risk that moved."""
    before = {device_identity(d): d for d in older}
    after = {device_identity(d): d for d in newer}
    diff = ScanDiff([after[k] for k in after if k not in before],
                    [before[k] for k in before if k not in after], {}, {}, {})
    for key in after.keys() & before.keys():
        now, then = after[key], before[key]
        ports_now = {p.number for p in now.open_ports if p.is_open}
        ports_then = {p.number for p in then.open_ports if p.is_open}
        if ports_now - ports_then:
            diff.opened[now.ip_address] = sorted(ports_now - ports_then)
        if ports_then - ports_now:
            diff.closed[now.ip_address] = sorted(ports_then - ports_now)
        if now.risk_score != then.risk_score:
            diff.risk[now.ip_address] = (then.risk_score, now.risk_score)
    return diff


INVENTORY_COLUMNS = ("identity", "name", "type", "vendor", "model", "first_seen", "last_seen",
                     "times_seen", "ips", "last_ip", "in_last_scan")


def export_inventory(records: dict[str, SeenRecord], path: str | Path,
                     names: dict[str, str] | None = None, present: set[str] | None = None) -> Path:
    """Every device ever seen as CSV (UTF-8 with BOM, so Excel opens accents right).

    ``names`` maps identity -> the user's own name; ``present`` holds the
    identities found by the scan on screen.
    """
    target = Path(path).with_suffix(".csv")
    target.parent.mkdir(parents=True, exist_ok=True)
    names, present = names or {}, present or set()
    ordered = sorted(records.items(), key=lambda item: item[1].last_seen, reverse=True)
    with target.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(INVENTORY_COLUMNS)
        for key, record in ordered:
            device = record.device
            writer.writerow(map(csv_safe, [key, names.get(key) or device.hostname, device.category,
                             device.vendor, device.model,
                             f"{record.first_seen:%Y-%m-%d %H:%M}",
                             f"{record.last_seen:%Y-%m-%d %H:%M}", record.times_seen,
                             " ".join(record.ips), device.ip_address,
                             "yes" if key in present else "no"]))
    return target
