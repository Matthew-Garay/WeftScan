"""Statistics of one scan, for the Overview page and the reports.

Pure numbers: no tkinter, no network. Only ports that are open count, since
``Device.open_ports`` also keeps closed and filtered answers.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from ..core.models import Device

#: Risk bands, the same thresholds the device table uses (High / Medium / Low).
RISK_BANDS = (("high", 70), ("medium", 40), ("low", 1))


@dataclass
class NetworkStats:
    total: int = 0
    with_open_ports: int = 0
    at_risk: int = 0
    by_category: list[tuple[str, int]] = field(default_factory=list)
    by_vendor: list[tuple[str, int]] = field(default_factory=list)
    by_risk: dict[str, int] = field(default_factory=dict)
    top_ports: list[tuple[int, int]] = field(default_factory=list)


def _ranked(counter: Counter, limit: int | None = None) -> list:
    """Most frequent first; ties in key order, so the result never shuffles."""
    return sorted(counter.items(), key=lambda item: (-item[1], item[0]))[:limit]


def risk_band(score: int) -> str:
    return next((name for name, floor in RISK_BANDS if score >= floor), "none")


def network_stats(devices: list[Device]) -> NetworkStats:
    """Totals and breakdowns of one scan's devices."""
    open_sets = [{p.number for p in d.open_ports if p.is_open} for d in devices]
    by_risk = dict.fromkeys(["high", "medium", "low", "none"], 0)
    for device in devices:
        by_risk[risk_band(device.risk_score)] += 1
    return NetworkStats(
        total=len(devices),
        with_open_ports=sum(1 for ports in open_sets if ports),
        at_risk=sum(1 for d in devices if d.risk_score >= 40),
        by_category=_ranked(Counter(d.category or "unknown" for d in devices)),
        by_vendor=_ranked(Counter(d.vendor for d in devices if d.vendor), 8),
        by_risk=by_risk,
        top_ports=_ranked(Counter(port for ports in open_sets for port in ports), 10),
    )
