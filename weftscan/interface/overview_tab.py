"""The Overview page: the network in numbers.

Tiles for the headline counts, labelled bar charts for the breakdowns of the
current results, and a line of devices per scan over the scan history. Every
bar carries its value as text, so nothing is told by colour alone; status
colours appear only on the risk levels, next to their names.
"""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import Sequence

from ..actions.history import ScanSummary
from ..analysis.stats import network_stats
from ..core.devicetype import category_name
from ..core.models import KNOWN_SERVICES, Device
from ..i18n import tr
from . import theme
from .widgets import brand

#: (key, caption) of the tiles, left to right.
TILES = (("devices", "Devices"), ("open", "With open ports"), ("risk", "At risk"),
         ("new", "New"), ("gone", "Gone"))
#: (key, title) of the breakdown charts, in reading order (two per row).
CHARTS = (("types", "Devices by type"), ("vendors", "Top vendors"),
          ("risk", "Risk levels"), ("services", "Most exposed services"))
MAX_BARS = 8


class BarChart(tk.Canvas):
    """Horizontal bars, one series, each labelled with its name and value."""

    ROW = 22

    def __init__(self, master):
        pal = theme.PALETTE
        super().__init__(master, background=pal.paper, highlightthickness=0,
                         height=theme.px(self.ROW * 4))
        self.rows: list[tuple[str, int, str]] = []
        self.bind("<Configure>", lambda _e: self._draw())

    def show(self, rows: Sequence[tuple[str, int, str]]) -> None:
        self.rows = list(rows)[:MAX_BARS]
        self.configure(height=theme.px(self.ROW * max(len(self.rows), 1) + 6))
        self._draw()

    def _draw(self) -> None:
        pal = theme.PALETTE
        self.delete("all")
        width = self.winfo_width()
        if not self.rows:
            self.create_text(0, theme.px(self.ROW / 2), anchor="w", text=tr("No data yet"),
                             fill=pal.ink_3, font=theme.UI_FONT)
            return
        label_w = min(theme.px(170), int(width * 0.42))
        value_w = theme.px(36)
        span = max(width - label_w - value_w, 10)
        top = max(value for _l, value, _c in self.rows) or 1
        row = theme.px(self.ROW)
        for index, (label, value, colour) in enumerate(self.rows):
            y = index * row + row / 2
            self.create_text(0, y, anchor="w", text=label, fill=pal.ink_2, font=theme.UI_FONT)
            length = max(span * value / top, 2)
            # Rounded only at the data end; 4 px tall marks read as thin, quiet bars.
            self.create_rectangle(label_w, y - theme.px(5), label_w + length, y + theme.px(5),
                                  fill=colour, outline="")
            self.create_text(label_w + length + theme.px(6), y, anchor="w", text=str(value),
                             fill=pal.ink, font=theme.UI_FONT_BOLD)


