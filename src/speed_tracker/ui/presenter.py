"""UI logic for the main window (MVP presenter, US05).

This module imports no Qt: it talks to the window only through the
``SpeedTrackerView`` protocol and runs speed tests through a
``BackgroundLauncher``, so every UI decision is unit-testable without a window.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

from speed_tracker.core.errors import SpeedTrackerError
from speed_tracker.core.interfaces import (
    MetricCallback,
    ProgressCallback,
    ResultExporter,
    ResultRepository,
)
from speed_tracker.core.models import SpeedTestResult, StatisticsSummary
from speed_tracker.core.statistics import calculate_statistics
from speed_tracker.core.test_runner import SpeedTestRunner

TestJob = Callable[[ProgressCallback, MetricCallback], SpeedTestResult]

# Label shown in the period selector -> number of days (None = everything).
PERIODS: dict[str, int | None] = {
    "All time": None,
    "Last 24 hours": 1,
    "Last 7 days": 7,
    "Last 30 days": 30,
}


class SpeedTrackerView(Protocol):
    """What the presenter needs from the window."""

    def set_test_running(self, running: bool) -> None: ...
    def show_progress(self, message: str) -> None: ...
    def show_live_metric(self, metric: str, value: float) -> None: ...
    def clear_live_metrics(self) -> None: ...
    def show_latest_result(self, result: SpeedTestResult) -> None: ...
    def show_history(self, results: Sequence[SpeedTestResult]) -> None: ...
    def show_statistics(self, summary: StatisticsSummary | None) -> None: ...
    def show_error(self, message: str) -> None: ...
    def clear_error(self) -> None: ...
    def show_info(self, message: str) -> None: ...


class BackgroundLauncher(Protocol):
    """Runs a speed test job off the UI thread and reports back on the UI thread."""

    def launch(
        self,
        job: TestJob,
        on_progress: ProgressCallback,
        on_metric: MetricCallback,
        on_success: Callable[[SpeedTestResult], None],
        on_error: Callable[[str], None],
    ) -> None: ...


class ImmediateLauncher:
    """Runs the job synchronously. For tests and non-Qt callers only."""

    def launch(
        self,
        job: TestJob,
        on_progress: ProgressCallback,
        on_metric: MetricCallback,
        on_success: Callable[[SpeedTestResult], None],
        on_error: Callable[[str], None],
    ) -> None:
        try:
            result = job(on_progress, on_metric)
        except SpeedTrackerError as exc:
            on_error(str(exc))
        else:
            on_success(result)


def format_timestamp(value: datetime) -> str:
    """Show stored UTC timestamps in the user's local time zone."""
    return value.astimezone().strftime("%Y-%m-%d %H:%M")


def format_number(value: float) -> str:
    return f"{value:.2f}"


class SpeedTrackerPresenter:
    def __init__(
        self,
        view: SpeedTrackerView,
        repository: ResultRepository,
        runner: SpeedTestRunner,
        launcher: BackgroundLauncher,
        exporters: Mapping[str, ResultExporter],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._view = view
        self._repository = repository
        self._runner = runner
        self._launcher = launcher
        self._exporters = dict(exporters)
        self._clock = clock
        self._period_days: int | None = None
        self._results: list[SpeedTestResult] = []
        self._latest: SpeedTestResult | None = None
        self._running = False

    # ----- state -------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def period_days(self) -> int | None:
        return self._period_days

    @property
    def export_formats(self) -> list[str]:
        return sorted(self._exporters)

    def can_close(self) -> bool:
        """Closing during a test would kill the measurement thread mid-way."""
        return not self._running

    # ----- history and statistics -------------------------------------------
    def load(self) -> None:
        """Initial fill of the window: history, statistics and the latest result."""
        self.refresh()
        try:
            everything = self._repository.list_all()
        except SpeedTrackerError:
            return  # refresh() has already shown the error
        if everything:
            self._latest = everything[0]
            self._view.show_latest_result(self._latest)

    def refresh(self) -> None:
        try:
            if self._period_days is None:
                results = self._repository.list_all()
            else:
                start = self._clock() - timedelta(days=self._period_days)
                results = self._repository.list_between(start=start)
        except SpeedTrackerError as exc:
            self._view.show_error(f"Could not load the history. {exc}")
            return
        self._results = results
        self._view.show_history(results)
        self._view.show_statistics(calculate_statistics(results) if results else None)

    def set_period(self, days: int | None) -> None:
        self._period_days = days
        self.refresh()

    # ----- speed test --------------------------------------------------------
    def start_test(self) -> None:
        if self._running:
            return  # a double click must not start two measurements
        self._running = True
        self._view.clear_error()
        self._view.clear_live_metrics()
        self._view.set_test_running(True)
        self._view.show_progress("Starting speed test...")
        self._launcher.launch(
            self._runner.run,
            on_progress=self._view.show_progress,
            on_metric=self._view.show_live_metric,
            on_success=self._on_test_finished,
            on_error=self._on_test_failed,
        )

    def _on_test_finished(self, result: SpeedTestResult) -> None:
        self._running = False
        self._latest = result
        self._view.set_test_running(False)
        self._view.show_latest_result(result)
        self._view.show_progress("Speed test complete")
        self._view.show_info(
            f"Saved: {format_number(result.download_mbps)} Mbps down, "
            f"{format_number(result.upload_mbps)} Mbps up, "
            f"{format_number(result.ping_ms)} ms ping"
        )
        self.refresh()

    def _on_test_failed(self, message: str) -> None:
        self._running = False
        self._view.set_test_running(False)
        self._view.clear_live_metrics()
        if self._latest is not None:
            self._view.show_latest_result(self._latest)
        self._view.show_progress("Speed test failed - nothing was saved")
        self._view.show_error(f"{message} Check your internet connection and try again.")

    # ----- export ------------------------------------------------------------
    def suggested_export_name(self, export_format: str) -> str:
        return f"speed-history_{self._clock().astimezone():%Y-%m-%d}.{export_format}"

    def export(self, export_format: str, destination: Path) -> Path | None:
        """Export the results currently shown (respecting the period filter)."""
        exporter = self._exporters.get(export_format)
        if exporter is None:
            self._view.show_error(f"Unknown export format: {export_format}")
            return None
        if not self._results:
            self._view.show_error("There are no results to export for the selected period.")
            return None
        try:
            path = exporter.export(self._results, destination, calculate_statistics(self._results))
        except SpeedTrackerError as exc:
            self._view.show_error(str(exc))
            return None
        self._view.clear_error()
        self._view.show_info(f"Exported {len(self._results)} result(s) to {path}")
        return path
