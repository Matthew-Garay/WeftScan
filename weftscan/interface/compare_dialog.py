"""View › Compare scans…: pick two saved scans and list what changed."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from ..actions.exporter import load_json
from ..actions.history import compare_scans, scans
from ..i18n import tr
from . import theme
from .widgets import display_name, ip_key, scrolled


class CompareDialog(tk.Toplevel):
    """Two scan pickers and a table of differences, newest scans first."""

    def __init__(self, master, folder: Path):
        super().__init__(master)
        self.title(tr("Compare scans"))
        self.transient(master)
        self.geometry(f"{theme.px(720)}x{theme.px(460)}")
        self.configure(background=theme.PALETTE.paper)
        # (label, path), newest first, so the default pair is "previous vs latest".
        self._scans = [(f"{when:%Y-%m-%d %H:%M}  ·  {session.get('range', '') or '-'}  ·  "
                        + tr("{0} devices").format(len(devices)), path)
                       for when, path, devices, session in reversed(list(scans(folder)))]
        frame = ttk.Frame(self, style="Paper.TFrame", padding=theme.px(14))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(3, weight=1)
        self.rows: list[tuple[str, str, str]] = []
        if len(self._scans) < 2:
            ttk.Label(frame, style="Paper.TLabel", wraplength=theme.px(600), text=tr(
                "Run at least two complete scans to compare them. Every complete scan is "
                "saved to the history automatically.")).grid(row=0, column=0, sticky="w")
            return
        labels = [label for label, _path in self._scans]
        self._older = ttk.Combobox(frame, values=labels, state="readonly")
        self._newer = ttk.Combobox(frame, values=labels, state="readonly")
        self._older.set(labels[1])
        self._newer.set(labels[0])
        for row, (caption, box) in enumerate(((tr("Earlier scan"), self._older),
                                              (tr("Later scan"), self._newer))):
            ttk.Label(frame, text=caption, style="Paper.TLabel").grid(
                row=row, column=0, sticky="w", padx=(0, theme.px(8)), pady=theme.px(2))
            box.grid(row=row, column=1, sticky="ew", pady=theme.px(2))
            box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        self._summary = ttk.Label(frame, style="Secondary.TLabel")
        self._summary.grid(row=2, column=0, columnspan=2, sticky="w", pady=(theme.px(10), theme.px(6)))
        table, self._tree = scrolled(frame, lambda parent: ttk.Treeview(
            parent, columns=("change", "device", "detail"), show="headings",
            style="Results.Treeview"))
        table.grid(row=3, column=0, columnspan=2, sticky="nsew")
        for column, heading, width in (("change", "Change", 130), ("device", "Device", 220),
                                       ("detail", "Detail", 300)):
            self._tree.heading(column, text=tr(heading), anchor="w")
            self._tree.column(column, width=theme.px(width), anchor="w")
        pal = theme.PALETTE
        self._tree.tag_configure("bad", foreground=pal.danger)
        self._tree.tag_configure("good", foreground=pal.ok)
        self.refresh()

    def _path(self, box: ttk.Combobox) -> Path:
        return dict(self._scans)[box.get()]

    def refresh(self) -> None:
        older, _ = load_json(self._path(self._older))
        newer, _ = load_json(self._path(self._newer))
        diff = compare_scans(older, newer)
        names = {d.ip_address: f"{display_name(d)} ({d.ip_address})" for d in older + newer}
        self.rows = (
            [(tr("New"), names[d.ip_address], "", "bad") for d in diff.new]
            + [(tr("Gone"), names[d.ip_address], "", "") for d in diff.gone]
            + [(tr("Ports opened"), names[ip], ", ".join(map(str, ports)), "bad")
               for ip, ports in diff.opened.items()]
            + [(tr("Ports closed"), names[ip], ", ".join(map(str, ports)), "good")
               for ip, ports in diff.closed.items()]
            + [(tr("Risk"), names[ip], f"{before} → {after}", "bad" if after > before else "good")
               for ip, (before, after) in diff.risk.items()])
        self.rows.sort(key=lambda row: (row[0], ip_key(row[1].rsplit("(", 1)[-1].rstrip(")"))))
        self._tree.delete(*self._tree.get_children())
        for change, device, detail, tag in self.rows:
            self._tree.insert("", "end", values=(change, device, detail), tags=(tag,))
        self._summary.configure(text=tr("No differences between these two scans.")
                                if diff.is_empty else tr("{0} changes").format(len(self.rows)))
