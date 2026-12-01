"""File logging setup."""

import logging
from pathlib import Path

from speed_tracker.infrastructure.logging_setup import LOG_FILENAME, configure_logging


def test_logs_are_written_to_file(tmp_path: Path) -> None:
    path = configure_logging(tmp_path / "logs")
    assert path == tmp_path / "logs" / LOG_FILENAME
    logging.getLogger("speed_tracker.test").warning("hello log")
    for handler in logging.getLogger("speed_tracker").handlers:
        handler.flush()
    assert "hello log" in path.read_text(encoding="utf-8")
    # Reconfiguring replaces the handler instead of duplicating log lines.
    configure_logging(tmp_path / "logs")
    assert len(logging.getLogger("speed_tracker").handlers) == 1


def test_unusable_log_folder_disables_logging(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert configure_logging(blocker / "logs") is None
