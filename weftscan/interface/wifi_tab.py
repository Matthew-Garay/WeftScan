"""The Wi-Fi page: your connection, the networks around and the best channel."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from ..i18n import tr
from ..nettools import wifi
from . import theme
from .overview_tab import BarChart
from .widgets import scrolled

#: Network table columns: (key, heading, width).
COLUMNS = (("ssid", "Network", 220), ("signal", "Signal", 70), ("channel", "Channel", 70),
           ("band", "Band", 80), ("security", "Security", 260))


class WifiTab(ttk.Frame):
    """Reads ``netsh wlan`` on a worker thread and shows the result."""

    def __init__(self, master, icons: theme.Icons):
        super().__init__(master, style="Paper.TFrame")
        self._icons = icons
        self._result: tuple | None = None
        self.networks: list[wifi.Network] = []
        self.links: list[wifi.Link] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        pad = theme.px(16)
        self.columnconfigure((0, 1), weight=1, uniform="half")
        self.rowconfigure(4, weight=1)
        header = ttk.Frame(self, style="Paper.TFrame")
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text=tr("Wi-Fi"), style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self._subtitle = ttk.Label(header, style="Secondary.TLabel")
        self._subtitle.grid(row=1, column=0, sticky="w", pady=(theme.px(2), 0))
        self._refresh_btn = ttk.Button(header, text=tr("Refresh"), command=self.refresh)
        self._refresh_btn.grid(row=0, column=1, rowspan=2, sticky="e")

        ttk.Label(self, text=tr("Your connection"), style="Subtitle.TLabel").grid(
            row=1, column=0, sticky="w", pady=(pad, theme.px(4)))
        self._connection = ttk.Label(self, style="Paper.TLabel", justify="left")
        self._connection.grid(row=2, column=0, sticky="nw", padx=(0, pad))
        ttk.Label(self, text=tr("Channel advice"), style="Subtitle.TLabel").grid(
            row=1, column=1, sticky="w", pady=(pad, theme.px(4)))
        self._advice = ttk.Label(self, style="Paper.TLabel", justify="left",
                                 wraplength=theme.px(420))
        self._advice.grid(row=2, column=1, sticky="nw")

        ttk.Label(self, text=tr("Networks around you"), style="Subtitle.TLabel").grid(
            row=3, column=0, sticky="w", pady=(pad, theme.px(4)))
        table, self._tree = scrolled(self, lambda parent: ttk.Treeview(
            parent, columns=[c[0] for c in COLUMNS], show="headings", style="Results.Treeview"))
        table.grid(row=4, column=0, sticky="nsew", padx=(0, pad))
        for key, heading, width in COLUMNS:
            self._tree.heading(key, text=tr(heading), anchor="w")
            self._tree.column(key, width=theme.px(width), anchor="w")
        self._tree.tag_configure("weak", foreground=theme.PALETTE.danger)

        charts = ttk.Frame(self, style="Paper.TFrame")
        charts.grid(row=3, column=1, rowspan=2, sticky="nsew", pady=(pad, 0))
        charts.columnconfigure(0, weight=1)
        self._charts: dict[str, BarChart] = {}
        for row, band in enumerate(("2.4 GHz", "5 GHz")):
            ttk.Label(charts, text=tr("Access points per channel ({0})").format(band),
                      style="Subtitle.TLabel").grid(row=row * 2, column=0, sticky="w")
            chart = BarChart(charts)
            chart.grid(row=row * 2 + 1, column=0, sticky="new", pady=(theme.px(4), pad))
            self._charts[band] = chart

    # -- data ------------------------------------------------------------------ #
    def refresh(self) -> None:
        """Read netsh again on a worker thread; the page updates when it answers."""
        self._refresh_btn.state(["disabled"])
        self._subtitle.configure(text=tr("Reading Wi-Fi networks…"))
        self._result = None

        def work():
            try:
                self._result = wifi.scan()
            except Exception as exc:  # noqa: BLE001 - netsh missing, no adapter...
                self._result = ([], [], str(exc))
        threading.Thread(target=work, name="wifi-scan", daemon=True).start()
        self.after(100, self._wait)

    def _wait(self) -> None:
        if self._result is None:
            try:
                self.after(150, self._wait)
            except tk.TclError:
                pass
            return
        self.show(*self._result)

    def show(self, links: list[wifi.Link], networks: list[wifi.Network], problem: str = "") -> None:
        self.links, self.networks = links, networks
        try:
            self._refresh_btn.state(["!disabled"])
        except tk.TclError:
            return
        self._subtitle.configure(
            text=tr("{0} networks visible").format(len(networks)) if networks
            else (problem or tr("No Wi-Fi networks visible. Windows may need Location turned on "
                                "for apps to list them.")))
        self._connection.configure(text="\n\n".join(self._describe(link) for link in links)
                                   or tr("Not connected to Wi-Fi."))
        self._fill_table(networks)
        usage = wifi.channel_usage(networks)
        pal = theme.PALETTE
        for band, chart in self._charts.items():
            chart.show([(tr("Channel {0}").format(ch), count, pal.accent)
                        for ch, count in sorted(usage.get(band, {}).items(),
                                                key=lambda item: (-item[1], item[0]))])
        self._advice.configure(text=self._advise(links, networks))

    @staticmethod
    def _describe(link: wifi.Link) -> str:
        speed = (f"{link.rx_mbps:g} / {link.tx_mbps:g} Mbps"
                 if link.rx_mbps is not None and link.tx_mbps is not None else "-")
        rows = ((tr("Adapter"), link.name), (tr("Network"), link.ssid),
                (tr("Signal"), f"{link.signal}%" + (f"  ({link.rssi} dBm)" if link.rssi else "")
                 if link.signal is not None else "-"),
                (tr("Band"), link.band or "-"),
                (tr("Channel"), str(link.channel) if link.channel else "-"),
                (tr("Standard"), link.radio or "-"),
                (tr("Security"), " / ".join(filter(None, (link.auth, link.cipher))) or "-"),
                (tr("Speed (receive / send)"), speed))
        return "\n".join(f"{label}:  {value}" for label, value in rows)

    def _fill_table(self, networks: list[wifi.Network]) -> None:
        self._tree.delete(*self._tree.get_children())
        notes = {"open": tr("Open: no encryption"),
                 "outdated": tr("Outdated security (WEP, WPA or TKIP)")}
        rows = []
        for network in networks:
            strongest = max(network.bssids, key=lambda p: p.signal or 0, default=None)
            weak = wifi.weakness(network)
            # The cipher only matters when it is the weak part (TKIP, WEP, none).
            security = " / ".join(filter(None, (network.auth, network.cipher))) if weak \
                else network.auth
            rows.append((strongest.signal or 0 if strongest else 0, network.ssid or tr("(hidden)"),
                         strongest, (notes[weak] + "  ·  " + security) if weak else security,
                         "weak" if weak else ""))
        for signal, ssid, point, security, tag in sorted(rows, key=lambda r: -r[0]):
            self._tree.insert("", "end", tags=(tag,), values=(
                ssid, f"{signal}%", point.channel if point and point.channel else "",
                point.band if point else "", security))

    @staticmethod
    def _advise(links: list[wifi.Link], networks: list[wifi.Network]) -> str:
        if not networks:
            return tr("Refresh once Windows lists the networks around you.")
        lines = []
        for band in ("2.4 GHz", "5 GHz"):
            best = wifi.best_channel(networks, band)
            mine = next((link.channel for link in links if link.band == band and link.channel), None)
            if mine is None:
                lines.append(tr("{0}: channel {1} is the least crowded.").format(band, best))
            elif mine == best:
                lines.append(tr("{0}: your router already uses the best channel ({1}).").format(
                    band, mine))
            else:
                lines.append(tr("{0}: your router uses channel {1}; channel {2} is less crowded. "
                                "Change it in the router's Wi-Fi settings.").format(band, mine, best))
        return "\n\n".join(lines)
