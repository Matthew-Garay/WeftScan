"""The Monitor tab: keep pinging chosen hosts and alert on state changes.

The polling itself lives in :class:`weftscan.nettools.monitor.Monitor`,
which runs on its own thread and reports through a queue. This tab only
adds and removes hosts, refreshes the grid once a second, draws the latency
of the selected host and logs the transitions.
"""

from __future__ import annotations

import queue
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Sequence

from ..core.devicetype import category_name
from ..i18n import tr
from ..nettools.monitor import STATUS_DOWN, STATUS_UP, Monitor, export_csv
from . import theme
from .widgets import CheckBox, ip_key, scrolled, text_box

COLUMNS: tuple[tuple[str, int], ...] = (
    ("Host", 170), ("IP", 108), ("Status", 78), ("Last", 64), ("Average", 70),
    ("P95", 62), ("Jitter", 62), ("Uptime", 66), ("Checks", 60), ("Lost", 50),
    ("Changed", 72),
)
INTERVALS = ("2", "5", "10", "30", "60")
REFRESH_MS = 1000
STATUS_TEXT = {STATUS_UP: "Up", STATUS_DOWN: "Down"}

#: (ip, label, category) of every device the last scan found.
DeviceSource = Callable[[], Sequence[tuple[str, str, str]]]


def summary(rows: Sequence[dict]) -> str:
    """One line over every watched host: counts per state and mean latency."""
    if not rows:
        return tr("Nothing watched yet.")
    up = sum(r["status"] == STATUS_UP for r in rows)
    down = sum(r["status"] == STATUS_DOWN for r in rows)
    waiting = len(rows) - up - down
    parts = [tr("{0} watched").format(len(rows)), tr("{0} up").format(up),
             tr("{0} down").format(down)]
    if waiting:
        parts.append(tr("{0} checking").format(waiting))
    averages = [r["avg"] for r in rows if r["avg"] is not None]
    if averages:
        parts.append(tr("average {0:.0f} ms").format(sum(averages) / len(averages)))
    return "  ·  ".join(parts)


class LatencyChart(tk.Canvas):
    """Latency of one host over its recent checks, with hover read-out."""

    PAD_L, PAD_R, PAD_T, PAD_B = 60, 12, 10, 22

    def __init__(self, master):
        pal = theme.PALETTE
        super().__init__(master, background=pal.paper, highlightthickness=1,
                         highlightbackground=pal.hairline, height=theme.px(170))
        self._history: list[float | None] = []
        self._points: list[tuple[float, float | None]] = []
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda _e: self.delete("hover"))

    def show(self, history: Sequence[float | None]) -> None:
        if list(history) != self._history:
            self._history = list(history)
            self._draw()

    def _draw(self) -> None:
        pal = theme.PALETTE
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        left, right = theme.px(self.PAD_L), w - theme.px(self.PAD_R)
        top, bottom = theme.px(self.PAD_T), h - theme.px(self.PAD_B)
        self._points = []
        if right - left < 40 or bottom - top < 30:
            return
        answered = [v for v in self._history if v is not None]
        if not self._history:
            self.create_text(w / 2, h / 2, text=tr("Select a host to see its latency"),
                             fill=pal.ink_3, font=theme.UI_FONT)
            return
        # A round ceiling keeps the grid labels readable (10, 20, 50, 100...).
        peak = max(answered, default=1.0)
        ceiling = next(c for c in (5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10**9)
                       if c >= peak)
        for step in range(3):
            value = ceiling * step / 2
            y = bottom - (bottom - top) * step / 2
            self.create_line(left, y, right, y, fill=pal.hairline)
            self.create_text(left - 6, y, text=tr("{0:g} ms").format(value), anchor="e",
                             fill=pal.ink_3, font=theme.UI_FONT)
        slots = max(len(self._history) - 1, 1)
        line: list[float] = []
        for i, value in enumerate(self._history):
            x = left + (right - left) * i / slots
            if value is None:
                self._points.append((x, None))
                if len(line) >= 4:
                    self.create_line(*line, fill=pal.accent, width=2, smooth=False)
                line = []
                self.create_text(x, bottom - theme.px(6), text="×", fill=pal.danger,
                                 font=theme.UI_FONT_BOLD)
                continue
            y = bottom - (bottom - top) * min(value / ceiling, 1.0)
            self._points.append((x, value))
            line += [x, y]
        if len(line) >= 4:
            self.create_line(*line, fill=pal.accent, width=2)
        elif len(line) == 2:
            self.create_oval(line[0] - 3, line[1] - 3, line[0] + 3, line[1] + 3,
                             fill=pal.accent, outline=pal.paper)
        self.create_text(left, h - theme.px(4), anchor="sw", fill=pal.ink_3,
                         font=theme.UI_FONT,
                         text=tr("Last {0} checks, oldest on the left").format(len(self._history))
                              + ("   × " + tr("no answer") if None in self._history else ""))

    def _hover(self, event) -> None:
        self.delete("hover")
        if not self._points:
            return
        x, value = min(self._points, key=lambda p: abs(p[0] - event.x))
        pal = theme.PALETTE
        self.create_line(x, theme.px(self.PAD_T), x, self.winfo_height() - theme.px(self.PAD_B),
                         fill=pal.ink_3, dash=(2, 2), tags="hover")
        text = tr("no answer") if value is None else f"{value:.0f} ms"
        anchor = "ne" if x > self.winfo_width() / 2 else "nw"
        self.create_text(x + (-6 if anchor == "ne" else 6), theme.px(self.PAD_T) + 2,
                         text=text, anchor=anchor, fill=pal.ink, font=theme.UI_FONT_BOLD,
                         tags="hover")


