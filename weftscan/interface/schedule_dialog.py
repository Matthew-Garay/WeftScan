"""Settings › Scheduled scans…: a daily or weekly scan through the Task Scheduler."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from ..actions import schedule
from ..core.models import APP_NAME
from ..i18n import tr
from . import theme
from .settings import Settings

CHOICES = (("off", "Off"), ("daily", "Every day"), ("weekly", "Every week"))
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class ScheduleDialog(tk.Toplevel):
    def __init__(self, master, settings: Settings, current_range: str,
                 on_saved: Callable[[str], None]):
        super().__init__(master)
        self.title(tr("Scheduled scans"))
        self.transient(master)
        self.resizable(False, False)
        self.configure(background=theme.PALETTE.paper)
        self._settings, self._on_saved = settings, on_saved
        frame = ttk.Frame(self, style="Paper.TFrame", padding=theme.px(16))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        self._labels = {code: tr(label) for code, label in CHOICES}
        self.frequency = ttk.Combobox(frame, values=list(self._labels.values()),
                                      state="readonly", width=28)
        self.frequency.set(self._labels.get(settings.schedule, self._labels["off"]))
        self.frequency.bind("<<ComboboxSelected>>", lambda _e: self._sync_day())
        self._days = dict(zip(schedule.DAYS, (tr(name) for name in DAY_NAMES)))
        self.day = ttk.Combobox(frame, values=list(self._days.values()), state="readonly", width=14)
        self.day.set(self._days.get(settings.schedule_day, self._days["MON"]))
        self.time = ttk.Entry(frame, width=8)
        self.time.insert(0, settings.schedule_time)
        self.range = ttk.Entry(frame, width=30)
        self.range.insert(0, settings.schedule_range or current_range)
        folder_row = ttk.Frame(frame, style="Paper.TFrame")
        self.folder = ttk.Entry(folder_row, width=34)
        self.folder.insert(0, settings.schedule_folder)
        self.folder.pack(side="left", fill="x", expand=True)
        ttk.Button(folder_row, text=tr("Browse…"), command=self._browse).pack(
            side="left", padx=(theme.px(6), 0))

        for row, (caption, widget) in enumerate((
                (tr("Scan"), self.frequency), (tr("Day"), self.day), (tr("At (HH:MM)"), self.time),
                (tr("Range"), self.range), (tr("HTML report folder"), folder_row))):
            ttk.Label(frame, text=caption, style="Paper.TLabel").grid(
                row=row, column=0, sticky="w", padx=(0, theme.px(10)), pady=theme.px(3))
            widget.grid(row=row, column=1, sticky="w" if widget in (self.time, self.day) else "ew",
                        pady=theme.px(3))
        ttk.Label(frame, style="PaperMuted.TLabel", wraplength=theme.px(420), justify="left",
                  text=tr("Windows runs the scan even when WeftScan is closed. Each scan is "
                          "added to the history, so it shows in {0} and {1}. Leave the folder "
                          "empty to skip the report; leave the range empty to scan the "
                          "network you are on at the time.").format(
                              tr("Overview"), tr("Compare scans"))).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(theme.px(10), theme.px(12)))
        buttons = ttk.Frame(frame, style="Paper.TFrame")
        buttons.grid(row=6, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text=tr("Save"), style="Accent.TButton", command=self.save).pack(
            side="left")
        ttk.Button(buttons, text=tr("Cancel"), command=self.destroy).pack(
            side="left", padx=(theme.px(6), 0))
        self.bind("<Escape>", lambda _e: self.destroy())
        self._sync_day()

    def _sync_day(self) -> None:
        """The day only matters for a weekly scan."""
        self.day.configure(state="readonly" if self._frequency() == "weekly" else "disabled")

    def _browse(self) -> None:
        folder = filedialog.askdirectory(parent=self, initialdir=self.folder.get() or None)
        if folder:
            self.folder.delete(0, "end")
            self.folder.insert(0, folder.replace("/", "\\"))

    def _frequency(self) -> str:
        chosen = self.frequency.get()
        return next(code for code, label in self._labels.items() if label == chosen)

    def save(self) -> None:
        frequency = self._frequency()
        target, folder, at = self.range.get().strip(), self.folder.get().strip(), self.time.get()
        day = next(code for code, name in self._days.items() if name == self.day.get())
        ok, message = schedule.apply(frequency, at, target, folder, self._settings.language, day)
        if not ok:
            messagebox.showerror(APP_NAME, tr(message) or tr("Could not create the task."),
                                 parent=self)
            return
        settings = self._settings
        settings.schedule, settings.schedule_time = frequency, at.strip()
        settings.schedule_range, settings.schedule_folder = target, folder
        settings.schedule_day = day
        when = self.day.get() if frequency == "weekly" else self._labels[frequency].lower()
        self._on_saved(tr("Scheduled scans turned off.") if frequency == "off"
                       else tr("Scheduled scan saved: {0} at {1}.").format(
                           when, settings.schedule_time))
        self.destroy()
