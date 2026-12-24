"""Application entry point for WeftScan.

Run it as ``python -m weftscan.main`` from the folder above this package,
or as a plain script (``python weftscan/main.py``); both work.
"""

from __future__ import annotations

import sys

# Support "python main.py" as well as "python -m weftscan.main". This has
# to run before the relative import below, otherwise the import sees no parent
# package and the fallback never gets a chance to establish one.
if __package__ in (None, ""):
    import pathlib

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    __package__ = "weftscan"

import logging
from logging.handlers import RotatingFileHandler

from .core.paths import LOG_NAME, data_dir
from .interface.ui import APP_AUTHOR, APP_NAME, launch


def _log_handlers() -> list[logging.Handler]:
    """The console when there is one, plus ``weftscan.log`` in the data folder.

    The log is what *Help › Copy details for a bug report* attaches, so a
    "it does not work" report comes with the error that caused it.
    """
    handlers: list[logging.Handler] = [logging.StreamHandler()] if sys.stderr else []
    try:
        folder = data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(folder / LOG_NAME, maxBytes=500_000,
                                            backupCount=1, encoding="utf-8"))
    except OSError:
        pass                         # a read-only USB stick: run without the file
    return handlers


def main() -> int:
    """Configure logging and run the graphical interface."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        handlers=_log_handlers(),
    )
    sys.excepthook = lambda *exc: logging.getLogger("weftscan").critical(
        "Unhandled error", exc_info=exc)
    logging.getLogger(__name__).debug("Starting %s by %s", APP_NAME, APP_AUTHOR)

    try:
        launch()
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    # The bootstrap above already established the parent package, so this
    # works both as "python -m weftscan.main" and "python main.py".
    sys.exit(main())