from pathlib import Path

from pytestqt.qtbot import QtBot

from speed_tracker.ui.profile_dialog import ProfileDialog


def test_create_then_sign_in(qtbot: QtBot, tmp_path: Path) -> None:
    path = tmp_path / "personal.db"
    dialog = ProfileDialog(path)
    qtbot.addWidget(dialog)
    dialog.username.setText("student")
    dialog.password.setText("safe-password")
    dialog.confirmation.setText("mismatch")
    dialog.create_button.click()
    assert dialog.profile is None
    assert "match" in dialog.message.text()
    dialog.password.setText("safe-password")
    dialog.confirmation.setText("safe-password")
    dialog.create_button.click()
    assert dialog.profile is not None
    assert dialog.password.text() == ""

    second = ProfileDialog(path)
    qtbot.addWidget(second)
    second.username.setText("student")
    second.password.setText("bad-password")
    second.login_button.click()
    assert second.profile is None
    assert "Incorrect" in second.message.text()
    second.password.setText("safe-password")
    second.login_button.click()
    assert second.profile == dialog.profile