class TrendChart(tk.Canvas):
    """Devices found per complete scan, oldest on the left, with hover read-out."""

    PAD_L, PAD_R, PAD_T, PAD_B = 40, 14, 12, 22

    def __init__(self, master):
        pal = theme.PALETTE
        super().__init__(master, background=pal.paper, highlightthickness=1,
                         highlightbackground=pal.hairline, height=theme.px(150))
        self._points: list[tuple[datetime, int]] = []
        self._xy: list[tuple[float, float, datetime, int]] = []
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda _e: self.delete("hover"))

    def show(self, points: Sequence[tuple[datetime, int]]) -> None:
        self._points = list(points)
        self._draw()

    def _draw(self) -> None:
        pal = theme.PALETTE
        self.delete("all")
        self._xy = []
        w, h = self.winfo_width(), self.winfo_height()
        if not self._points:
            self.create_text(w / 2, h / 2, text=tr("Run a complete scan to start the trend"),
                             fill=pal.ink_3, font=theme.UI_FONT)
            return
        left, right = theme.px(self.PAD_L), w - theme.px(self.PAD_R)
        top, bottom = theme.px(self.PAD_T), h - theme.px(self.PAD_B)
        peak = max(count for _when, count in self._points)
        ceiling = max(5, ((peak + 4) // 5) * 5)            # a round top: 5, 10, 15...
        for step in range(3):
            value = ceiling * step / 2
            y = bottom - (bottom - top) * step / 2
            self.create_line(left, y, right, y, fill=pal.hairline)
            self.create_text(left - 6, y, anchor="e", text=f"{value:g}", fill=pal.ink_3,
                             font=theme.UI_FONT)
        slots = max(len(self._points) - 1, 1)
        for index, (when, count) in enumerate(self._points):
            x = left + (right - left) * (index / slots if len(self._points) > 1 else 0.5)
            y = bottom - (bottom - top) * count / ceiling
            self._xy.append((x, y, when, count))
        line = [coordinate for x, y, _w, _c in self._xy for coordinate in (x, y)]
        if len(line) >= 4:
            self.create_line(*line, fill=pal.accent, width=2)
        for x, y, _when, _count in self._xy:
            self.create_oval(x - 4, y - 4, x + 4, y + 4, fill=pal.accent, outline=pal.paper,
                             width=2)
        first, last = self._points[0][0], self._points[-1][0]
        self.create_text(left, h - theme.px(4), anchor="sw", text=f"{first:%d %b %H:%M}",
                         fill=pal.ink_3, font=theme.UI_FONT)
        if len(self._points) > 1:
            self.create_text(right, h - theme.px(4), anchor="se", text=f"{last:%d %b %H:%M}",
                             fill=pal.ink_3, font=theme.UI_FONT)

    def _hover(self, event) -> None:
        self.delete("hover")
        if not self._xy:
            return
        x, y, when, count = min(self._xy, key=lambda point: abs(point[0] - event.x))
        pal = theme.PALETTE
        self.create_line(x, theme.px(self.PAD_T), x, self.winfo_height() - theme.px(self.PAD_B),
                         fill=pal.ink_3, dash=(2, 2), tags="hover")
        text = tr("{0}: {1} devices").format(f"{when:%d %b %H:%M}", count)
        anchor = "ne" if x > self.winfo_width() / 2 else "nw"
        self.create_text(x + (-6 if anchor == "ne" else 6), theme.px(self.PAD_T), text=text,
                         anchor=anchor, fill=pal.ink, font=theme.UI_FONT_BOLD, tags="hover")


class OverviewTab(ttk.Frame):
    """Headline numbers, breakdowns and the trend of the network."""

    def __init__(self, master, icons: theme.Icons):
        super().__init__(master, style="Paper.TFrame")
        self._icons = icons
        self._tiles: dict[str, ttk.Label] = {}
        self._charts: dict[str, BarChart] = {}
        # The page is taller than the default window: it scrolls instead of
        # cutting the trend off at the bottom.
        self._canvas = tk.Canvas(self, background=theme.PALETTE.paper, highlightthickness=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)
        self._body = ttk.Frame(self._canvas, style="Paper.TFrame")
        window = self._canvas.create_window(0, 0, window=self._body, anchor="nw")
        self._canvas.bind("<Configure>", lambda e: self._canvas.itemconfigure(window, width=e.width))
        self._body.bind("<Configure>", lambda _e: self._canvas.configure(
            scrollregion=self._canvas.bbox("all")))
        # The wheel scrolls this page only while the pointer is over it; nothing
        # else in the window uses a global wheel binding.
        self.bind("<Enter>", lambda _e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda _e: self.unbind_all("<MouseWheel>"))
        self._build()
        self.show([], [])

    def _wheel(self, event) -> None:
        self._canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def _build(self) -> None:
        pad = theme.px(16)
        page = self._body
        page.columnconfigure((0, 1), weight=1, uniform="half")
        ttk.Label(page, text=tr("Overview"), style="Title.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w")
        self._subtitle = ttk.Label(page, style="Secondary.TLabel")
        self._subtitle.grid(row=1, column=0, columnspan=2, sticky="w", pady=(theme.px(2), pad))

        tiles = ttk.Frame(page, style="Paper.TFrame")
        tiles.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, pad))
        for index, (key, caption) in enumerate(TILES):
            tiles.columnconfigure(index, weight=1, uniform="tile")
            tile = ttk.Frame(tiles, style="Paper.TFrame")
            tile.grid(row=0, column=index, sticky="w")
            self._tiles[key] = ttk.Label(tile, text="0", style="Kpi.TLabel")
            self._tiles[key].pack(anchor="w")
            ttk.Label(tile, text=tr(caption), style="PaperMuted.TLabel").pack(anchor="w")

        for index, (key, title) in enumerate(CHARTS):
            row, column = 3 + (index // 2) * 2, index % 2
            ttk.Label(page, text=tr(title), style="Subtitle.TLabel").grid(
                row=row, column=column, sticky="w", padx=(0 if column == 0 else pad, 0))
            chart = BarChart(page)
            chart.grid(row=row + 1, column=column, sticky="new",
                       padx=(0 if column == 0 else pad, pad if column == 0 else 0),
                       pady=(theme.px(4), pad))
            self._charts[key] = chart

        ttk.Label(page, text=tr("Devices per scan"), style="Subtitle.TLabel").grid(
            row=7, column=0, columnspan=2, sticky="w")
        self._trend = TrendChart(page)
        self._trend.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(theme.px(4), pad))

    def show(self, devices: list[Device], history: list[ScanSummary], new: int = 0,
             gone: int = 0, scanned: str = "") -> None:
        """Redraw from the current results and the saved history."""
        pal = theme.PALETTE
        stats = network_stats(devices)
        for key, value in (("devices", stats.total), ("open", stats.with_open_ports),
                           ("risk", stats.at_risk), ("new", new), ("gone", gone)):
            self._tiles[key].configure(text=str(value))
        self._subtitle.configure(
            text=tr("{0} devices on {1}").format(stats.total, scanned) if scanned and devices
            else tr("Press Scan to find the devices on your network."))
        self._charts["types"].show([(tr(category_name(key)), count, pal.accent)
                                    for key, count in stats.by_category])
        self._charts["vendors"].show([(brand(name), count, pal.accent)
                                      for name, count in stats.by_vendor])
        levels = (("high", "High", pal.danger), ("medium", "Medium", pal.warn),
                  ("low", "Low", pal.accent_muted), ("none", "No findings", pal.ink_3))
        self._charts["risk"].show([(tr(label), stats.by_risk[key], colour)
                                   for key, label, colour in levels] if devices else [])
        self._charts["services"].show([
            (f"{port} {KNOWN_SERVICES.get(port, '')}".strip(), count, pal.accent)
            for port, count in stats.top_ports])
        self._trend.show([(summary.when, summary.total) for summary in history])
