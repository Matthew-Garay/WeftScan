"""The network map: the router in the middle and every device around it.

Devices sit on one ring (two on a large network), grouped by type so phones,
printers and cameras form visible clusters. A coloured halo carries the risk
level, always next to the device's name, never colour alone. A click selects
the device in the Devices table.
"""

from __future__ import annotations

import math
import tkinter as tk
from typing import Callable

from ..core.devicetype import category_name
from ..core.models import Device
from ..i18n import tr
from . import theme
from .widgets import display_name, ip_key

#: One ring holds this many devices; more go on a second, inner ring.
RING_CAPACITY = 24
MARGIN = 70
HIT_RADIUS = 26


def _centre(devices: list[Device]) -> Device:
    """The default gateway, else the first router, else the lowest address."""
    ordered = sorted(devices, key=lambda d: ip_key(d.ip_address))
    return (next((d for d in ordered if d.details.get("Role") == "Default gateway"), None)
            or next((d for d in ordered if d.category == "router"), None) or ordered[0])


def layout(devices: list[Device], width: int, height: int) -> dict[str, tuple[int, int]]:
    """IP -> (x, y): the centre device first, then the ring(s) grouped by type."""
    if not devices:
        return {}
    centre = _centre(devices)
    cx, cy = width // 2, height // 2
    placed = {centre.ip_address: (cx, cy)}
    others = sorted((d for d in devices if d is not centre),
                    key=lambda d: (d.category or "unknown", ip_key(d.ip_address)))
    radius = max(min(width, height) / 2 - MARGIN, 60)
    if len(others) <= RING_CAPACITY:
        rings = [(others, radius)]
    else:
        half = len(others) // 2
        rings = [(others[:half], radius * 0.58), (others[half:], radius)]
    for members, r in rings:
        for index, device in enumerate(members):
            angle = -math.pi / 2 + 2 * math.pi * index / len(members)
            placed[device.ip_address] = (round(cx + r * math.cos(angle)),
                                         round(cy + r * math.sin(angle)))
    return placed


class NetworkMap(tk.Canvas):
    """Draws :func:`layout` with icons, names and risk halos."""

    def __init__(self, master, icons: theme.Icons,
                 on_select: Callable[[str], None] | None = None):
        pal = theme.PALETTE
        super().__init__(master, background=pal.paper, highlightthickness=0)
        self._icons = icons
        self._on_select = on_select or (lambda _ip: None)
        self.devices: list[Device] = []
        self.positions: dict[str, tuple[int, int]] = {}
        self.bind("<Configure>", lambda e: self.redraw(e.width, e.height))
        self.bind("<Button-1>", lambda e: self.click_at(e.x, e.y))
        self.bind("<Motion>", self._hover)

    def show(self, devices: list[Device], aliases: dict[str, str] | None = None) -> None:
        self.devices, self._aliases = list(devices), aliases or {}
        self.redraw(self.winfo_width(), self.winfo_height())

    def redraw(self, width: int, height: int) -> None:
        pal = theme.PALETTE
        self.delete("all")
        if not self.devices:
            self.create_text(width / 2, height / 2, fill=pal.ink_3, font=theme.UI_FONT,
                             text=tr("Run a scan to draw the map of your network."))
            self.positions = {}
            return
        self.positions = layout(self.devices, max(width, 200), max(height, 200))
        by_ip = {d.ip_address: d for d in self.devices}
        centre_ip = next(iter(self.positions))
        cx, cy = self.positions[centre_ip]
        for ip, (x, y) in self.positions.items():
            if ip != centre_ip:
                self.create_line(cx, cy, x, y, fill=pal.hairline)
        halo = {"high": pal.danger, "medium": pal.warn}
        for ip, (x, y) in self.positions.items():
            device = by_ip[ip]
            level = "high" if device.risk_score >= 70 else "medium" if device.risk_score >= 40 else ""
            r = theme.px(24)
            self.create_oval(x - r, y - r, x + r, y + r, fill=pal.paper,
                             outline=halo.get(level, pal.hairline), width=3 if level else 1)
            self.create_image(x, y, image=self._icons.ui(device.category or "unknown", 32))
            name = self._aliases.get(ip) or display_name(device)
            self.create_text(x, y + r + theme.px(9), text=name[:22], fill=pal.ink,
                             font=theme.UI_FONT)
            if level:
                self.create_text(x, y + r + theme.px(22), fill=halo[level], font=theme.UI_FONT_BOLD,
                                 text=tr("High") if level == "high" else tr("Medium"))

    def _device_at(self, x: int, y: int) -> str:
        reach = theme.px(HIT_RADIUS)
        for ip, (px_, py) in self.positions.items():
            if (px_ - x) ** 2 + (py - y) ** 2 <= reach ** 2:
                return ip
        return ""

    def click_at(self, x: int, y: int) -> None:
        ip = self._device_at(x, y)
        if ip:
            self._on_select(ip)

    def _hover(self, event) -> None:
        self.delete("hover")
        ip = self._device_at(event.x, event.y)
        self.configure(cursor="hand2" if ip else "")
        if not ip:
            return
        device = next(d for d in self.devices if d.ip_address == ip)
        text = f"{ip}  ·  {tr(category_name(device.category or 'unknown'))}"
        pal = theme.PALETTE
        self.create_text(event.x + 14, event.y - 14, text=text, anchor="sw", fill=pal.ink,
                         font=theme.UI_FONT_BOLD, tags="hover")
