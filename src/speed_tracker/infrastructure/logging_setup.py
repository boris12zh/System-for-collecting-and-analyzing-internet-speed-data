"""File logging to %LOCALAPPDATA%/SpeedTracker/logs (errors are logged, then shown)."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from speed_tracker.infrastructure.paths import get_log_directory

LOG_FILENAME = "speed_tracker.log"
_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(log_directory: Path | None = None) -> Path | None:
    """Log INFO and above to a rotating file. Returns the file, or None if unavailable.

    Logging must never stop the application, so a folder that cannot be created
    simply disables file logging.
    """
    directory = log_directory if log_directory is not None else get_log_directory()
    path = directory / LOG_FILENAME
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    except OSError:
        return None
    handler.setFormatter(logging.Formatter(_FORMAT))
    root = logging.getLogger("speed_tracker")
    root.setLevel(logging.INFO)
    for old in [h for h in root.handlers if isinstance(h, RotatingFileHandler)]:
        root.removeHandler(old)
        old.close()
    root.addHandler(handler)
    return path
