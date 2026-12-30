"""What the window does to one device or a selection: open it, rename it, trust it, rescan it, wake it, power it off, copy it.

Part of :class:`ui.ScannerApp`; split out of ui.py so each file has one job.
"""

from __future__ import annotations

import ipaddress
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from ..i18n import tr
from ..actions import trust
from ..actions.menu import best_web_port, open_remote_desktop, open_web, remote_power_async, wake_device
from ..core.models import APP_NAME
from ..nettools import tools as nettools
from .widgets import (TREE_COLUMNS, device_key, device_row, display_name, ip_key, open_ports,
                      watched_mac)
from .constants import SMB_PORTS, TAB_MONITOR, TAB_TOOLS
from ..core.devicetype import CATEGORY_NAMES


class DeviceActionsMixin:
    """Mixed into ScannerApp; uses its widgets and state."""

    def _rescan_host(self, ip: str) -> None:
        self._rescan_hosts([ip])

    def _rescan_hosts(self, ips: list[str]) -> None:
        if self._scanning or not ips:
            return
        try:
            request = self._build_request(",".join(ips))
        except ValueError as exc:
            messagebox.showerror(APP_NAME, tr("Invalid port list: {0}").format(exc), parent=self)
            return
        self._start_scan(request, clear=False)

    def _rescan_selected(self) -> None:
        ips = self._tree.get_selected_ips()
        if ips:
            self._rescan_hosts(ips)
        else:
            self._set_status(tr("Select a device to rescan it"))

    def _scan_subnet(self, ip: str) -> None:
        if self._scanning:
            return
        network = ipaddress.ip_network(f"{ip}/24", strict=False)
        self._range_entry.set(str(network))
        self._on_range_typed()
        self._on_scan_click()

    def _rename_selected(self) -> None:
        ip = self._tree.get_selected_ip()
        if ip:
            self._edit_label(ip)

    def _trust_selected(self) -> None:
        ip = self._tree.get_selected_ip()
        if ip:
            self._trust(ip)

    def _forget_selected(self) -> None:
        ip = self._tree.get_selected_ip()
        if ip:
            self._forget_trust(ip)

    def _trust_key(self, ip: str) -> str | None:
        """The device's MAC as the trusted list stores it; None when it has none usable."""
        device = self._devices.get(ip)
        return watched_mac(device) if device else None

    def _trust(self, ip: str) -> None:
        """Ask for a name and put the device on the trusted list (the name is shared with Rename)."""
        if self._trust_key(ip) is None:
            messagebox.showinfo(APP_NAME, tr("This device has no MAC address, so watch mode "
                                             "cannot recognise it."), parent=self)
            return
        self._edit_label(ip, trusting=True)

    def _forget_trust(self, ip: str) -> None:
        mac = self._trust_key(ip)
        if mac in self._trusted:
            del self._trusted[mac]
            self._save_trusted()

    def _save_trusted(self) -> None:
        try:
            trust.save(self._trusted, self._trust_path())
        except OSError as exc:
            messagebox.showerror(APP_NAME, tr("Could not save the trusted list: {0}").format(exc),
                                 parent=self)
        self._tree.set_marks(self._favorites, aliases=self._aliases(), trusted=self._trust_marks())
        self._update_summary()

    def _edit_label(self, ip: str, trusting: bool = False) -> None:
        """Small dialog to give a device a custom name and a note (and, when trusting, trust it)."""
        device = self._devices.get(ip)
        if device is None:
            return
        current = self._label_for(device)
        window = tk.Toplevel(self)
        window.title(tr("Trust device") if trusting else tr("Rename device"))
        window.resizable(False, False)
        window.transient(self)
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text=f"{ip}    {device.mac_address or ''}    "
                              f"{device.hostname or device.vendor or ''}",
                  style="Muted.TLabel").grid(row=0, column=0, columnspan=2, sticky="w",
                                             pady=(0, 8))
        ttk.Label(frame, text=tr("Name:")).grid(row=1, column=0, sticky="w", padx=(0, 8))
        name = ttk.Entry(frame, width=40)
        name.grid(row=1, column=1, sticky="ew", pady=2)
        name.insert(0, current.get("name", "") or (
            self._trusted.get(self._trust_key(ip), "") or display_name(device) if trusting else ""))
        ttk.Label(frame, text=tr("Note:")).grid(row=2, column=0, sticky="w", padx=(0, 8))
        note = ttk.Entry(frame, width=40)
        note.grid(row=2, column=1, sticky="ew", pady=2)
        note.insert(0, current.get("note", ""))
        ttk.Label(frame, text=tr("Type:")).grid(row=3, column=0, sticky="w", padx=(0, 8))
        # Display name -> category key; "Automatic" keeps WeftScan's own guess.
        choices = {tr("Automatic"): ""}
        choices.update(sorted(((tr(label), key) for key, label in CATEGORY_NAMES.items()
                               if key not in ("this_computer", "unknown")),
                              key=lambda item: item[0]))
        kind = ttk.Combobox(frame, values=list(choices), state="readonly", width=38)
        kind.grid(row=3, column=1, sticky="ew", pady=2)
        kind.set(next((label for label, key in choices.items()
                       if key and key == current.get("type")), tr("Automatic")))

        def save() -> None:
            if trusting:
                if not name.get().strip():
                    name.focus_set()  # a trusted device needs a name
                    return
                self._trusted[self._trust_key(ip)] = name.get().strip()
            self.set_label(ip, name.get(), note.get(), category=choices.get(kind.get(), ""))
            window.destroy()

        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text=tr("OK"), default="active", command=save).pack(side="left")
        ttk.Button(buttons, text=tr("Cancel"), command=window.destroy).pack(side="left", padx=(6, 0))
        window.bind("<Return>", lambda _e: save())
        window.bind("<Escape>", lambda _e: window.destroy())
        window.after(50, lambda: (window.focus_force(), name.focus_set(),
                                  name.select_range(0, tk.END)))

    def set_label(self, ip: str, name: str, note: str = "", category: str = "") -> None:
        """Store (or clear, when all are empty) a device's name, note and corrected type."""
        device = self._devices.get(ip)
        if device is None:
            return
        key = device_key(device)
        name, note = name.strip(), note.strip()
        mac = self._trust_key(ip)
        if mac in self._trusted and name:
            self._trusted[mac] = name  # one name per device: Rename also renames it in the list
            self._save_trusted()
        if name or note or category:
            label = {"name": name, "note": note}
            if category:
                label["type"] = category
                device.category = category
            self.settings.device_labels[key] = label
        else:
            self.settings.device_labels.pop(key, None)
        self.settings.save()
        self._tree.set_alias(ip, name)
        self._tree.upsert_device(device)
        self._map_device(device)
        if self._detail.device is not None and self._detail.device.ip_address == ip:
            self._detail.set_device(device, self._label_for(device))
        self._refresh_favorites()

    def _on_device_expand(self, ip: str) -> None:
        """List shared folders the first time a Windows host is expanded."""
        dev = self._devices.get(ip)
        if dev is None or ip in self._shares_requested or sys.platform != "win32":
            return
        if not {p.number for p in open_ports(dev)} & SMB_PORTS:
            return
        self._shares_requested.add(ip)
        self._set_status(tr("Reading shared folders of {0}…").format(ip))

        def work() -> None:
            result = nettools.list_shares(ip)
            shares = result.data or []
            self._call_soon(lambda: self._show_shares(ip, shares, result.error))

        threading.Thread(target=work, name="shares", daemon=True).start()

    def _show_shares(self, ip: str, shares: list, error: str) -> None:
        self._tree.add_shares(ip, shares)
        if shares:
            self._set_status(tr("{0} shares {1} folder(s)").format(ip, len(shares)))
        else:
            self._set_status(tr("{0}: no shared folders").format(ip) + (f" ({error})" if error else ""))

    def _open_share(self, ip: str, name: str) -> None:
        if sys.platform == "win32":
            try:
                os.startfile(f"\\\\{ip}\\{name}")  # noqa: S606 - opens Explorer
            except OSError as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=self)

    def _open_tool(self, name: str, values: dict, run: bool = False) -> None:
        self._tabview.set(TAB_TOOLS)
        if run:
            self._tools.run_tool(name, values)
        else:
            self._tools.select_tool(name, values)

    def _monitor_host(self, ip: str) -> None:
        dev = self._devices.get(ip)
        label = (self._label_for(dev).get("name") or dev.hostname) if dev else ""
        self._monitor.add_host(ip, label=label or ip, category=dev.category if dev else "")
        self._tabview.set(TAB_MONITOR)

    def _open_device_web(self, ip: str) -> None:
        dev = self._devices.get(ip)
        if not dev:
            return
        port = best_web_port(dev)
        if port:
            open_web(dev.ip_address, port)
        elif {p.number for p in open_ports(dev)} & SMB_PORTS:
            self._open_shares(ip)
        else:
            self._set_status(tr("{0} has no web page or shared folders to open").format(ip))

    def _open_rdp(self, ip: str) -> None:
        ok, message = open_remote_desktop(ip)
        if not ok:
            messagebox.showerror(APP_NAME, message, parent=self)

    def _open_ssh(self, ip: str) -> None:
        try:
            if sys.platform == "win32":
                subprocess.Popen(["cmd", "/c", "start", "SSH", "ssh", ip])
            else:
                subprocess.Popen(["x-terminal-emulator", "-e", "ssh", ip])
        except OSError as exc:
            messagebox.showerror(APP_NAME, tr("Could not start ssh: {0}").format(exc), parent=self)

    def _open_shares(self, ip: str) -> None:
        if sys.platform == "win32":
            try:
                os.startfile(f"\\\\{ip}")  # noqa: S606 - opens Explorer on the share list
            except OSError as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=self)
        else:
            messagebox.showinfo(APP_NAME, tr("Open smb://{0} in your file manager.").format(ip), parent=self)

    def _wake(self, ip: str) -> None:
        dev = self._devices.get(ip)
        if not dev:
            return
        ok, message = wake_device(dev)
        if ok:
            self._set_status(tr("Wake-on-LAN packet sent to {0}").format(message))
        else:
            messagebox.showerror(tr("Wake-on-LAN"), message, parent=self)

    def _power(self, ip: str, action: str) -> None:
        if ip in self._power_busy:
            return
        dev = self._devices.get(ip)
        name = (self._label_for(dev).get("name") or dev.hostname) if dev else ""
        target = f"{name} ({ip})" if name else ip
        if action != "abort":
            question = (tr("Ask {0} to shut down in 30 seconds?") if action == "shutdown"
                        else tr("Ask {0} to restart in 30 seconds?")).format(target)
            if not messagebox.askyesno(
                    tr("Confirm"), question + "\n\n" + tr(
                        "The remote computer must allow it and you need administrator "
                        "rights on it. Its user sees a warning and can be told to "
                        "save their work."), icon="warning", parent=self):
                return
        self._power_busy.add(ip)
        self._set_status(tr("Sending the command to {0}…").format(target))
        # shutdown.exe may wait 30 s for a silent host: run it off the UI thread
        # and hand the result back through the queue the window already drains.
        remote_power_async(ip, action, lambda result: self._call_soon(
            lambda: self._power_done(ip, result)))

    def _power_done(self, ip: str, result: tuple[bool, str]) -> None:
        self._power_busy.discard(ip)
        ok, message = result
        if ok:
            self._set_status(message)
        else:
            self._set_status(tr("The command to {0} failed").format(ip))
            messagebox.showerror(APP_NAME, message, parent=self)

    def _copy(self, text: str) -> None:
        if not text:
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._set_status(tr("Copied to clipboard: {0}").format(text.splitlines()[0][:60]))

    def _copy_selected(self) -> None:
        """Selected rows as tab-separated text (pastes into Excel)."""
        ips = self._tree.get_selected_ips()
        if not ips:
            return
        header = "\t".join(label for label, *_rest in TREE_COLUMNS)
        rows = [header] + ["\t".join(device_row(self._devices[ip],
                                                self._label_for(self._devices[ip]).get("name", ""),
                                                self._trust_marks()))
                           for ip in ips if ip in self._devices]
        self._copy("\n".join(rows))
        self._set_status(tr("Copied {0} row(s)").format(len(rows) - 1))

    def _on_ctrl_c(self, event) -> None:
        if event.widget is self._tree._tree:
            self._copy_selected()

    # -- favorites ------------------------------------------------------- #
    def _toggle_favorite(self, ip: str) -> None:
        favorites = self._favorites ^ {ip}
        self.settings.favorites = sorted(favorites, key=ip_key)
        self.settings.save()
        self._tree.set_marks(favorites)
        self._refresh_map_states()
        self._refresh_favorites()

    def _add_favorites(self, ips: list[str]) -> None:
        favorites = self._favorites | set(ips)
        self.settings.favorites = sorted(favorites, key=ip_key)
        self.settings.save()
        self._tree.set_marks(favorites)
        self._refresh_map_states()
        self._refresh_favorites()
