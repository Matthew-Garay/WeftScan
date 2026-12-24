"""Where WeftScan keeps its data: ``~/.weftscan``, or next to the exe when portable.

Portable mode: a folder named ``WeftScan-data`` beside ``WeftScan.exe`` (on a
USB stick, say) holds the settings and the scan history, so nothing is written
to the computer it runs on.
"""

from __future__ import annotations

import sys
from pathlib import Path

PORTABLE_FOLDER = "WeftScan-data"
#: Error log in the data folder, attached to bug reports.
LOG_NAME = "weftscan.log"


def data_dir(executable: str | None = None, frozen: bool | None = None) -> Path:
    """The folder for settings and history; the portable one when it exists."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if frozen:
        portable = Path(executable or sys.executable).resolve().parent / PORTABLE_FOLDER
        if portable.is_dir():
            return portable
    return Path.home() / ".weftscan"


def is_portable() -> bool:
    return data_dir() != Path.home() / ".weftscan"
