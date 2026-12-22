"""Starting the window through the real entry point (python -m speed_tracker)."""

import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox
from pytestqt.qtbot import QtBot

import speed_tracker.__main__ as entry
from speed_tracker.infrastructure.profiles import Profile, register_profile
from speed_tracker.ui.profile_dialog import ProfileDialog
from tests.fakes import FakeProvider


@pytest.fixture(autouse=True)
def no_real_logs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(entry, "configure_logging", lambda: tmp_path / "test.log")


def test_window_starts_and_exits(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, db_path: Path
) -> None:
    profile = register_profile(db_path, "tester", "test-password")

    def fake_login(self: ProfileDialog) -> int:
        self.profile = profile
        return 1

    monkeypatch.setattr(ProfileDialog, "exec", fake_login)
    shown: list[str] = []

    def fake_exec(self: QApplication) -> int:  # instead of blocking in the event loop
        shown.extend(w.windowTitle() for w in QApplication.topLevelWidgets() if w.isVisible())
        return 0

    monkeypatch.setattr(QApplication, "exec", fake_exec)
    assert entry.main(["--db", str(db_path)], provider=FakeProvider()) == 0
    assert "Speed Tracker — tester" in shown
    assert db_path.exists()
    for widget in QApplication.topLevelWidgets():
        widget.close()


def test_database_problem_shows_message_box(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    messages: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _p, _t, text: messages.append(text))
    blocker = tmp_path / "file"
    blocker.write_text("x")

    def fake_login(self: ProfileDialog) -> int:
        self.profile = Profile("tester", blocker / "db.sqlite3")
        return 1

    monkeypatch.setattr(ProfileDialog, "exec", fake_login)
    assert entry.main(["--db", str(blocker / "db.sqlite3")], provider=FakeProvider()) == 1
    assert messages and messages[0].startswith("Speed Tracker cannot start.")


def test_missing_pyside_gives_install_hint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(sys.modules, "PySide6.QtWidgets", None)
    assert entry.main([]) == 1
    assert "requires PySide6" in capsys.readouterr().err
