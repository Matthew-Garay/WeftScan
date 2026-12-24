"""Scheduled scans through the Windows Task Scheduler.

The task runs WeftScan's command line (``--save-history --report-dir``), so a
scan happens even with the window closed, lands in the Overview's history and
leaves an HTML report in a folder of the user's choice. The task runs as the
current user without elevation, so discovery uses the ARP cache and pings
(no raw ARP sweep).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from ..core.ping import run_command
from ..core.utils import plan_targets

TASK_NAME = "WeftScan scheduled scan"
FREQUENCIES = ("off", "daily", "weekly")
DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
#: schtasks rejects a /TR longer than this.
MAX_COMMAND = 261


def scan_command(target: str, folder: str, language: str = "en",
                 executable: str | None = None, frozen: bool | None = None) -> str:
    """The command line the task runs, quoted for schtasks /TR."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    executable = executable or sys.executable
    if frozen:
        program = f'"{executable}"'
    else:
        # pythonw: no console window flashes up when the task fires.
        pythonw = Path(executable).with_name("pythonw.exe")
        launcher = Path(__file__).resolve().parents[1] / "launcher.py"
        program = f'"{pythonw if pythonw.exists() else executable}" "{launcher}"'
    args = [program, f'"{target}"' if target else "", "-q", "--save-history", "--lang", language]
    if folder:
        args += ["--report-dir", f'"{folder.rstrip(chr(92))}"']
    return " ".join(arg for arg in args if arg)


def create_command(frequency: str, at: str, command: str, day: str = "MON") -> list[str]:
    """``schtasks`` arguments that create (or replace) the task. Raises ValueError."""
    if frequency not in ("daily", "weekly"):
        raise ValueError(f"unknown frequency {frequency!r}")
    match = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", at.strip())
    if not match:
        raise ValueError("Time must be HH:MM, for example 08:30")
    if len(command) > MAX_COMMAND:
        raise ValueError("The program path or report folder is too long for a scheduled task")
    if day not in DAYS:
        raise ValueError(f"unknown day {day!r}")
    schedule = ["/SC", "DAILY"] if frequency == "daily" else ["/SC", "WEEKLY", "/D", day]
    return ["schtasks", "/Create", "/F", "/TN", TASK_NAME, *schedule,
            "/ST", f"{int(match[1]):02d}:{match[2]}", "/TR", command]


def apply(frequency: str, at: str, target: str, folder: str,
          language: str = "en", day: str = "MON") -> tuple[bool, str]:
    """Create, replace or delete the task. ``(ok, message)``; never raises."""
    if frequency == "off":
        # Deleting a task that does not exist is fine: the goal is "no task".
        run_command(["schtasks", "/Delete", "/F", "/TN", TASK_NAME])
        return True, ""
    # The range ends up in a command line: only what the scanner itself accepts.
    if target and (plan_targets(target).is_empty or '"' in target or target.startswith("-")):
        return False, "Invalid range"
    try:
        command = create_command(frequency, at, scan_command(target, folder, language), day)
    except ValueError as exc:
        return False, str(exc)
    code, out, err = run_command(command)
    return code == 0, (out or err).strip()
