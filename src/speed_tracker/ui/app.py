"""Builds the window and connects it to the backend (composition for the UI)."""

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QMessageBox

from speed_tracker.core.interfaces import ResultRepository, SpeedTestProvider
from speed_tracker.core.test_runner import SpeedTestRunner
from speed_tracker.infrastructure.exporters import CsvExporter, JsonExporter
from speed_tracker.infrastructure.profiles import Profile, ProfileError, backup_profile
from speed_tracker.ui.main_window import MainWindow
from speed_tracker.ui.presenter import SpeedTrackerPresenter
from speed_tracker.ui.worker import QtBackgroundLauncher


def build_main_window(
    repository: ResultRepository, provider: SpeedTestProvider
) -> tuple[MainWindow, SpeedTrackerPresenter, QtBackgroundLauncher]:
    """Create a fully wired, loaded (but not yet shown) main window."""
    window = MainWindow()
    launcher = QtBackgroundLauncher(window)
    presenter = SpeedTrackerPresenter(
        view=window,
        repository=repository,
        runner=SpeedTestRunner(provider, repository),
        launcher=launcher,
        exporters={"csv": CsvExporter(), "json": JsonExporter()},
    )
    window.bind(presenter)
    presenter.load()
    return window, presenter, launcher


def attach_profile_actions(window: MainWindow, profile: Profile) -> None:
    """Add profile-specific actions only to authenticated dashboards."""
    window.setWindowTitle(f"Speed Tracker — {profile.username}")
    menu = window.menuBar().addMenu("Profile")
    menu.addAction("Copy profile…", lambda: _copy_profile(window, profile))
    menu.addAction("Sign out", window.close)


def _copy_profile(window: MainWindow, profile: Profile) -> None:
    filename, _ = QFileDialog.getSaveFileName(
        window,
        "Copy profile and all history",
        str(profile.path.with_name(f"{profile.path.stem}-backup.db")),
        "SQLite database (*.db)",
    )
    if not filename:
        return
    try:
        backup_profile(profile, Path(filename))
    except ProfileError as exc:
        window.show_error(str(exc))
    else:
        QMessageBox.information(
            window,
            "Backup complete",
            "Copy this file to another computer and sign in with the same username and password. "
            "The files do not synchronize automatically.",
        )
