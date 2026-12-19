"""Results on disk: export, open saved results, the security report and the changes since the last scan.

Part of :class:`ui.ScannerApp`; split out of ui.py so each file has one job.
"""

from __future__ import annotations

import logging
import os
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ..actions.exporter import export as export_devices
from ..actions.exporter import load_json
from ..actions.history import device_identity, export_inventory
from ..core.models import APP_NAME
from ..i18n import tr
from . import theme
from .constants import TAB_SCANNER
from .widgets import ip_key

logger = logging.getLogger(__name__)


class ReportsMixin:
    """Mixed into ScannerApp; uses its widgets and state."""

    # -- files ----------------------------------------------------------- #
    def _require_devices(self) -> bool:
        if not self._devices:
            messagebox.showwarning(APP_NAME, tr("There are no results yet. Run a scan first."),
                                   parent=self)
            return False
        return True

    def _export_inventory(self) -> None:
        """Every device the history has seen, as CSV for a spreadsheet."""
        if not self._inventory:
            messagebox.showinfo(APP_NAME, tr("Run a complete scan first: the inventory is built "
                                             "from the saved scans."), parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self, title=tr("Export inventory"), defaultextension=".csv",
            initialfile=f"weftscan_inventory_{datetime.now():%Y%m%d}",
            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        names = {(key.upper() if ":" in key else key): label.get("name", "")
                 for key, label in self.settings.device_labels.items()}
        present = {device_identity(d) for d in self._devices.values()}
        try:
            written = export_inventory(self._inventory, path, names=names, present=present)
        except OSError as exc:
            messagebox.showerror(APP_NAME, tr("Could not save: {0}").format(exc), parent=self)
            return
        self._set_status(tr("Saved {0} devices to {1}").format(len(self._inventory), written))

    def _export(self) -> None:
        if self._scanning or not self._require_devices():
            return
        path = filedialog.asksaveasfilename(
            parent=self, title=tr("Save results as"), defaultextension=".csv",
            filetypes=[("CSV (Excel)", "*.csv"), ("JSON (can be reopened)", "*.json")],
            initialfile=f"weftscan_{datetime.now():%Y%m%d_%H%M}",
        )
        if not path:
            return
        try:
            written = export_devices(self._sorted_devices(), path,
                                     extra={"range": self._last_range,
                                            "profile": self._last_profile})
        except Exception as exc:  # noqa: BLE001
            logger.exception("export failed")
            messagebox.showerror(APP_NAME, tr("Could not save the results:\n{0}").format(exc), parent=self)
            return
        self._set_status(tr("Saved {0} devices to {1}").format(len(self._devices), written))

    def _open_results(self) -> None:
        if self._scanning:
            return
        path = filedialog.askopenfilename(
            parent=self, title=tr("Open results"), filetypes=[("WeftScan results", "*.json")])
        if path:
            self.load_results(path)

    def load_results(self, path: str) -> bool:
        """Replace the table with devices saved earlier as JSON."""
        try:
            devices, session = load_json(path)
        except ValueError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            return False
        self._devices.clear()
        self._new_devices.clear()
        self._gone = []
        self._shares_requested.clear()
        self._tree.clear()
        self._detail.set_device(None)
        self._last_range = str(session.get("range", ""))
        self._reset_map(self._last_range)
        if self._last_range:
            self._range_entry.set(self._last_range)
            self._on_range_typed()
        for device in devices:
            self._on_device_event(device)
        if self._last_range:
            self._range_entry.set(self._last_range)
            self._preview_range()
        self._tabview.set(TAB_SCANNER)
        when = str(session.get("generated", "")).replace("T", " ")
        self._set_status(tr("Opened {0}: {1} devices").format(Path(path).name, len(devices))
                         + (f" (saved {when})" if when else ""))
        self._update_summary()
        self._refresh_favorites()
        self._refresh_overview()
        return True

    def _report(self) -> None:
        if self._scanning or not self._require_devices():
            return
        path = filedialog.asksaveasfilename(
            parent=self, title=tr("Security report"), defaultextension=".html",
            filetypes=[("HTML", "*.html"), ("PDF", "*.pdf")],
            initialfile=f"network_report_{datetime.now():%Y%m%d_%H%M}",
        )
        if not path:
            return
        from ..analysis.report import build_report

        fmt = "pdf" if path.lower().endswith(".pdf") else "html"
        try:
            written = build_report(self._sorted_devices(), path, fmt=fmt)
        except Exception as exc:  # noqa: BLE001
            logger.exception("report failed")
            messagebox.showerror(APP_NAME, tr("Could not build the report:\n{0}").format(exc), parent=self)
            return
        self._set_status(tr("Report saved to {0}").format(written))
        if messagebox.askyesno(APP_NAME, tr("Report saved to:\n{0}\n\nOpen it now?").format(written),
                               parent=self):
            try:
                os.startfile(str(written))  # noqa: S606
            except (OSError, AttributeError):
                pass

    # ------------------------------------------------------------------ #
    # Changes dialog, names and notes
    # ------------------------------------------------------------------ #
    def _show_changes(self) -> None:
        """Dialog listing what appeared and disappeared since the last scan."""
        self.title(APP_NAME)
        rows: list[tuple[str, str, str, str]] = []
        for ip in sorted(self._new_devices, key=ip_key):
            dev = self._devices.get(ip)
            name = (self._label_for(dev).get("name") or dev.hostname or dev.vendor) if dev else ""
            rows.append(("New", ip, (dev.mac_address if dev else "") or "", name or ""))
        for info in sorted(self._gone, key=lambda i: ip_key(i["ip"])):
            label = self.settings.device_labels.get(info["key"], {}).get("name") or info["name"]
            mac = info["key"] if info["key"] != info["ip"] else ""
            rows.append(("Gone", info["ip"], mac, label))

        window = tk.Toplevel(self)
        window.title(tr("Changes since last scan"))
        window.geometry("560x320")
        window.transient(self)
        frame = ttk.Frame(window, padding=8)
        frame.pack(fill="both", expand=True)
        if not self._devices:
            text = tr("Run a complete scan first. Changes are measured against the previous "
                      "complete scan of the same range.")
        else:
            text = tr("{0} new device(s) and {1} device(s) that no longer answer, compared "
                      "with the previous scan of {2}.").format(
                len(self._new_devices), len(self._gone), self._last_range)
        ttk.Label(frame, text=text, wraplength=530).pack(anchor="w", pady=(0, 6))
        tree = ttk.Treeview(frame, columns=("change", "ip", "mac", "name"), show="headings",
                            height=8)
        for column, heading, width in (("change", "Change", 70), ("ip", "IP", 110),
                                       ("mac", "MAC address", 130), ("name", "Name", 200)):
            tree.heading(column, text=tr(heading), anchor="w")
            tree.column(column, width=width, anchor="w")
        tree.tag_configure("Gone", foreground=theme.PALETTE.danger)
        tree.tag_configure("New", foreground=theme.PALETTE.new)
        for row in rows:
            tree.insert("", "end", values=(tr(row[0]),) + row[1:], tags=(row[0],))
        tree.pack(fill="both", expand=True)
        ttk.Button(frame, text=tr("Close"), command=window.destroy).pack(anchor="e", pady=(8, 0))
        window.bind("<Escape>", lambda _e: window.destroy())
        window.after(50, window.focus_force)
        self._changes_window = window