class MonitorTab(ttk.Frame):
    """Watch list, live statistics, a latency chart and an event log."""

    def __init__(self, master, icons: theme.Icons,
                 on_status: Callable[[str], None] | None = None,
                 devices: DeviceSource | None = None, state: dict | None = None,
                 on_alert: Callable[[str], None] | None = None):
        """``state`` comes from a previous tab's :meth:`handover`: same engine, same log."""
        super().__init__(master)
        self._icons = icons
        self._on_status = on_status or (lambda _text: None)
        self._devices = devices or (lambda: ())
        self._on_alert = on_alert or (lambda _message: None)
        if state:
            self._events, self.monitor = state["events"], state["monitor"]
            self._categories: dict[str, str] = state["categories"]
        else:
            self._events: queue.Queue = queue.Queue()
            self.monitor = Monitor(self._events)
            #: ip -> device category, so rows show the same icon as the scan.
            self._categories = {}
        self._build()
        if state:
            self._interval.set(state["interval"])
            (self._sound.select if state["sound"] else self._sound.deselect)()
            self._log.configure(state="normal")
            self._log.insert("end", state["log"])
            self._log.configure(state="disabled")
            if self.monitor.running:
                self._toggle_btn.configure(text=tr("Stop monitoring"), style="TButton")
            self._refresh_rows()
        self._job = self.after(REFRESH_MS, self._refresh)

    def handover(self) -> dict:
        """Live state for a replacement tab; the engine keeps running."""
        try:
            self.after_cancel(self._job)
        except (tk.TclError, ValueError):
            pass
        return {"monitor": self.monitor, "events": self._events,
                "categories": self._categories, "log": self._log.get("1.0", "end-1c"),
                "sound": self._sound.get(), "interval": self._interval.get()}

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=3)
        self.rowconfigure(5, weight=2)
        gap = theme.px(6)

        header = ttk.Frame(self)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text=tr("Monitor"), style="Title.TLabel").grid(row=0, column=0,
                                                                     sticky="w")
        self._summary = ttk.Label(header, text=summary([]), style="Secondary.TLabel")
        self._summary.grid(row=1, column=0, sticky="w", pady=(theme.px(2), 0))
        controls = ttk.Frame(header)
        controls.grid(row=0, column=1, rowspan=2, sticky="e")
        ttk.Button(controls, text=tr("Watch all scanned devices"),
                   command=self.add_scanned).pack(side="left", padx=(0, gap))
        self._toggle_btn = ttk.Button(controls, text=tr("Start monitoring"), style="Accent.TButton",
                                      command=self.toggle)
        self._toggle_btn.pack(side="left")

        form = ttk.Frame(self)
        form.grid(row=1, column=0, sticky="ew", pady=(theme.px(14), theme.px(10)))

        def caption(text: str, first: bool = False) -> None:
            ttk.Label(form, text=text, style="Secondary.TLabel").pack(
                side="left", padx=(0 if first else theme.px(12), gap))

        caption(tr("Host"), first=True)
        self._host = ttk.Entry(form, width=22)
        self._host.pack(side="left")
        self._host.bind("<Return>", lambda _e: self._add_from_form())
        caption(tr("Label"))
        self._label = ttk.Entry(form, width=18)
        self._label.pack(side="left")
        caption(tr("TCP port"))
        self._port = ttk.Entry(form, width=7)
        self._port.pack(side="left")
        caption(tr("Check every"))
        self._interval = ttk.Combobox(form, values=[f"{v} s" for v in INTERVALS], width=6,
                                      state="readonly")
        self._interval.set("5 s")
        self._interval.pack(side="left")
        ttk.Button(form, text=tr("Add host"), style="Small.TButton",
                   command=self._add_from_form).pack(side="left", padx=(theme.px(12), gap))
        ttk.Button(form, text=tr("Clear all"), style="Small.TButton",
                   command=self._clear).pack(side="right")
        ttk.Button(form, text=tr("Export CSV"), style="Small.TButton",
                   command=self._export_csv).pack(side="right", padx=(0, gap))
        ttk.Button(form, text=tr("Remove"), style="Small.TButton",
                   command=self._remove_selected).pack(side="right", padx=(0, gap))

        cols = [f"m{i}" for i in range(len(COLUMNS))]
        table, self._tree = scrolled(self, lambda parent: ttk.Treeview(
            parent, columns=cols, show="tree headings", style="Results.Treeview",
            selectmode="extended"))
        table.grid(row=3, column=0, sticky="nsew")
        self._tree.column("#0", width=theme.px(40), stretch=False)
        for i, (heading, width) in enumerate(COLUMNS):
            self._tree.heading(cols[i], text=tr(heading), anchor="w")
            self._tree.column(cols[i], width=theme.px(width), minwidth=theme.px(40), anchor="w")
        self._tree.bind("<Delete>", lambda _e: self._remove_selected())
        self._tree.bind("<<TreeviewSelect>>", lambda _e: self._refresh_chart())
        pal = theme.PALETTE
        self._tree.tag_configure(STATUS_DOWN, foreground=pal.danger)
        self._tree.tag_configure("unknown", foreground=pal.text_muted)

        self._empty = ttk.Label(self._tree, text=tr("No devices watched yet. Add a host above, press Watch all scanned devices, or right-click a device in Devices."),
                                style="PaperMuted.TLabel")
        self._empty.place(relx=0.5, rely=0.45, anchor="center")

        bottom = ttk.Frame(self)
        bottom.grid(row=4, column=0, rowspan=2, sticky="nsew", pady=(theme.px(14), 0))
        bottom.columnconfigure(0, weight=3, uniform="bottom")
        bottom.columnconfigure(1, weight=2, uniform="bottom")
        bottom.rowconfigure(1, weight=1)

        chart_header = ttk.Frame(bottom)
        chart_header.grid(row=0, column=0, sticky="ew", padx=(0, theme.px(12)),
                          pady=(0, theme.px(4)))
        self._chart_title = ttk.Label(chart_header, text=tr("Latency"), style="Subtitle.TLabel")
        self._chart_title.pack(side="left")
        self._chart_stats = ttk.Label(chart_header, text="", style="Secondary.TLabel")
        self._chart_stats.pack(side="right")
        self._chart = LatencyChart(bottom)
        self._chart.grid(row=1, column=0, sticky="nsew", padx=(0, theme.px(12)))

        log_header = ttk.Frame(bottom)
        log_header.grid(row=0, column=1, sticky="ew", pady=(0, theme.px(4)))
        ttk.Label(log_header, text=tr("Event log"), style="Subtitle.TLabel").pack(side="left")
        self._sound = CheckBox(log_header, text=tr("Beep when a host goes down"), value=True)
        self._sound.pack(side="right")
        log, self._log = scrolled(bottom, lambda parent: text_box(parent, height=7, wrap="word"))
        log.grid(row=1, column=1, sticky="nsew")
        self._log.configure(state="disabled")

    # -- actions ------------------------------------------------------------- #
    def add_host(self, ip: str, label: str = "", port: int = 0, start: bool = True,
                 category: str = "") -> None:
        """Pin a host; used by the form and by the scanner's context menu."""
        try:
            interval = float(self._interval.get().split()[0])
        except (ValueError, IndexError):
            interval = 5.0
        if category:
            self._categories[ip] = category
        host = self.monitor.add(ip, label=label, port=port, interval=interval)
        if host is None:
            return
        if start and not self.monitor.running:
            self.toggle()
        elif self.monitor.running:
            self._on_status(tr("Monitoring {0} hosts").format(len(self.monitor)))
        self._refresh_rows()

    def add_scanned(self) -> None:
        """Watch every device of the last scan in one go."""
        devices = list(self._devices())
        if not devices:
            messagebox.showinfo(tr("Monitor"), tr("Scan the network first, then every device it finds can be watched here."), parent=self)
            return
        for ip, label, category in devices:
            self.add_host(ip, label=label or ip, category=category, start=False)
        if not self.monitor.running:
            self.toggle()

    def _add_from_form(self) -> None:
        ip = self._host.get().strip()
        if not ip:
            messagebox.showwarning(tr("Monitor"), tr("Type a host name or IP address to watch."),
                                   parent=self)
            return
        port_text = self._port.get().strip()
        try:
            port = int(port_text) if port_text else 0
            if not 0 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror(tr("Monitor"), tr("'{0}' is not a valid TCP port.").format(port_text),
                                 parent=self)
            return
        self.add_host(ip, self._label.get().strip(), port, start=False)
        self._host.delete(0, tk.END)
        self._label.delete(0, tk.END)

    def toggle(self) -> None:
        if self.monitor.running:
            self.monitor.stop()
            self._toggle_btn.configure(text=tr("Start monitoring"), style="Accent.TButton")
            self._log_line(tr("Monitoring stopped"))
            self._on_status(tr("Monitoring stopped"))
        else:
            if not len(self.monitor):
                messagebox.showinfo(tr("Monitor"), tr("Add at least one host first."), parent=self)
                return
            self.monitor.start()
            self._toggle_btn.configure(text=tr("Stop monitoring"), style="TButton")
            self._log_line(tr("Monitoring started"))
            self._on_status(tr("Monitoring {0} hosts").format(len(self.monitor)))

    def _export_csv(self) -> None:
        rows = self.monitor.snapshot()
        if not rows:
            messagebox.showinfo(tr("Monitor"), tr("Add at least one host first."), parent=self)
            return
        target = filedialog.asksaveasfilename(
            parent=self, title=tr("Export CSV"), defaultextension=".csv",
            initialfile=f"weftscan_monitor_{datetime.now():%Y%m%d_%H%M}",
            filetypes=[("CSV", "*.csv")])
        if not target:
            return
        try:
            written = export_csv(rows, target)
        except OSError as exc:
            messagebox.showerror(tr("Monitor"), tr("Could not save: {0}").format(exc), parent=self)
            return
        self._on_status(tr("Saved to {0}").format(written))

    def _remove_selected(self) -> None:
        for iid in self._tree.selection():
            self.monitor.remove(iid)
        self._refresh_rows()

    def _clear(self) -> None:
        if self.monitor.running:
            self.toggle()
        self.monitor.clear()
        self._refresh_rows()

    # -- refresh ------------------------------------------------------------- #
    def _refresh(self) -> None:
        down = False
        try:
            while True:
                event = self._events.get_nowait()
                self._log_line(event.message, event.timestamp)
                if event.kind == "down":
                    down = True
                    self._on_alert(event.message)
        except queue.Empty:
            pass
        if down and self._sound.get():
            self.bell()
        self._refresh_rows()
        try:
            self._job = self.after(REFRESH_MS, self._refresh)
        except tk.TclError:
            pass

    def _refresh_rows(self) -> None:
        snapshot = self.monitor.snapshot()
        rows = {row["ip"]: row for row in snapshot}
        for iid in self._tree.get_children():
            if iid not in rows:
                self._tree.delete(iid)
        badges = {STATUS_UP: "online", STATUS_DOWN: "danger"}
        if rows:
            self._empty.place_forget()
        else:
            self._empty.place(relx=0.5, rely=0.45, anchor="center")
        for index, ip in enumerate(sorted(rows, key=ip_key)):
            row = rows[ip]
            category = self._categories.get(ip, "")
            name = row["label"] if row["label"] and row["label"] != ip else (
                tr(category_name(category or "network")))
            values = (
                name, ip,
                tr(STATUS_TEXT.get(row["status"],
                                   "Checking…" if row["checks"] < 3 else "Unstable")),
                f"{row['latency']:.0f} ms" if row["latency"] is not None else "",
                f"{row['avg']:.0f} ms" if row["avg"] is not None else "",
                f"{row['p95']:.0f} ms" if row["p95"] is not None else "",
                f"{row['jitter']:.0f} ms" if row["jitter"] is not None else "",
                f"{row['uptime']:.1f}%", row["checks"], row["losses"],
                row["last_change"] or "",
            )
            image = self._icons.device(category or "network", badges.get(row["status"], ""))
            if self._tree.exists(ip):
                self._tree.item(ip, values=values, image=image, tags=(row["status"],))
            else:
                self._tree.insert("", index, iid=ip, values=values, image=image,
                                  tags=(row["status"],))
        self._summary.configure(text=summary(snapshot))
        self._refresh_chart(rows)

    def _refresh_chart(self, rows: dict | None = None) -> None:
        rows = rows if rows is not None else {r["ip"]: r for r in self.monitor.snapshot()}
        selected = [iid for iid in self._tree.selection() if iid in rows]
        # With nothing selected, chart the first host that answers: a dead line says little.
        ordered = sorted(rows, key=lambda key: (rows[key]["latency"] is None, ip_key(key)))
        ip = selected[0] if selected else next(iter(ordered), "")
        row = rows.get(ip)
        if row is None:
            self._chart_title.configure(text=tr("Latency"))
            self._chart_stats.configure(text="")
            self._chart.show([])
            return
        self._chart_title.configure(text=tr("Latency of {0}").format(row['label'] or ip))
        stats = [tr("{0} checks").format(row["checks"]), tr("{0} lost").format(row["losses"])]
        if row["min"] is not None:
            stats[:0] = [tr("min {0:.0f}").format(row["min"]),
                         tr("avg {0:.0f}").format(row["avg"] or 0),
                         tr("max {0:.0f} ms").format(row["max"])]
        self._chart_stats.configure(text="  ·  ".join(stats))
        self._chart.show(row["history"])

    def _log_line(self, message: str, stamp: str = "") -> None:
        stamp = stamp or datetime.now().strftime("%H:%M:%S")
        self._log.configure(state="normal")
        self._log.insert("end", f"{stamp}  {message}\n")
        self._log.see("end")
        self._log.configure(state="disabled")

    def shutdown(self) -> None:
        self.monitor.stop()
        try:
            self.after_cancel(self._job)
        except (tk.TclError, ValueError):
            pass
