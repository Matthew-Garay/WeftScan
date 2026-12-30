"""
Main window of WeftScan, built on native Windows controls (ttk).

Layout
------
* Menu bar:   File · Edit · View · Actions · Tools · Settings · Help
* Toolbar:    Scan / Stop, address range (with history), adapter, profile,
              Options, Search
* Options:    collapsible strip (F8): ports, timeout, threads, name
              resolution, model identification, auto-rescan, open-ports filter
* Tabs:       Results (grid + property panel) · Favorites · Tools · Monitor
* Status bar: message · summary · progress · privilege mode

Threading model
---------------
Every long operation runs on a worker thread that pushes results onto a
``queue.Queue``. The main thread drains it with ``after()`` — the only safe
way to update tkinter from another thread. The scan worker always finishes
by posting :data:`WORKER_DONE`, even when the engine raises, so the buttons
can never stay stuck in the "scanning" state. Other workers (shared-folder
lookups) hand callables to :meth:`ScannerApp._call_soon`.

Event contract
--------------
The phase names below are the ones :class:`NetworkScanner` emits;
``tests/test_ui.py`` pins this contract.
"""

from __future__ import annotations

import ctypes
import dataclasses
import logging
import queue
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable

from ..i18n import tr
from .. import i18n
from ..actions.history import (
    compare_scans,
    device_identity,
    inventory,
    load_history,
    save_scan,
    scans,
)
from ..actions import trust
from ..analysis.checks import run_checks
from ..analysis.exposure import exposure_findings, exposure_score
from ..core.models import APP_NAME, Device, ScannerEvent
from ..core.network import NetworkScanner
from ..core.utils import (
    default_gateway,
    is_elevated,
    list_adapters,
    local_network_hint,
    plan_targets,
)
from ..nettools.profiles import CUSTOM, PROFILES, get_profile, parse_ports
from . import theme
from .constants import (
    APP_AUTHOR,
    TAB_FAVORITES,
    TAB_MAP,
    TAB_MONITOR,
    TAB_OVERVIEW,
    TAB_SCANNER,
    TAB_TOOLS,
    TAB_WIFI,
)
from .device_actions import DeviceActionsMixin
from .menus import MenusMixin
from .reports import ReportsMixin
from .theme import flash_taskbar
from .monitor_tab import MonitorTab
from .network_map import NetworkMap
from .overview_tab import OverviewTab
from .wifi_tab import WifiTab
from . import settings as settings_module
from .settings import Settings
from .tools_tab import ToolsTab
from .widgets import (
    COL_TYPE,
    TREE_COLUMNS,
    AddressMap,
    CheckBox,
    DetailsPanel,
    DeviceTree,
    ViewStack,
    device_key,
    device_row,
    display_name,
    ip_key,
    matches_filter,
    open_ports,
    range_addresses,
    scrolled,
    watched_mac,
)

logger = logging.getLogger(__name__)

__all__ = [
    "APP_NAME", "APP_AUTHOR", "ScannerApp", "launch",
    "TREE_COLUMNS", "device_row", "matches_filter",
]

WINDOW_SIZE = (1280, 760)
WINDOW_MINIMUM = (900, 520)
POLL_INTERVAL_MS = 100
#: How often the window checks whether the computer moved to another network.
NETWORK_CHECK_MS = 15000

#: Events processed per poll, so a burst never freezes the window.
MAX_EVENTS_PER_POLL = 400

#: Phases emitted by :class:`NetworkScanner` (see ``core/network.py``).
PHASE_DEVICE = "Device"
PHASE_FINISHED = "Finished"
PHASE_CANCELLED = "Cancelled"
PHASE_ERROR = "Error"
#: Emitted by the window's own scan worker after the engine, not by core/network.py.
PHASE_CHECKS = "Checks"
PROGRESS_PHASES = ("Discovery", "Ports", "Models", "Fingerprint", PHASE_CHECKS)

#: Posted by the UI's own worker wrapper once the scan thread has exited.
WORKER_DONE = "_worker_done"

PHASE_TEXT = {
    "Discovery": "Discovering hosts",
    "Ports": "Scanning ports",
    "Models": "Identifying devices",
    "Fingerprint": "Fingerprinting operating systems",
    "Checks": "Running security checks",
}

TIMEOUTS = ("0.2", "0.3", "0.5", "1.0", "2.0")
THREADS = ("100", "250", "500", "1000", "1500", "2000")
AUTO_ADAPTER = "Automatic"
#: Watch-mode intervals shown in the options strip -> minutes.
WATCH_MINUTES = {"5 min": 5, "15 min": 15, "30 min": 30, "60 min": 60}



