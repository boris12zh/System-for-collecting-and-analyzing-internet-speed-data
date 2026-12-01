"""Builds the window and connects it to the backend (composition for the UI)."""

from speed_tracker.core.interfaces import ResultRepository, SpeedTestProvider
from speed_tracker.core.test_runner import SpeedTestRunner
from speed_tracker.infrastructure.exporters import CsvExporter, JsonExporter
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
