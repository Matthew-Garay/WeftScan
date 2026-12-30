"""Menu bar, the device context menu and the Help dialogs.

Part of :class:`ui.ScannerApp`; split out of ui.py so each file has one job.
"""

from __future__ import annotations

import platform
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox
from ..i18n import tr
from .. import i18n
from ..actions.menu import best_web_port, open_ftp, open_web
from ..core.models import APP_NAME, APP_VERSION
from ..actions.updates import RELEASES_PAGE, newer_release
from ..core.paths import LOG_NAME, data_dir, is_portable
from ..core.utils import default_gateway
from .compare_dialog import CompareDialog
from .schedule_dialog import ScheduleDialog
from .widgets import device_row, open_ports
from .constants import (APP_AUTHOR, BUG_URL, GUIDE_URL, SMB_PORTS, TAB_MONITOR, TAB_TOOLS,
                        WINDOWS_PORTS)


class MenusMixin:
    """Mixed into ScannerApp; uses its widgets and state."""

    # ------------------------------------------------------------------ #
    # Menu bar
    # ------------------------------------------------------------------ #
    def _build_menu_bar(self) -> None:
        bar = tk.Menu(self)
        self.config(menu=bar)

        m_file = tk.Menu(bar, tearoff=0)
        m_file.add_command(label=tr("Scan"), accelerator="F5", command=self._on_scan_click)
        m_file.add_command(label=tr("Stop"), accelerator="Esc", command=self._on_stop_click)
        m_file.add_separator()
        m_file.add_command(label=tr("Open results…"), accelerator="Ctrl+O",
                           command=self._open_results)
        m_file.add_command(label=tr("Save results as…"), accelerator="Ctrl+S",
                           command=self._export)
        m_file.add_command(label=tr("Export inventory…"), command=self._export_inventory)
        m_file.add_command(label=tr("Security report…"), accelerator="Ctrl+P",
                           command=self._report)
        m_file.add_separator()
        m_file.add_command(label=tr("Exit"), command=self.destroy)
        bar.add_cascade(label=tr("File"), menu=m_file)

        m_edit = tk.Menu(bar, tearoff=0)
        m_edit.add_command(label=tr("Copy"), accelerator="Ctrl+C", command=self._copy_selected)
        m_edit.add_command(label=tr("Select all"), accelerator="Ctrl+A", command=self._select_all)
        m_edit.add_separator()
        m_edit.add_command(label=tr("Find…"), accelerator="Ctrl+F", command=self._focus_filter)
        m_edit.add_command(label=tr("Rename…"), accelerator="F2", command=self._rename_selected)
        m_edit.add_separator()
        m_edit.add_command(label=tr("Trust…"), command=self._trust_selected)
        m_edit.add_command(label=tr("Forget"), command=self._forget_selected)
        bar.add_cascade(label=tr("Edit"), menu=m_edit)

        m_view = tk.Menu(bar, tearoff=0)
        self._props_var = tk.BooleanVar(self, value=self.settings.show_properties)
        m_view.add_checkbutton(label=tr("Details panel"), accelerator="F9",
                               variable=self._props_var, command=self._apply_props_visibility)
        self._options_var = tk.BooleanVar(self, value=False)
        self._show_unseen_var = tk.BooleanVar(self, value=bool(self._ghosts))
        m_view.add_checkbutton(label=tr("Show devices not seen in this scan"),
                               variable=self._show_unseen_var, command=self._apply_unseen)
        m_view.add_checkbutton(label=tr("Scan options"), accelerator="F8",
                               variable=self._options_var,
                               command=lambda: self._toggle_options(self._options_var.get()))
        self._view_menu = m_view
        m_view.add_separator()
        m_view.add_command(label=tr("Expand all"), command=lambda: self._tree.expand_all(True))
        m_view.add_command(label=tr("Collapse all"), command=lambda: self._tree.expand_all(False))
        m_view.add_separator()
        m_view.add_command(label=tr("Changes since last scan…"), accelerator="Ctrl+D",
                           command=self._show_changes)
        m_view.add_command(label=tr("Compare scans…"),
                           command=lambda: CompareDialog(self, self._history_dir()))
        bar.add_cascade(label=tr("View"), menu=m_view)

        self._actions_menu = tk.Menu(bar, tearoff=0, postcommand=self._fill_actions_menu)
        bar.add_cascade(label=tr("Actions"), menu=self._actions_menu)

        m_tools = tk.Menu(bar, tearoff=0)
        m_tools.add_command(label=tr("Diagnose my connection"),
                            command=lambda: self._open_tool("Diagnose my connection", {}, run=True))
        m_tools.add_command(label=tr("Open router page"), command=self._open_router_page)
        m_tools.add_separator()
        for label, tool, values in (
            ("Ping default gateway", "Ping", lambda: {"host": default_gateway()}),
            ("Traceroute to the Internet", "Traceroute", lambda: {"host": "8.8.8.8"}),
            ("ARP table", "ARP table", dict),
            ("Network adapters", "Network adapters", dict),
            ("Listening ports on this PC", "Listening ports", dict),
        ):
            m_tools.add_command(label=tr(label),
                                command=lambda t=tool, v=values: self._open_tool(t, v(), run=True))
        m_tools.add_separator()
        m_tools.add_command(label=tr("All tools"), accelerator="Ctrl+T",
                            command=lambda: self._tabview.set(TAB_TOOLS))
        m_tools.add_command(label=tr("Monitor"), accelerator="Ctrl+M",
                            command=lambda: self._tabview.set(TAB_MONITOR))
        bar.add_cascade(label=tr("Tools"), menu=m_tools)

        m_cfg = tk.Menu(bar, tearoff=0)
        m_cfg.add_command(label=tr("Detect my network range"), command=self._use_local_network)
        m_cfg.add_command(label=tr("Clear address history"), command=self._clear_history)
        m_cfg.add_command(label=tr("Forget known devices"), command=self._forget_known)
        m_cfg.add_command(label=tr("Scheduled scans…"), command=self._schedule_scans)
        m_cfg.add_separator()
        m_lang = tk.Menu(m_cfg, tearoff=0)
        self._language_var = tk.StringVar(self, value=self.settings.language)
        for code, name in i18n.LANGUAGES.items():
            m_lang.add_radiobutton(label=name, value=code, variable=self._language_var,
                                   command=self._change_language)
        m_cfg.add_cascade(label=tr("Language"), menu=m_lang)
        m_look = tk.Menu(m_cfg, tearoff=0)
        self._appearance_var = tk.StringVar(self, value=self.settings.appearance)
        for code, name in (("light", "Light"), ("dark", "Dark"), ("system", "Same as Windows")):
            m_look.add_radiobutton(label=tr(name), value=code, variable=self._appearance_var,
                                   command=self._change_appearance)
        m_cfg.add_cascade(label=tr("Appearance"), menu=m_look)
        self._updates_var = tk.BooleanVar(self, value=self.settings.check_updates)
        m_cfg.add_checkbutton(label=tr("Check for updates at start"), variable=self._updates_var,
                              command=self._toggle_update_check)
        if sys.platform == "win32" and not self._elevated:
            m_cfg.add_separator()
            m_cfg.add_command(label=tr("Restart as administrator"), command=self._restart_elevated)
        bar.add_cascade(label=tr("Settings"), menu=m_cfg)

        m_help = tk.Menu(bar, tearoff=0)
        m_help.add_command(label=tr("Quick guide"), accelerator="F1", command=self._show_help)
        m_help.add_command(label=tr("User guide (online)"), command=lambda: webbrowser.open(GUIDE_URL))
        m_help.add_command(label=tr("Check for updates"), command=lambda: self.check_for_updates(False))
        m_help.add_command(label=tr("Report a bug…"), command=self._report_bug)
        m_help.add_separator()
        m_help.add_command(label=tr("About {0}").format(APP_NAME), command=self._show_about)
        bar.add_cascade(label=tr("Help"), menu=m_help)

        for key, action in (
            ("<F5>", self._on_scan_click), ("<Escape>", self._on_stop_click),
            ("<Control-s>", self._export), ("<Control-p>", self._report),
            ("<Control-o>", self._open_results),
            ("<Control-r>", self._rescan_selected), ("<F1>", self._show_help),
            ("<F8>", lambda: self._toggle_options(not self._options_visible)),
            ("<F9>", self._toggle_detail),
            ("<Control-f>", self._focus_filter),
            ("<Control-d>", self._show_changes),
            ("<F2>", self._rename_selected),
            ("<Control-t>", lambda: self._tabview.set(TAB_TOOLS)),
            ("<Control-m>", lambda: self._tabview.set(TAB_MONITOR)),
        ):
            self.bind(key, lambda _e, a=action: a())

        self._context = tk.Menu(self, tearoff=0)

    # ------------------------------------------------------------------ #
    # Device menus (context menu and the Actions menu share one builder)
    # ------------------------------------------------------------------ #
    def _fill_actions_menu(self) -> None:
        menu = self._actions_menu
        menu.delete(0, tk.END)
        ips = self._tree.get_selected_ips()
        if not ips:
            menu.add_command(label=tr("Select a device first"), state="disabled")
            return
        self._fill_device_menu(menu, ips)

    def _show_context(self, ip: str, x: int, y: int) -> None:
        ips = self._tree.get_selected_ips() or [ip]
        if ip not in ips:
            ips = [ip]
        self._context.delete(0, tk.END)
        self._fill_device_menu(self._context, ips)
        try:
            self._context.tk_popup(x, y)
        finally:
            self._context.grab_release()

    def _fill_device_menu(self, menu: tk.Menu, ips: list[str]) -> None:
        """Commands for one device, or bulk commands for several."""
        devices = [self._devices[ip] for ip in ips if ip in self._devices]
        if not devices:
            return
        if len(devices) > 1:
            count = len(devices)
            menu.add_command(label=tr("Rescan {0} devices").format(count),
                             command=lambda: self._rescan_hosts([d.ip_address for d in devices]))
            menu.add_command(label=tr("Wake-on-LAN ({0})").format(count),
                             command=lambda: [self._wake(d.ip_address) for d in devices])
            menu.add_command(label=tr("Add {0} to monitor").format(count),
                             command=lambda: [self._monitor_host(d.ip_address) for d in devices])
            menu.add_command(label=tr("Add {0} to favorites").format(count),
                             command=lambda: self._add_favorites([d.ip_address for d in devices]))
            menu.add_separator()
            menu.add_command(label=tr("Copy {0} rows").format(count), accelerator="Ctrl+C",
                             command=self._copy_selected)
            menu.add_command(label=tr("Copy IP addresses"),
                             command=lambda: self._copy("\n".join(d.ip_address for d in devices)))
            return

        dev = devices[0]
        ip = dev.ip_address
        ports = {p.number for p in open_ports(dev)}
        web = best_web_port(dev)

        def state(enabled: bool) -> str:
            return "normal" if enabled else "disabled"

        m_open = tk.Menu(menu, tearoff=0)
        m_open.add_command(label=tr("HTTP"), state=state(bool(ports & {80, 8000, 8080, 5000})),
                           command=lambda: open_web(ip, next(p for p in (80, 8080, 8000, 5000)
                                                            if p in ports)))
        m_open.add_command(label=tr("HTTPS"), state=state(bool(ports & {443, 8443})),
                           command=lambda: open_web(ip, 443 if 443 in ports else 8443))
        m_open.add_command(label=tr("FTP"), state=state(21 in ports), command=lambda: open_ftp(ip))
        m_open.add_separator()
        m_open.add_command(label=tr("Remote Desktop (RDP)"), state=state(3389 in ports),
                           command=lambda: self._open_rdp(ip))
        m_open.add_command(label=tr("SSH"), state=state(22 in ports),
                           command=lambda: self._open_ssh(ip))
        m_open.add_command(label=tr("Shared folders"), state=state(bool(ports & SMB_PORTS)),
                           command=lambda: self._open_shares(ip))
        menu.add_command(label=tr("Open"), accelerator="Enter", state=state(bool(web)),
                         command=lambda: self._open_device_web(ip))
        menu.add_cascade(label=tr("Open with"), menu=m_open)
        menu.add_separator()

        menu.add_command(label=tr("Rescan"), accelerator="Ctrl+R",
                         command=lambda: self._rescan_host(ip))
        menu.add_command(label=tr("Scan its subnet (/24)"), command=lambda: self._scan_subnet(ip))
        m_tools = tk.Menu(menu, tearoff=0)
        m_tools.add_command(label=tr("Ping"), command=lambda: self._open_tool(
            "Ping", {"host": ip}, run=True))
        m_tools.add_command(label=tr("Traceroute"), command=lambda: self._open_tool(
            "Traceroute", {"host": ip}, run=True))
        m_tools.add_command(label=tr("All ports (1-65535)"), command=lambda: self._open_tool(
            "Port check", {"host": ip, "ports": "1-65535", "timeout": "0.3"}, run=True))
        m_tools.add_command(label=tr("Shared folders"), state=state(bool(ports & SMB_PORTS)),
                            command=lambda: self._open_tool(
                                "Shared folders", {"host": ip}, run=True))
        m_tools.add_command(label=tr("TLS certificate"), state=state(bool(ports & {443, 8443})),
                            command=lambda: self._open_tool(
                                "TLS certificate",
                                {"host": ip, "port": "443" if 443 in ports else "8443"},
                                run=True))
        m_tools.add_command(label=tr("HTTP security headers"), state=state(bool(web)),
                            command=lambda: self._open_tool(
                                "HTTP headers",
                                {"url": f"{'https' if web in (443, 8443) else 'http'}://{ip}"
                                        + ("" if web in (80, 443) else f":{web}")},
                                run=True))
        menu.add_cascade(label=tr("Tools"), menu=m_tools)
        menu.add_command(label=tr("Add to monitor"), command=lambda: self._monitor_host(ip))

        m_power = tk.Menu(menu, tearoff=0)
        windows = sys.platform == "win32" and bool(ports & WINDOWS_PORTS)
        # One command at a time per host: the next waits for shutdown.exe's answer.
        power_ok = windows and ip not in self._power_busy
        m_power.add_command(label=tr("Wake-on-LAN"), state=state(bool(dev.mac_address)),
                            command=lambda: self._wake(ip))
        m_power.add_separator()
        m_power.add_command(label=tr("Shut down…"), state=state(power_ok),
                            command=lambda: self._power(ip, "shutdown"))
        m_power.add_command(label=tr("Restart…"), state=state(power_ok),
                            command=lambda: self._power(ip, "restart"))
        m_power.add_command(label=tr("Cancel shutdown"), state=state(power_ok),
                            command=lambda: self._power(ip, "abort"))
        menu.add_cascade(label=tr("Power"), menu=m_power)
        menu.add_separator()

        menu.add_command(label=tr("Rename…"), accelerator="F2", command=lambda: self._edit_label(ip))
        if self._trust_key(ip) in self._trusted:
            menu.add_command(label=tr("Forget"), command=lambda: self._forget_trust(ip))
        else:
            menu.add_command(label=tr("Trust…"), state=state(self._trust_key(ip) is not None),
                             command=lambda: self._trust(ip))
        menu.add_command(label=tr("Remove from favorites") if ip in self._favorites
                         else tr("Add to favorites"), command=lambda: self._toggle_favorite(ip))
        m_copy = tk.Menu(menu, tearoff=0)
        m_copy.add_command(label=tr("Row"), accelerator="Ctrl+C", command=self._copy_selected)
        m_copy.add_command(label=tr("IP address"), command=lambda: self._copy(ip))
        m_copy.add_command(label=tr("MAC address"), state=state(bool(dev.mac_address)),
                           command=lambda: self._copy(dev.mac_address or ""))
        m_copy.add_command(label=tr("Name"), command=lambda: self._copy(
            device_row(dev, self._label_for(dev).get("name", ""))[0]))
        menu.add_cascade(label=tr("Copy"), menu=m_copy)

    def _schedule_scans(self) -> None:
        def saved(text: str) -> None:
            self.settings.save()
            self._set_status(text)

        ScheduleDialog(self, self.settings, self._range_entry.get().strip(), saved)

    def _open_router_page(self) -> None:
        """The router's settings page: the address it announces, else its web port."""
        gateway = default_gateway()
        if not gateway:
            messagebox.showinfo(APP_NAME, tr("No router found on this network."), parent=self)
            return
        dev = self._devices.get(gateway)
        admin = dev.details.get("Admin page", "") if dev else ""
        if admin.startswith(("http://", "https://")):
            webbrowser.open(admin)
        else:
            open_web(gateway, (best_web_port(dev) if dev else None) or 80)

    def _toggle_update_check(self) -> None:
        self.settings.check_updates = bool(self._updates_var.get())
        self.settings.save()

    def check_for_updates(self, quiet: bool = True) -> None:
        """Ask GitHub on a thread; ``quiet`` stays silent unless there is news."""
        def work() -> None:
            version = newer_release(APP_VERSION)
            self._call_soon(lambda: self._show_update(version, quiet))

        threading.Thread(target=work, name="update-check", daemon=True).start()

    def _show_update(self, version: str | None, quiet: bool) -> None:
        if version:
            if messagebox.askyesno(APP_NAME, tr(
                    "WeftScan {0} is available (you have {1}). Open the download page?").format(
                    version, APP_VERSION), parent=self):
                webbrowser.open(RELEASES_PAGE)
        elif not quiet:
            messagebox.showinfo(APP_NAME, tr("You have the latest version ({0}).").format(APP_VERSION)
                                if version == "" else
                                tr("Could not reach GitHub to check for updates."), parent=self)

    def bug_report_text(self) -> str:
        """Version, system and the end of the log: what a bug report needs."""
        log = data_dir() / LOG_NAME
        try:
            tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
        except OSError:
            tail = []
        lines = [f"WeftScan {APP_VERSION}", f"Windows: {platform.platform()}",
                 f"Python: {platform.python_version()}" + (" (exe)" if getattr(sys, "frozen", False) else ""),
                 f"Administrator: {'yes' if self._elevated else 'no'}",
                 f"Language: {self.settings.language}", f"Portable: {'yes' if is_portable() else 'no'}"]
        return "\n".join(lines + (["", "Last log lines:", *tail] if tail else []))

    def _report_bug(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.bug_report_text())
        messagebox.showinfo(APP_NAME, tr(
            "The version, Windows details and the last log lines were copied. Paste them into "
            "the form that opens now; remove any address you prefer not to share."), parent=self)
        webbrowser.open(BUG_URL)

    def _show_about(self) -> None:
        messagebox.showinfo(
            tr("About {0}").format(APP_NAME),
            f"{APP_NAME} {APP_VERSION}\n{APP_AUTHOR}\n\n" + tr(
                "Network scanner for local networks: finds devices, open ports and "
                "shared folders, and includes diagnostic tools and a host monitor.\n\n"
                "Only scan networks you own or are allowed to test."), parent=self)

    def _show_help(self) -> None:
        messagebox.showinfo(
            tr("Quick guide"),
            tr("Scanning\n"
            "  Type a range (192.168.1.0/24, 192.168.1.1-100, 10.0.0.5) or pick an "
            "adapter, choose a profile and press Scan (F5). Esc stops.\n\n"
            "Results\n"
            "  Click a device to see its properties. Expand it to list its services and "
            "shared folders. Double-click or Enter opens its web page or shares. "
            "Right-click for Open with, Tools, Power and Copy.\n\n"
            "Markers\n"
            "  Blue: new device. Orange/red: security findings. Star: favorite.\n\n"
            "Keyboard\n"
            "  F5 Scan, Esc Stop, Ctrl+R Rescan, F2 Rename, Ctrl+C Copy rows, "
            "Ctrl+F Search, Ctrl+D Changes, F8 Options, F9 Properties, "
            "Ctrl+O Open results, Ctrl+S Save results, Ctrl+P Report.\n\n"
            "Command line\n"
            "  python -m weftscan 192.168.1.0/24 -p quick"), parent=self)