class ScannerApp(MenusMixin, DeviceActionsMixin, ReportsMixin, tk.Tk):
    """Main window."""

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__()
        self.withdraw()
        self.title(APP_NAME)
        self.settings = settings if settings is not None else Settings.load()
        self.settings.language = i18n.set_language(self.settings.language)
        theme.use(self.settings.appearance)
        theme.setup_style(self)
        self.icons = theme.Icons()
        self._set_window_icon()
        self._restore_geometry()
        self.minsize(*WINDOW_MINIMUM)

        self._events: queue.Queue[ScannerEvent] = queue.Queue()
        self._calls: queue.Queue[Callable[[], None]] = queue.Queue()
        self._scanner = NetworkScanner(event_queue=self._events)
        self._devices: dict[str, Device] = {}
        self._new_devices: set[str] = set()
        self._elevated = is_elevated()
        self._adapters = [a for a in self._safe_adapters() if a.is_scannable]

        self._scanning = False
        self._scan_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._scan_started = 0.0
        self._last_range = ""
        self._last_profile = ""
        self._partial = False
        self._outcome = ""
        self._after_jobs: list[str] = []
        self._options_visible = False
        #: A language chosen during a scan, applied when the scan ends.
        self._language_pending = False
        #: Live state the Tools and Monitor pages hand to their rebuilt selves.
        self._tools_state: dict | None = None
        self._monitor_state: dict | None = None
        #: Devices of the previous scan of this range that did not answer now.
        self._gone: list[dict] = []
        self._auto_job: str | None = None
        self._auto_due = 0.0
        self._auto_run = False
        #: Trusted devices (MAC -> name) and the unknown MACs already announced
        #: this session, so watch mode warns about each one once.
        self._trusted: dict[str, str] = trust.load(self._trust_path())
        self._announced: set[str] = set()
        #: Shared-folder lookups already done (or running) per IP.
        self._shares_requested: set[str] = set()
        #: IPs with a shut down / restart / cancel still waiting for shutdown.exe.
        self._power_busy: set[str] = set()
        #: Devices from the history that did not answer this scan, shown on demand.
        self._ghosts: dict[str, Device] = {}
        self._inventory: dict = {}
        #: Range detected from this computer's own network, and whether the
        #: range box still shows it (typing a range turns auto mode off).
        self._detected_range = ""
        self._range_is_auto = True
        self._detecting = False

        self._build_menu_bar()
        self._build_layout()
        self._load_options()
        self._refresh_favorites()
        self._load_history_in_background()
        self._update_summary()
        self._tree.set_empty_message(tr(
            "No results yet.\nPress Scan (F5) to look for devices on your network."))
        self._set_status(tr("Ready"))
        self._schedule(POLL_INTERVAL_MS, self._poll_queue)
        self._detect_network()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<FocusIn>", lambda _e: self._clear_alert(), add="+")
        self.deiconify()
        theme.apply_title_bar(self)
        if self.settings.window_zoomed:
            try:
                self.state("zoomed")
            except tk.TclError:
                pass

    def report_callback_exception(self, exc, value, tb) -> None:
        """A bug in a button or timer: log it (the exe has no console) and keep running."""
        logger.error("Error in the window", exc_info=(exc, value, tb))
        self._set_status(tr("Something went wrong. Help › Report a bug… copies the details."))

    # ------------------------------------------------------------------ #
    # Window helpers
    # ------------------------------------------------------------------ #
    def _restore_geometry(self) -> None:
        geometry = self.settings.window_geometry
        if geometry:
            try:
                size, _, position = geometry.partition("+")
                width, height = (int(v) for v in size.split("x"))
                x, y = (int(v) for v in position.split("+"))
                sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
                if 0 <= x < sw - 100 and 0 <= y < sh - 100 and width >= WINDOW_MINIMUM[0]:
                    self.geometry(geometry)
                    return
            except ValueError:
                pass
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = max(min(theme.px(WINDOW_SIZE[0]), sw - 40), WINDOW_MINIMUM[0])
        h = max(min(theme.px(WINDOW_SIZE[1]), sh - 80), WINDOW_MINIMUM[1])
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")

    def _set_window_icon(self) -> None:
        here = Path(__file__).resolve().parents[1]
        for folder in (here / "assets", Path(getattr(sys, "_MEIPASS", here)) / "assets"):
            icon = folder / "icon.png"
            if icon.is_file():
                try:
                    self._icon_image = tk.PhotoImage(file=str(icon))
                    self.iconphoto(True, self._icon_image)
                except tk.TclError:
                    pass
                return

    def _schedule(self, ms: int, callback) -> None:
        self._after_jobs.append(self.after(ms, callback))
        if len(self._after_jobs) > 32:
            self._after_jobs = self._after_jobs[-8:]

    def _call_soon(self, callback: Callable[[], None]) -> None:
        """Run ``callback`` on the UI thread (safe to call from any thread)."""
        self._calls.put(callback)

    @staticmethod
    def _safe_adapters():
        try:
            return list_adapters()
        except Exception:  # noqa: BLE001 - adapters are a convenience
            logger.warning("Could not list adapters", exc_info=True)
            return []

    def _set_status(self, text: str) -> None:
        self._status_label.configure(text=text)

    # ------------------------------------------------------------------ #
    # Layout
    # ------------------------------------------------------------------ #
    def _build_layout(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        self._build_toolbar()
        ttk.Frame(self, style="Rule.TFrame", height=1).grid(row=1, column=0, sticky="ew")
        self._build_options()

        body = ttk.Frame(self)
        body.grid(row=3, column=0, sticky="nsew")
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)
        views = ttk.Frame(body, style="Paper.TFrame")
        views.grid(row=0, column=2, sticky="nsew")
        views.columnconfigure(0, weight=1)
        views.rowconfigure(0, weight=1)
        self._tabview = ViewStack(body, views, self.icons)
        self._tabview.rail.grid(row=0, column=0, sticky="ns")
        ttk.Frame(body, style="Rule.TFrame", width=1).grid(row=0, column=1, sticky="ns")

        devices_view = self._tabview.add_tab(TAB_SCANNER, "nav_devices")
        overview_view = self._tabview.add_tab(TAB_OVERVIEW, "nav_overview")
        map_view = self._tabview.add_tab(TAB_MAP, "nav_map")
        favs_view = self._tabview.add_tab(TAB_FAVORITES, "nav_favorites")
        tools_view = self._tabview.add_tab(TAB_TOOLS, "nav_tools")
        monitor_view = self._tabview.add_tab(TAB_MONITOR, "nav_monitor")
        wifi_view = self._tabview.add_tab(TAB_WIFI, "nav_wifi")
        self._tabview.set(TAB_SCANNER)

        self._build_devices_view(devices_view)
        self._build_favorites_tab(favs_view)

        pad = theme.px(16)
        self._overview = OverviewTab(overview_view, self.icons)
        self._overview.pack(fill="both", expand=True, padx=pad, pady=(pad, theme.px(10)))
        ttk.Label(map_view, text=tr("Network map"), style="Title.TLabel").pack(
            anchor="w", padx=pad, pady=(pad, 0))
        ttk.Label(map_view, style="Secondary.TLabel", text=tr(
            "The router in the middle, devices grouped by type. Click one to open it.")).pack(
            anchor="w", padx=pad, pady=(theme.px(2), 0))
        self._network_map = NetworkMap(map_view, self.icons, on_select=self._open_from_map)
        self._network_map.pack(fill="both", expand=True, padx=pad, pady=(theme.px(6), theme.px(10)))
        self._wifi = WifiTab(wifi_view, self.icons)
        self._wifi.pack(fill="both", expand=True, padx=pad, pady=(pad, theme.px(10)))
        self._tools = ToolsTab(tools_view, on_status=self._set_status, state=self._tools_state)
        self._tools.pack(fill="both", expand=True, padx=pad, pady=(pad, theme.px(10)))
        self._monitor = MonitorTab(
            monitor_view, self.icons, on_status=self._set_status,
            devices=lambda: [(ip, self._label_for(d).get("name") or d.hostname, d.category)
                             for ip, d in sorted(self._devices.items(),
                                                 key=lambda item: ip_key(item[0]))],
            state=self._monitor_state, on_alert=self._alert)
        self._monitor.pack(fill="both", expand=True, padx=pad, pady=(pad, theme.px(10)))

        ttk.Frame(self, style="Rule.TFrame", height=1).grid(row=4, column=0, sticky="ew")
        self._build_status_bar()

    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self, style="Paper.TFrame", padding=(theme.px(12), theme.px(8)))
        bar.grid(row=0, column=0, sticky="ew")

        ttk.Label(bar, image=self.icons.ui("app", self.icons.row_size), style="Paper.TLabel"
                  ).pack(side="left")
        ttk.Label(bar, text=APP_NAME, style="Brand.TLabel").pack(side="left",
                                                                 padx=(theme.px(8), 0))
        ttk.Frame(bar, style="Rule.TFrame", width=1).pack(side="left", fill="y",
                                                          padx=theme.px(14))

        # Packed before the left-hand controls so it keeps its room when the
        # window is narrow; the combo boxes shrink instead.
        self._filter_entry = ttk.Entry(bar, width=16)
        self._filter_entry.pack(side="right")
        self._filter_entry.bind("<KeyRelease>", lambda _e: self._apply_filter())
        self._filter_entry.bind("<Escape>", lambda _e: self._clear_filter())
        ttk.Label(bar, text=tr("Search"), style="Secondary.TLabel").pack(
            side="right", padx=(theme.px(12), theme.px(6)))

        self._scan_btn = ttk.Button(bar, text=tr("Scan"), style="Accent.TButton",
                                    command=self._on_scan_click, width=9)
        self._scan_btn.pack(side="left")
        self._stop_btn = ttk.Button(bar, text=tr("Stop"), command=self._on_stop_click,
                                    state="disabled", width=7)
        self._stop_btn.pack(side="left", padx=(theme.px(6), theme.px(14)))

        ttk.Label(bar, text=tr("Range"), style="Secondary.TLabel").pack(side="left")
        self._range_entry = ttk.Combobox(bar, width=19, values=self.settings.range_history)
        self._range_entry.pack(side="left", padx=(theme.px(6), theme.px(6)))
        self._range_entry.bind("<Return>", lambda _e: self._on_scan_click())
        self._range_entry.bind("<KeyRelease>", self._on_range_typed)
        self._range_entry.bind("<<ComboboxSelected>>", lambda _e: self._on_range_typed())
        self._range_info = ttk.Label(bar, text="", width=21, style="PaperMuted.TLabel")
        self._range_info.pack(side="left")

        ttk.Label(bar, text=tr("Profile"), style="Secondary.TLabel").pack(side="left",
                                                                      padx=(theme.px(6), 0))
        self._profile_menu = ttk.Combobox(bar, values=[p.name for p in PROFILES], width=15,
                                          state="readonly")
        self._profile_menu.pack(side="left", padx=(theme.px(6), theme.px(6)))
        self._profile_menu.bind("<<ComboboxSelected>>", lambda _e: self._on_profile_change())
        self._options_btn = ttk.Button(bar, text=tr("Options"), image=self.icons.options,
                                       compound="left",
                                       command=lambda: self._toggle_options(
                                           not self._options_visible))
        self._options_btn.pack(side="left")

    def _build_options(self) -> None:
        pad = theme.px(12)
        self._options_frame = ttk.Frame(self, style="Paper.TFrame",
                                        padding=(pad, theme.px(4), pad, theme.px(10)))
        self._options_frame.grid(row=2, column=0, sticky="ew")
        row = ttk.Frame(self._options_frame, style="Paper.TFrame")
        row.pack(fill="x")

        def caption(text: str, first: bool = False) -> None:
            ttk.Label(row, text=text, style="Secondary.TLabel").pack(
                side="left", padx=(0 if first else theme.px(14), theme.px(6)))

        caption(tr("Adapter"), first=True)
        adapter_names = [AUTO_ADAPTER] + [f"{a.name} ({a.sweep_range})" for a in self._adapters]
        self._adapter_menu = ttk.Combobox(row, values=adapter_names, width=26, state="readonly")
        self._adapter_menu.set(AUTO_ADAPTER)
        self._adapter_menu.pack(side="left")
        self._adapter_menu.bind("<<ComboboxSelected>>",
                                lambda _e: self._on_adapter_change(self._adapter_menu.get()))
        caption(tr("Ports"))
        self._ports_entry = ttk.Entry(row, width=30)
        self._ports_entry.pack(side="left")
        self._ports_entry.bind("<KeyRelease>", lambda _e: self._preview_range())
        caption(tr("Timeout (s)"))
        self._timeout_menu = ttk.Combobox(row, values=list(TIMEOUTS), width=5, state="readonly")
        self._timeout_menu.pack(side="left")
        caption(tr("Threads"))
        self._threads_menu = ttk.Combobox(row, values=list(THREADS), width=6, state="readonly")
        self._threads_menu.pack(side="left")
        caption(tr("Rescan every"))
        self._auto_menu = ttk.Combobox(row, values=list(WATCH_MINUTES), width=7, state="readonly")
        self._auto_menu.pack(side="left")
        self._auto_menu.bind("<<ComboboxSelected>>", lambda _e: self._on_auto_change())

        row2 = ttk.Frame(self._options_frame, style="Paper.TFrame")
        row2.pack(fill="x", pady=(theme.px(8), 0))
        self._resolve_chk = CheckBox(row2, text=tr("Resolve host names"))
        self._resolve_chk.pack(side="left")
        self._identify_chk = CheckBox(row2, text=tr("Identify device models"))
        self._identify_chk.pack(side="left", padx=(theme.px(18), 0))
        self._profile_info = ttk.Label(row2, text="", style="PaperMuted.TLabel")
        self._profile_info.pack(side="left", padx=(theme.px(18), 0))
        self._options_frame.grid_remove()

    def _build_devices_view(self, view) -> None:
        pad = theme.px(16)
        view.columnconfigure(0, weight=1)
        view.rowconfigure(3, weight=1)

        header = ttk.Frame(view, style="Paper.TFrame", padding=(pad, pad, pad, 0))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text=tr("Devices"), style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self._summary_label = ttk.Label(header, text="", style="Secondary.TLabel")
        self._summary_label.grid(row=1, column=0, sticky="w", pady=(theme.px(2), 0))
        actions = ttk.Frame(header, style="Paper.TFrame")
        actions.grid(row=0, column=1, rowspan=2, sticky="e")
        self._watch_chk = CheckBox(actions, text=tr("Watch"), command=self._on_auto_change)
        self._watch_chk.pack(side="left", padx=(0, theme.px(14)))
        self._only_open_chk = CheckBox(actions, text=tr("Only hosts with open ports"),
                                       command=self._apply_filter)
        self._only_open_chk.pack(side="left", padx=(0, theme.px(14)))
        ttk.Button(actions, text=tr("Router page"), command=self._open_router_page
                   ).pack(side="left", padx=(0, theme.px(6)))
        self._export_btn = ttk.Button(actions, text=tr("Export"), image=self.icons.export,
                                      compound="left", command=self._export)
        self._export_btn.pack(side="left")
        self._report_btn = ttk.Button(actions, text=tr("Report"), image=self.icons.report,
                                      compound="left", command=self._report)
        self._report_btn.pack(side="left", padx=(theme.px(6), 0))

        mapping = ttk.Frame(view, style="Paper.TFrame", padding=(pad, theme.px(14), pad, 0))
        mapping.grid(row=1, column=0, sticky="ew")
        mapping.columnconfigure(0, weight=1)
        self._map = AddressMap(mapping, on_select=self._select_from_map,
                               on_hover=self._map_hover)
        self._map.grid(row=0, column=0, sticky="ew")
        self._map_caption = ttk.Label(mapping, text="", style="PaperMuted.TLabel")
        self._map_caption.grid(row=1, column=0, sticky="w", pady=(theme.px(4), 0))

        ttk.Frame(view, style="Paper.TFrame", height=theme.px(10)).grid(row=2, column=0)
        self._paned = ttk.Panedwindow(view, orient="horizontal")
        self._paned.grid(row=3, column=0, sticky="nsew", padx=(pad, 0))
        self._tree = DeviceTree(self._paned, self.icons,
                                on_select=self._on_device_selected,
                                on_open_device=self._open_device_web,
                                on_context=self._show_context,
                                on_expand=self._on_device_expand,
                                on_open_share=self._open_share)
        self._paned.add(self._tree, weight=3)
        self._detail = DetailsPanel(self._paned, self.icons, actions={
            "open": lambda: self._detail.device and self._open_device_web(
                self._detail.device.ip_address),
            "rename": lambda: self._detail.device and self._edit_label(
                self._detail.device.ip_address),
            "rescan": lambda: self._detail.device and self._rescan_host(
                self._detail.device.ip_address),
        })
        if self.settings.show_properties:
            self._paned.add(self._detail, weight=1)
            self.after(250, self._place_sash)
        self._tree.bind_all("<Control-c>", self._on_ctrl_c, add="+")

    def _build_favorites_tab(self, view) -> None:
        pad = theme.px(16)
        view.columnconfigure(0, weight=1)
        view.rowconfigure(2, weight=1)
        ttk.Label(view, text=tr("Favorites"), style="Title.TLabel").grid(
            row=0, column=0, sticky="w", padx=pad, pady=(pad, 0))
        ttk.Label(view, text=tr("Pin devices you check often. Right-click a device and choose Add to favorites; double-click a favorite to find it."),
                  style="Secondary.TLabel").grid(row=1, column=0, sticky="w", padx=pad,
                                                 pady=(theme.px(2), theme.px(12)))
        frame, self._favs_list = scrolled(view, lambda parent: ttk.Treeview(
            parent, columns=("name", "ip", "type", "state"), show="tree headings",
            style="Results.Treeview", selectmode="browse"))
        frame.grid(row=2, column=0, sticky="nsew", padx=pad, pady=(0, pad))
        self._favs_list.column("#0", width=theme.px(44), stretch=False)
        for column, heading, width in (("name", "Name", 220), ("ip", "IP address", 120),
                                       ("type", "Type", 130), ("state", "Status", 220)):
            self._favs_list.heading(column, text=tr(heading), anchor="w")
            self._favs_list.column(column, width=theme.px(width), anchor="w")
        self._favs_list.tag_configure("away", foreground=theme.PALETTE.ink_3)
        self._favs_list.bind("<Double-1>", self._on_fav_double_click)
        self._favs_list.bind("<Return>", self._on_fav_double_click)
        self._favs_list.bind("<Delete>", self._on_fav_delete)

    def _build_status_bar(self) -> None:
        status = ttk.Frame(self, style="Chrome.TFrame", padding=(theme.px(4), 0))
        status.grid(row=5, column=0, sticky="ew")
        status.columnconfigure(0, weight=1)
        self._status_label = ttk.Label(status, text="", style="Status.TLabel")
        self._status_label.grid(row=0, column=0, sticky="ew")
        self._progress = ttk.Progressbar(status, length=theme.px(180), mode="determinate",
                                         style="Accent.Horizontal.TProgressbar")
        self._progress.grid(row=0, column=1, padx=(theme.px(8), theme.px(8)))
        self._progress.grid_remove()
        self._priv_label = ttk.Label(
            status, style="Status.TLabel",
            text=tr("Administrator") if self._elevated
            else tr("Limited mode: run as administrator for complete results"))
        self._priv_label.grid(row=0, column=2, sticky="e")

    def _place_sash(self) -> None:
        """Start the details panel at a readable width."""
        try:
            self.update_idletasks()
            width = self._paned.winfo_width()
            if width > theme.px(700) and len(self._paned.panes()) > 1:
                self._paned.sashpos(0, width - theme.px(380))
        except tk.TclError:
            pass

    def _apply_props_visibility(self) -> None:
        show = self._props_var.get()
        panes = self._paned.panes()
        if show and str(self._detail) not in panes:
            self._paned.add(self._detail, weight=1)
            self.after(250, self._place_sash)
        elif not show and str(self._detail) in panes:
            self._paned.forget(self._detail)
        self.settings.show_properties = show

    # -- address map ------------------------------------------------------- #
    def _reset_map(self, target: str) -> None:
        addresses = range_addresses(target) if target else []
        self._map.set_range(addresses)
        if self._map.visible:
            self._map.grid()
            self._map_caption.grid()
            self._map_caption.configure(text=AddressMap.caption(target))
        else:
            self._map.grid_remove()
            self._map_caption.grid_remove()

    def _map_device(self, device: Device) -> None:
        name = self._label_for(device).get("name") or device.hostname or ""
        self._map.set_device(device.ip_address, self._tree.badge_of(device.ip_address)
                             or "online", name)

    def _refresh_map_states(self) -> None:
        for device in self._devices.values():
            self._map_device(device)

    def _map_hover(self, text: str) -> None:
        if text:
            self._map_caption.configure(text=text)
        elif self._map.visible:
            self._map_caption.configure(text=AddressMap.caption())

    def _select_from_map(self, ip: str) -> None:
        if self._tree.row_count() and ip not in self._tree.visible_ips():
            self._clear_filter()
        self._tree.select(ip)
        self._on_device_selected(ip)

    # ------------------------------------------------------------------ #
    # Options
    # ------------------------------------------------------------------ #
    def _load_options(self) -> None:
        s = self.settings
        self._profile_menu.set(get_profile(s.profile).name)
        self._timeout_menu.set(f"{s.timeout:.1f}" if f"{s.timeout:.1f}" in TIMEOUTS else "0.5")
        self._threads_menu.set(str(s.threads) if str(s.threads) in THREADS else "1000")
        (self._resolve_chk.select if s.resolve_hostnames else self._resolve_chk.deselect)()
        (self._identify_chk.select if s.identify_models else self._identify_chk.deselect)()
        (self._only_open_chk.select if s.only_open else self._only_open_chk.deselect)()
        self._auto_menu.set(next((k for k, v in WATCH_MINUTES.items() if v == s.watch_minutes),
                                 "5 min"))
        (self._watch_chk.select if s.watch else self._watch_chk.deselect)()
        self._tree.set_marks(self._favorites, trusted=self._trust_marks())
        self._tree.set_filter("", only_open=s.only_open)
        # The real range arrives from _detect_network a moment later; until
        # then show the last one used so the box is never empty.
        if s.last_range:
            self._range_entry.set(s.last_range)
        self._on_profile_change(initial=True)

    def _save_options(self) -> None:
        s = self.settings
        s.profile = get_profile(self._profile_menu.get()).key
        if s.profile == CUSTOM.key:
            s.custom_ports = self._ports_entry.get().strip() or s.custom_ports
        s.timeout = float(self._timeout_menu.get())
        s.threads = int(self._threads_menu.get())
        s.resolve_hostnames = bool(self._resolve_chk.get())
        s.identify_models = bool(self._identify_chk.get())
        s.only_open = bool(self._only_open_chk.get())
        s.watch, s.watch_minutes = self._watch_chk.get(), WATCH_MINUTES[self._auto_menu.get()]
        s.last_range = self._range_entry.get().strip()
        s.remember_range(s.last_range)
        self._range_entry.configure(values=s.range_history)
        s.save()

    def _on_profile_change(self, initial: bool = False) -> None:
        profile = get_profile(self._profile_menu.get())
        self._ports_entry.configure(state="normal")
        self._ports_entry.delete(0, tk.END)
        if profile is CUSTOM:
            self._ports_entry.insert(0, self.settings.custom_ports)
        else:
            self._ports_entry.insert(0, profile.ports_label())
            self._ports_entry.configure(state="disabled")
            if not initial:
                self._timeout_menu.set(f"{profile.port_timeout:.1f}"
                                       if f"{profile.port_timeout:.1f}" in TIMEOUTS else "0.5")
        if profile is CUSTOM and not self._options_visible:
            self._toggle_options(True)
        self._preview_range()

    def _toggle_options(self, show: bool) -> None:
        self._options_visible = show
        self._options_var.set(show)
        if show:
            self._options_frame.grid()
        else:
            self._options_frame.grid_remove()

    def _on_adapter_change(self, choice: str) -> None:
        for adapter in self._adapters:
            if choice.startswith(adapter.name + " ("):
                self._range_entry.set(adapter.sweep_range)
                break
        self._on_range_typed()

    def _selected_interface(self) -> str:
        choice = self._adapter_menu.get()
        for adapter in self._adapters:
            if choice.startswith(adapter.name + " ("):
                return adapter.name
        return ""

    def _current_ports(self) -> tuple[int, ...]:
        profile = get_profile(self._profile_menu.get())
        if profile is CUSTOM:
            return parse_ports(self._ports_entry.get())
        return profile.ports

    def _preview_range(self) -> None:
        text = self._range_entry.get().strip()
        profile = get_profile(self._profile_menu.get())
        if profile is CUSTOM:
            try:
                info = tr("{0} ports").format(len(self._current_ports()))
            except ValueError:
                info = tr("Invalid port list")
        else:
            info = tr(profile.description)
        self._profile_info.configure(text=info)
        if not text:
            self._range_info.configure(text="")
            return
        plan = plan_targets(text)
        if plan.is_empty:
            self._range_info.configure(text=tr("Invalid range"), style="Warn.TLabel")
        else:
            note = tr(" (capped)") if plan.truncated else (
                tr(" (detected)") if self._range_is_auto and text == self._detected_range else "")
            self._range_info.configure(text=tr("{0} addresses{1}").format(plan.total, note),
                                       style="PaperMuted.TLabel")

    # -- automatic network range ------------------------------------------ #
    def _detect_network(self) -> None:
        """Work out this computer's network in the background, then repeat."""
        if not self._detecting:
            self._detecting = True

            def work() -> None:
                try:
                    detected = local_network_hint()
                except Exception:  # noqa: BLE001 - detection is a convenience
                    detected = ""
                self._call_soon(lambda: self._on_network_detected(detected))

            threading.Thread(target=work, name="detect-network", daemon=True).start()
        self._schedule(NETWORK_CHECK_MS, self._detect_network)

    def _on_network_detected(self, detected: str) -> None:
        self._detecting = False
        if not detected:
            return
        changed = bool(self._detected_range) and detected != self._detected_range
        self._detected_range = detected
        if not self._range_is_auto or self._scanning:
            return
        if self._range_entry.get().strip() != detected:
            self._range_entry.set(detected)
            if changed:
                self._set_status(tr("Network changed. The range is now {0}.").format(detected))
        self._preview_range()

    def _on_range_typed(self, _event=None) -> None:
        """Typing or picking a range takes over from automatic detection."""
        text = self._range_entry.get().strip()
        self._range_is_auto = not text or text == self._detected_range
        self._preview_range()

    def _use_local_network(self) -> None:
        hint = local_network_hint()
        if not hint:
            messagebox.showwarning(APP_NAME, tr("No active local network was found."), parent=self)
            return
        self._range_entry.set(hint)
        self._detected_range = hint
        self._range_is_auto = True
        self._adapter_menu.set(AUTO_ADAPTER)
        self._preview_range()

    def _clear_history(self) -> None:
        self.settings.range_history = []
        self.settings.save()
        self._range_entry.configure(values=[])
        self._set_status(tr("Address history cleared"))

    # ------------------------------------------------------------------ #
    # Scanning
    # ------------------------------------------------------------------ #
    def _build_request(self, target: str):
        profile = get_profile(self._profile_menu.get())
        ports = self._current_ports()
        return profile.to_request(
            target,
            ports=ports,
            port_timeout=float(self._timeout_menu.get()),
            concurrency=int(self._threads_menu.get()),
            resolve_hostnames=bool(self._resolve_chk.get()),
            identify_models=bool(self._identify_chk.get()) and profile.identify_models,
            interface=self._selected_interface(),
        )

    def _on_scan_click(self) -> None:
        if self._scanning:
            return
        target = self._range_entry.get().strip()
        if not target:
            self._use_local_network()
            target = self._range_entry.get().strip()
            if not target:
                return
        plan = plan_targets(target)
        if plan.is_empty:
            problems = ", ".join(plan.problems) or target
            messagebox.showerror(
                APP_NAME, tr("Invalid IP range: {0}\n\n"
                             "Examples: 192.168.1.0/24, 192.168.1.1-100, 10.0.0.5").format(problems),
                parent=self)
            return
        try:
            request = self._build_request(target)
        except ValueError as exc:
            messagebox.showerror(APP_NAME, tr("Invalid port list: {0}").format(exc), parent=self)
            return
        self._save_options()
        self._cancel_auto()
        self._auto_run = False
        self._tabview.set(TAB_SCANNER)
        self._start_scan(request, clear=True)

    def _start_scan(self, request, clear: bool) -> None:
        while True:                                 # drop leftovers of a past run
            try:
                self._events.get_nowait()
            except queue.Empty:
                break
        if clear:
            self._devices.clear()
            self._new_devices.clear()
            self._gone = []
            self._shares_requested.clear()
            self._tree.clear()
            self._detail.set_device(None)
            self._reset_map(request.target_range)
        self._partial = not clear
        self._stop_event = threading.Event()
        self._scanning = True
        self._outcome = ""
        self._last_range = request.target_range
        self._last_profile = get_profile(request.profile).name
        self._scan_started = time.monotonic()
        self._set_buttons(scanning=True)
        self._set_status(tr("Scanning {0}…").format(request.target_range))
        self._tree.set_empty_message(tr("Looking for devices…"))
        self._progress.grid()
        self._progress.configure(mode="indeterminate")
        self._progress.start(12)
        self._update_summary()
        self._scan_thread = threading.Thread(
            target=self._run_scan, args=(request, self._stop_event),
            name="scan-worker", daemon=True,
        )
        self._scan_thread.start()

    def _previous_gateway_mac(self, gateway: str, target_range: str) -> str:
        """The router's MAC in the previous complete scan of this same range."""
        if not gateway or self.settings.last_scan_range != target_range:
            return ""
        return next((key for key, info in self.settings.last_scan.items()
                     if info.get("ip") == gateway and ":" in key), "")

    def _run_scan(self, request, stop_event: threading.Event) -> None:
        """Worker thread body: never touches tkinter."""
        try:
            devices = self._scanner.scan(request, stop_event)
            for device in devices:
                # Offline heuristics first: no extra traffic, just the ports found.
                device.findings = exposure_findings(device)
                device.risk_score = exposure_score(device)
            if devices and not stop_event.is_set():
                gateway = default_gateway()
                run_checks(devices, gateway=gateway,
                           previous_gateway_mac=self._previous_gateway_mac(
                               gateway, request.target_range),
                           stop=stop_event, progress=lambda done, total: self._events.put(
                               ScannerEvent(PHASE_CHECKS, "", done, total)))
            for device in devices:
                self._events.put(ScannerEvent(PHASE_DEVICE, device=device))
        except Exception as exc:  # noqa: BLE001 - surface any engine failure
            logger.exception("scan failed")
            self._events.put(ScannerEvent(PHASE_ERROR, str(exc), is_error=True))
        finally:
            self._events.put(ScannerEvent(WORKER_DONE))

    def _on_stop_click(self) -> None:
        if not self._scanning or self._stop_event.is_set():
            return
        self._stop_event.set()
        self._stop_btn.configure(state="disabled")
        self._set_status(tr("Stopping…"))

    def _set_buttons(self, scanning: bool) -> None:
        for widget in (self._scan_btn, self._range_entry):
            widget.configure(state="disabled" if scanning else "normal")
        for widget in (self._profile_menu, self._adapter_menu, self._timeout_menu,
                       self._threads_menu):
            widget.configure(state="disabled" if scanning else "readonly")
        self._stop_btn.configure(state="normal" if scanning else "disabled")

    def _poll_queue(self) -> None:
        try:
            for _ in range(MAX_EVENTS_PER_POLL):
                try:
                    event = self._events.get_nowait()
                except queue.Empty:
                    break
                self._handle_event(event)
            while True:
                try:
                    callback = self._calls.get_nowait()
                except queue.Empty:
                    break
                callback()
        except Exception:  # noqa: BLE001 - the poll loop must never die
            logger.exception("queue drain failed")
        self._schedule(POLL_INTERVAL_MS, self._poll_queue)

    def _handle_event(self, ev: ScannerEvent) -> None:
        phase = ev.phase
        if phase == PHASE_DEVICE and ev.device is not None:
            self._on_device_event(ev.device)
        elif phase in PROGRESS_PHASES:
            self._on_progress(ev)
        elif phase == PHASE_FINISHED:
            self._outcome = "Finished"
        elif phase == PHASE_CANCELLED:
            self._outcome = "Stopped"
        elif phase == PHASE_ERROR or ev.is_error:
            self._outcome = "Error"
            messagebox.showerror(tr("Scan error"), ev.message or tr("Unknown error"), parent=self)
        elif phase == WORKER_DONE:
            self._scan_finished()

    def _on_progress(self, ev: ScannerEvent) -> None:
        if self._stop_event.is_set():
            return
        text = tr(PHASE_TEXT.get(ev.phase, ev.phase))
        if ev.phase in ("Ports", PHASE_CHECKS) and ev.total:
            if str(self._progress.cget("mode")) != "determinate":
                self._progress.stop()
                self._progress.configure(mode="determinate", maximum=100)
            percent = ev.completed * 100 // ev.total
            self._progress.configure(value=percent)
            text += f" ({percent}%)"
        elif str(self._progress.cget("mode")) != "indeterminate":
            self._progress.configure(mode="indeterminate")
            self._progress.start(12)
        self._set_status(text + "…")

    def _on_device_event(self, device: Device) -> None:
        # A type the user picked by hand beats the guess, scan after scan.
        device.category = self._label_for(device).get("type") or device.category
        self._devices[device.ip_address] = device
        self._tree.set_alias(device.ip_address, self._label_for(device).get("name", ""))
        self._tree.upsert_device(device)
        self._map_device(device)
        self._update_summary()
        current = self._detail.device
        if current is not None and current.ip_address == device.ip_address:
            self._detail.set_device(device, self._label_for(device))

    def _scan_finished(self) -> None:
        self._scanning = False
        self._progress.stop()
        self._progress.grid_remove()
        self._tree.set_empty_message(tr(
            "No devices answered.\nCheck the range, try the Full profile, or run as "
            "administrator.") if self._outcome == "Finished" else tr(
            "No results yet.\nPress Scan (F5) to look for devices on your network."))
        self._set_buttons(scanning=False)
        if get_profile(self._profile_menu.get()) is not CUSTOM:
            self._ports_entry.configure(state="disabled")
        elapsed = time.monotonic() - self._scan_started
        complete = self._outcome == "Finished" and not self._partial
        if complete:
            self._mark_new_devices()
            self._track_changes()
            self._save_history()
        total = len(self._devices)
        verb = {"Finished": tr("Scan finished"), "Stopped": tr("Scan stopped"),
                "Error": tr("Scan failed")}.get(self._outcome, tr("Scan finished"))
        status = tr("{0}: {1} devices found in {2:.1f} s").format(verb, total, elapsed)
        self._update_summary()
        self._refresh_favorites()
        changes = len(self._new_devices) + len(self._gone)
        if self._auto_run and complete and changes:
            status = tr("Changes detected: {0} new, {1} gone (Ctrl+D)").format(
                len(self._new_devices), len(self._gone)) + " — " + status
        if complete:
            reasons = []
            if self._new_devices:
                reasons.append(tr("{0} new devices").format(len(self._new_devices)))
            rises = self._risk_rises(self._last_range)
            if rises:
                reasons.append(tr("risk went up on {0}").format(", ".join(rises)))
            if reasons:
                self._alert(", ".join(reasons))
            if self._watch_minutes():
                self._announce_unknown()
        if complete and self._watch_minutes():
            self._schedule_auto()
            status += tr("; next scan at {0:%H:%M}").format(
                datetime.fromtimestamp(self._auto_due))
        self._set_status(status)
        self._refresh_overview()
        if self._language_pending:
            self._apply_language()

    def _load_history_in_background(self) -> None:
        """Read the saved scans off the main thread, then draw the Overview from them."""
        folder = self._history_dir()

        def load() -> None:
            try:
                for _scan in scans(folder):
                    pass                      # fills history's per-file cache
            except OSError:
                pass
            self._call_soon(self._refresh_overview)

        threading.Thread(target=load, name="history-load", daemon=True).start()

    def _refresh_overview(self) -> None:
        """Redraw the Overview from the results on screen and the saved history."""
        try:
            history = load_history(folder=self._history_dir())
        except OSError:
            history = []
        self._overview.show(self._sorted_devices(), history, new=len(self._new_devices),
                            gone=len(self._gone), scanned=self._last_range)
        try:
            self._inventory = inventory(folder=self._history_dir())
        except OSError:
            self._inventory = {}
        self._detail.inventory = self._inventory
        self._apply_unseen()
        self._network_map.show(self._sorted_devices(), self._aliases())

    def _open_from_map(self, ip: str) -> None:
        """A device clicked on the map: show it in the Devices table."""
        self._tabview.set(TAB_SCANNER)
        self._select_from_map(ip)

    def _apply_unseen(self) -> None:
        """Show or hide the devices the history knows but this scan did not find."""
        for ip in list(self._ghosts):
            self._tree.remove_device(ip)
        self._ghosts.clear()
        if self._show_unseen_var.get():
            live = {device_identity(d) for d in self._devices.values()}
            for key, record in self._inventory.items():
                ip = record.device.ip_address
                if key in live or ip in self._devices or ip in self._ghosts:
                    continue
                self._ghosts[ip] = dataclasses.replace(record.device, is_alive=False)
                self._tree.upsert_device(self._ghosts[ip])
        current = self._detail.device
        if current is not None:
            self._detail.set_device(current, self._label_for(current))

    def _alert(self, message: str) -> None:
        """Beep; when the window is not in front, also mark the title and flash it."""
        self.bell()
        if self.focus_displayof() is None:
            self.title(f"(!) {APP_NAME} — {message}")
            flash_taskbar(self)

    def _clear_alert(self) -> None:
        if self.title() != APP_NAME:
            self.title(APP_NAME)

    def _risk_rises(self, target_range: str) -> list[str]:
        """IPs whose risk went up between the last two saved scans of this range."""
        if not target_range:
            return []
        try:
            same = [devices for _when, _path, devices, session in scans(self._history_dir())
                    if session.get("range") == target_range][-2:]
        except OSError:
            return []
        if len(same) < 2:
            return []
        diff = compare_scans(*same)
        return [ip for ip, (before, after) in diff.risk.items() if after > before]

    def _trust_path(self) -> Path:
        """Next to the settings file (the user's data folder), never in the repo."""
        return Path(settings_module.SETTINGS_FILE).parent / trust.TRUST_NAME

    def _history_dir(self) -> Path:
        """Next to the settings file, so tests that redirect one redirect both."""
        return Path(settings_module.SETTINGS_FILE).parent / "history"

    def _save_history(self) -> None:
        """Keep this complete scan for the Overview trend; never fails a scan."""
        try:
            save_scan(self._sorted_devices(), {"range": self._last_range,
                                               "profile": self._last_profile},
                      folder=self._history_dir())
        except Exception:  # noqa: BLE001 - history is a convenience
            logger.warning("Could not save the scan history", exc_info=True)

    def _mark_new_devices(self) -> None:
        """Flag devices never seen in an earlier scan (by MAC, else IP)."""
        known = self.settings.known_devices
        first_scan = not known
        today = datetime.now().strftime("%Y-%m-%d %H:%M")
        new: set[str] = set()
        for ip, device in self._devices.items():
            key = device.mac_address or ip
            if key not in known:
                known[key] = today
                if not first_scan:
                    new.add(ip)
        self._new_devices = new
        self._tree.set_marks(self._favorites, new, self._aliases())
        self._refresh_map_states()
        self.settings.save()

    def _track_changes(self) -> None:
        """Compare with the previous complete scan of the same range."""
        s = self.settings
        current = {device_key(d): {"ip": ip, "name": d.hostname or d.vendor or ""}
                   for ip, d in self._devices.items()}
        if s.last_scan_range == self._last_range:
            self._gone = [dict(info, key=key) for key, info in s.last_scan.items()
                          if key not in current]
        else:
            self._gone = []
        s.last_scan, s.last_scan_range = current, self._last_range
        s.save()

    def _update_summary(self) -> None:
        total = len(self._devices)
        if not total:
            self._summary_label.configure(
                text=tr("Press Scan to find the devices on your network.") if not self._scanning
                else tr("Looking for devices…"))
            return
        head = (tr("{0} devices on {1}").format(total, self._last_range) if self._last_range
                else tr("{0} devices").format(total))
        with_ports = sum(1 for d in self._devices.values() if open_ports(d))
        details = [tr("{0} with open ports").format(with_ports)]
        risky = sum(1 for d in self._devices.values() if d.risk_score >= 40)
        if risky:
            details.append(tr("{0} need attention").format(risky))
        if self._new_devices:
            details.append(tr("{0} new").format(len(self._new_devices)))
        if self._trusted or self._watch_chk.get():
            unknown = trust.unknown(map(watched_mac, self._devices.values()), self._trusted)
            if unknown:
                details.append(tr("{0} unknown").format(len(unknown)))
        if self._gone:
            details.append(tr("{0} no longer answering").format(len(self._gone)))
        shown = self._tree.row_count()
        if shown != total:
            details.append(tr("{0} shown").format(shown))
        self._summary_label.configure(text=f"{head}. " + ", ".join(details) + ".")

    def _label_for(self, device: Device | None) -> dict:
        if device is None:
            return {}
        return self.settings.device_labels.get(device_key(device), {})

    def _aliases(self) -> dict[str, str]:
        """Custom names: the Rename one, else the trusted list's (e.g. a copied Vigía list)."""
        names = {ip: self._label_for(d).get("name") or self._trusted.get(watched_mac(d) or "", "")
                 for ip, d in self._devices.items()}
        return {ip: name for ip, name in names.items() if name}

    # ------------------------------------------------------------------ #
    # Automatic rescans
    # ------------------------------------------------------------------ #
    def _watch_minutes(self) -> int:
        """Minutes between watch-mode scans; 0 while watch mode is off."""
        return WATCH_MINUTES.get(self._auto_menu.get(), 5) if self._watch_chk.get() else 0

    def _on_auto_change(self) -> None:
        """The Watch switch or its interval changed."""
        minutes = self._watch_minutes()
        self.settings.watch = bool(minutes)
        self.settings.watch_minutes = WATCH_MINUTES.get(self._auto_menu.get(), 5)
        self.settings.save()
        self._cancel_auto()
        self._tree.set_marks(self._favorites, trusted=self._trust_marks())
        self._update_summary()
        if not minutes:
            self._set_status(tr("Watch mode off"))
        elif self._scanning:
            pass  # the running scan schedules the next one when it ends
        elif self._devices:
            self._announce_unknown()
            self._schedule_auto()
            self._set_status(tr("Watching: a scan every {0} min; next scan at {1:%H:%M}").format(
                minutes, datetime.fromtimestamp(self._auto_due)))
        else:
            self._auto_scan()

    def _trust_marks(self) -> dict[str, str] | None:
        """What the Trust column compares with: nothing until watch mode is used."""
        return self._trusted if self._trusted or self._watch_chk.get() else None

    def _announce_unknown(self) -> None:
        """Windows notification for unknown devices not announced yet this session."""
        fresh = trust.fresh_unknown(map(watched_mac, self._devices.values()),
                                    self._trusted, self._announced)
        if not fresh:
            return
        by_mac = {trust.normalize(d.mac_address): d for d in self._devices.values()}
        names = [f"{display_name(by_mac[m], self._label_for(by_mac[m]).get('name', ''))} "
                 f"({by_mac[m].ip_address})" for m in fresh]
        text = tr("{0} unknown devices on your network: {1}").format(len(fresh), ", ".join(names))
        theme.notify(APP_NAME, text)
        self._alert(text)

    def _schedule_auto(self) -> None:
        self._cancel_auto()
        minutes = self._watch_minutes()
        if minutes:
            self._auto_due = time.time() + minutes * 60
            self._auto_job = self.after(minutes * 60 * 1000, self._auto_scan)

    def _cancel_auto(self) -> None:
        if self._auto_job is not None:
            try:
                self.after_cancel(self._auto_job)
            except (tk.TclError, ValueError):
                pass
            self._auto_job = None

    def _auto_scan(self) -> None:
        self._auto_job = None
        if self._scanning:
            self._schedule_auto()
            return
        target = self._last_range or self._range_entry.get().strip()
        try:
            request = self._build_request(target)
        except ValueError:
            return
        self._auto_run = True
        self._start_scan(request, clear=True)

    # ------------------------------------------------------------------ #
    # Device actions
    # ------------------------------------------------------------------ #
    @property
    def _favorites(self) -> set[str]:
        return set(self.settings.favorites)

    def _on_device_selected(self, ip: str) -> None:
        device = self._devices.get(ip) or self._ghosts.get(ip)
        self._detail.set_device(device, self._label_for(device))
        self._map.select(ip)

    def _select_all(self) -> None:
        self._tabview.set(TAB_SCANNER)
        self._tree._tree.selection_set(self._tree._tree.get_children())

    def _toggle_detail(self) -> None:
        self._props_var.set(not self._props_var.get())
        self._apply_props_visibility()

    # -- filter ---------------------------------------------------------- #
    def _apply_filter(self) -> None:
        self._tree.set_filter(self._filter_entry.get(),
                              only_open=bool(self._only_open_chk.get()))
        self._update_summary()

    def _clear_filter(self) -> None:
        self._filter_entry.delete(0, tk.END)
        self._apply_filter()

    def _focus_filter(self) -> None:
        self._tabview.set(TAB_SCANNER)
        self._filter_entry.focus_set()
        self._filter_entry.select_range(0, tk.END)

    def _refresh_favorites(self) -> None:
        self._favs_list.delete(*self._favs_list.get_children())
        for ip in self.settings.favorites:
            dev = self._devices.get(ip)
            if dev:
                name = self._label_for(dev).get("name") or dev.hostname or ip
                ports = dev.ports_compact()
                state = tr("Online") + (tr(", ports {0}").format(ports) if ports != "-" else "")
                self._favs_list.insert("", "end", iid=ip, image=self.icons.device(dev.category),
                                       values=(name, ip, device_row(dev)[COL_TYPE], state))
            else:
                self._favs_list.insert("", "end", iid=ip, image=self.icons.device("unknown"),
                                       values=(ip, ip, "", tr("Not found in the current results")),
                                       tags=("away",))

    def _on_fav_double_click(self, _event=None) -> None:
        selection = self._favs_list.selection()
        if not selection:
            return
        ip = selection[0]
        self._tabview.set(TAB_SCANNER)
        if ip in self._devices:
            self._select_from_map(ip)
        else:
            self._range_entry.set(ip)
            self._on_range_typed()
            self._set_status(tr("{0} is not in the current results. Press Scan to check it.").format(ip))

    def _on_fav_delete(self, _event=None) -> None:
        selection = self._favs_list.selection()
        if selection:
            self._toggle_favorite(selection[0])

    def _forget_known(self) -> None:
        if messagebox.askyesno(APP_NAME, tr("Forget every known device?\n\nThe next scan becomes the new baseline for the \"new device\" markers."), parent=self):
            self.settings.known_devices = {}
            self.settings.save()
            self._new_devices.clear()
            self._tree.set_marks(self._favorites, set())
            self._refresh_map_states()
            self._update_summary()

    def _sorted_devices(self) -> list[Device]:
        return sorted(self._devices.values(), key=lambda d: ip_key(d.ip_address))

    # ------------------------------------------------------------------ #
    # Dialogs and system
    # ------------------------------------------------------------------ #
    def _restart_elevated(self) -> None:
        """Relaunch through UAC so the ARP sweep and ICMP get raw sockets."""
        if getattr(sys, "frozen", False):
            program, params = sys.executable, ""
        else:
            program = sys.executable
            params = "-m weftscan.main"
        cwd = str(Path(__file__).resolve().parents[2])
        try:
            code = ctypes.windll.shell32.ShellExecuteW(None, "runas", program, params, cwd, 1)
        except (AttributeError, OSError) as exc:
            messagebox.showerror(APP_NAME, tr("Could not restart: {0}").format(exc), parent=self)
            return
        if code > 32:
            self.destroy()

    def _change_language(self) -> None:
        """Save the new language and apply it now, or when the running scan ends."""
        code = self._language_var.get()
        if code == self.settings.language and not self._language_pending:
            return
        self.settings.language = code
        self.settings.save()
        if self._scanning:
            # Rebuilding mid-scan would recreate the progress bar and buttons
            # the scan is driving; a sweep takes seconds, so wait for it.
            self._language_pending = True
            self._set_status(tr("The new language will apply when the scan ends"))
            return
        self._apply_language()

    def _change_appearance(self) -> None:
        """Light, dark or Windows' choice, applied at once like the language."""
        code = self._appearance_var.get()
        if code == self.settings.appearance and not self._language_pending:
            return
        self.settings.appearance = code
        self.settings.save()
        if self._scanning:
            self._language_pending = True
            self._set_status(tr("The new appearance will apply when the scan ends"))
            return
        self._apply_language()

    def _apply_language(self) -> None:
        """Rebuild every widget in the chosen language, keeping all state.

        The data lives on the window (devices, queues, scan engine, polling
        loop) and survives; only widgets are destroyed. The build methods
        already pass every text through tr(), so building again translates.
        """
        self._language_pending = False
        i18n.set_language(self.settings.language)
        # The same rebuild applies the appearance: palette, ttk styles and icons.
        theme.use(self.settings.appearance)
        theme.setup_style(self)
        theme.apply_title_bar(self)
        self.icons = theme.Icons()
        self._save_options()
        page = self._tabview._current
        range_text, search = self._range_entry.get(), self._filter_entry.get()
        selected = self._tree.get_selected_ips()
        status = self._status_label.cget("text")
        options_visible = self._options_visible
        tools, monitor = self._tools.handover(), self._monitor.handover()
        self._monitor_state, self._tools_state = monitor, tools

        for child in self.winfo_children():
            child.destroy()
        self._build_menu_bar()
        self._build_layout()
        self._monitor_state = self._tools_state = None

        self._load_options()
        self._range_entry.set(range_text)
        self._preview_range()
        self._filter_entry.insert(0, search)
        self._toggle_options(options_visible)
        self._reset_map(self._last_range)
        for device in list(self._devices.values()):
            self._on_device_event(device)
        self._tree.set_marks(self._favorites, self._new_devices, self._aliases())
        self._apply_filter()
        self._refresh_map_states()
        self._update_summary()
        self._refresh_favorites()
        self._refresh_overview()
        for ip in selected[:1]:
            self._tree.select(ip)
        self._tabview.set(page)
        self._set_status(status)

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def _save_geometry(self) -> None:
        try:
            zoomed = self.state() == "zoomed"
            if not zoomed:
                self.settings.window_geometry = self.geometry()
            self.settings.window_zoomed = zoomed
            self.settings.save()
        except tk.TclError:
            pass

    def destroy(self) -> None:
        self._stop_event.set()
        self._cancel_auto()
        self._save_geometry()
        try:
            self._monitor.shutdown()
        except Exception:  # noqa: BLE001
            pass
        for job in self._after_jobs:
            try:
                self.after_cancel(job)
            except (tk.TclError, ValueError):
                pass
        super().destroy()


def launch() -> None:
    """Create the main window and start the tkinter event loop."""
    theme.enable_dpi_awareness()
    app = ScannerApp()
    if app.settings.check_updates:
        app.after(4000, app.check_for_updates)     # once the window is up; silent unless news
    app.mainloop()


if __name__ == "__main__":
    launch()
