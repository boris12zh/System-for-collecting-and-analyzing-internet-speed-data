"""Presenter logic, tested without Qt through a recording fake view (US06.1)."""

import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from speed_tracker.core.errors import ExportError
from speed_tracker.core.interfaces import MetricCallback, ProgressCallback
from speed_tracker.core.models import SpeedTestResult, StatisticsSummary
from speed_tracker.core.test_runner import SpeedTestRunner
from speed_tracker.infrastructure.database import DatabaseError
from speed_tracker.infrastructure.exporters import CsvExporter, JsonExporter
from speed_tracker.infrastructure.repository import SQLiteResultRepository
from speed_tracker.ui.presenter import (
    PERIODS,
    ImmediateLauncher,
    SpeedTrackerPresenter,
    TestJob,
    format_number,
    format_timestamp,
)
from tests.fakes import BASE_TIME, FakeProvider


class FakeView:
    def __init__(self) -> None:
        self.running_calls: list[bool] = []
        self.progress: list[str] = []
        self.metrics: dict[str, float] = {}
        self.latest: SpeedTestResult | None = None
        self.history: list[SpeedTestResult] = []
        self.summary: StatisticsSummary | None = None
        self.errors: list[str] = []
        self.error_visible = False
        self.info: list[str] = []

    def set_test_running(self, running: bool) -> None:
        self.running_calls.append(running)

    def show_progress(self, message: str) -> None:
        self.progress.append(message)

    def show_live_metric(self, metric: str, value: float) -> None:
        self.metrics[metric] = value

    def clear_live_metrics(self) -> None:
        self.metrics.clear()
        self.latest = None

    def show_latest_result(self, result: SpeedTestResult) -> None:
        self.latest = result

    def show_history(self, results: Sequence[SpeedTestResult]) -> None:
        self.history = list(results)

    def show_statistics(self, summary: StatisticsSummary | None) -> None:
        self.summary = summary

    def show_error(self, message: str) -> None:
        self.errors.append(message)
        self.error_visible = True

    def clear_error(self) -> None:
        self.error_visible = False

    def show_info(self, message: str) -> None:
        self.info.append(message)


class DeferredLauncher:
    """Holds the job so a test can decide when the background work finishes."""

    def __init__(self) -> None:
        self.launches = 0
        self.pending: Callable[[], None] | None = None

    def launch(
        self,
        job: TestJob,
        on_progress: ProgressCallback,
        on_metric: MetricCallback,
        on_success: Callable[[SpeedTestResult], None],
        on_error: Callable[[str], None],
    ) -> None:
        self.launches += 1
        self.pending = lambda: ImmediateLauncher().launch(
            job, on_progress, on_metric, on_success, on_error
        )


NOW = BASE_TIME + timedelta(days=10)


def make_presenter(
    repository: SQLiteResultRepository,
    provider: FakeProvider | None = None,
    launcher: ImmediateLauncher | DeferredLauncher | None = None,
) -> tuple[SpeedTrackerPresenter, FakeView]:
    view = FakeView()
    presenter = SpeedTrackerPresenter(
        view=view,
        repository=repository,
        runner=SpeedTestRunner(provider or FakeProvider(), repository),
        launcher=launcher or ImmediateLauncher(),
        exporters={"csv": CsvExporter(), "json": JsonExporter()},
        clock=lambda: NOW,
    )
    return presenter, view


@pytest.fixture
def seeded(
    repository: SQLiteResultRepository, make_result: Callable[..., SpeedTestResult]
) -> list[SpeedTestResult]:
    """One result 10 days ago and two in the last day (relative to NOW)."""
    return [
        repository.save(make_result(download=50, hours=0)),
        repository.save(make_result(download=100, hours=24 * 10 - 5)),
        repository.save(make_result(download=150, hours=24 * 10 - 1)),
    ]


def test_load_shows_history_statistics_and_latest(
    repository: SQLiteResultRepository, seeded: list[SpeedTestResult]
) -> None:
    presenter, view = make_presenter(repository)
    presenter.load()
    assert view.history == seeded[::-1]
    assert view.summary is not None and view.summary.download.mean == 100
    assert view.latest == seeded[2]
    assert view.errors == []


def test_load_with_empty_database(repository: SQLiteResultRepository) -> None:
    presenter, view = make_presenter(repository)
    presenter.load()
    assert view.history == []
    assert view.summary is None
    assert view.latest is None


def test_successful_test_updates_everything(
    repository: SQLiteResultRepository, make_result: Callable[..., SpeedTestResult]
) -> None:
    provider = FakeProvider(make_result(download=88.5, upload=22.0, ping=9.0))
    presenter, view = make_presenter(repository, provider)
    presenter.load()

    presenter.start_test()

    assert view.running_calls == [True, False]
    assert view.metrics == {"ping_ms": 9.0, "download_mbps": 88.5, "upload_mbps": 22.0}
    assert view.progress[0] == "Starting speed test..."
    assert "fake measurement" in view.progress
    assert view.progress[-1] == "Speed test complete"
    assert view.latest is not None and view.latest.id == 1
    assert [r.id for r in view.history] == [1]
    assert view.summary is not None and view.summary.count == 1
    assert view.info == ["Saved: 88.50 Mbps down, 22.00 Mbps up, 9.00 ms ping"]
    assert not presenter.is_running


def test_failed_test_shows_error_and_keeps_previous_result(
    repository: SQLiteResultRepository, seeded: list[SpeedTestResult]
) -> None:
    presenter, view = make_presenter(repository, FakeProvider(error="Speed test failed: offline."))
    presenter.load()
    presenter.start_test()

    assert view.running_calls == [True, False]
    assert view.error_visible
    assert view.errors[-1].startswith("Speed test failed: offline.")
    assert "Check your internet connection" in view.errors[-1]
    assert view.progress[-1] == "Speed test failed - nothing was saved"
    assert view.latest == seeded[2]  # previous result shown again
    assert repository.count() == 3
    assert not presenter.is_running


def test_new_test_clears_old_error(repository: SQLiteResultRepository) -> None:
    presenter, view = make_presenter(repository, FakeProvider(error="boom"))
    presenter.start_test()
    assert view.error_visible
    presenter._runner = SpeedTestRunner(FakeProvider(SpeedTestResult(1, 1, 1)), repository)
    presenter.start_test()
    assert not view.error_visible


def test_second_start_while_running_is_ignored(
    repository: SQLiteResultRepository, make_result: Callable[..., SpeedTestResult]
) -> None:
    launcher = DeferredLauncher()
    presenter, view = make_presenter(repository, FakeProvider(make_result()), launcher)
    presenter.start_test()
    presenter.start_test()  # double click

    assert launcher.launches == 1
    assert presenter.is_running
    assert not presenter.can_close()
    assert launcher.pending is not None
    launcher.pending()  # the background work finishes
    assert presenter.can_close()
    assert repository.count() == 1


@pytest.mark.parametrize(
    ("label", "expected_downloads"),
    [
        ("All time", [150, 100, 50]),
        ("Last 24 hours", [150, 100]),
        ("Last 7 days", [150, 100]),
    ],
)
def test_period_filter(
    repository: SQLiteResultRepository,
    seeded: list[SpeedTestResult],
    label: str,
    expected_downloads: list[float],
) -> None:
    presenter, view = make_presenter(repository)
    presenter.set_period(PERIODS[label])
    assert presenter.period_days == PERIODS[label]
    assert [r.download_mbps for r in view.history] == expected_downloads
    assert view.summary is not None and view.summary.count == len(expected_downloads)


def test_period_without_results_shows_empty_statistics(
    repository: SQLiteResultRepository, make_result: Callable[..., SpeedTestResult]
) -> None:
    repository.save(make_result(hours=0))  # 10 days before NOW
    presenter, view = make_presenter(repository)
    presenter.set_period(1)
    assert view.history == []
    assert view.summary is None


def test_database_failure_is_shown(
    repository: SQLiteResultRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> list[SpeedTestResult]:
        raise DatabaseError("Could not load speed test history: disk I/O error")

    monkeypatch.setattr(repository, "list_all", broken)
    presenter, view = make_presenter(repository)
    presenter.load()
    assert view.errors == [
        "Could not load the history. Could not load speed test history: disk I/O error"
    ]
    assert view.latest is None


@pytest.mark.parametrize("export_format", ["csv", "json"])
def test_export_current_period(
    repository: SQLiteResultRepository,
    seeded: list[SpeedTestResult],
    tmp_path: Path,
    export_format: str,
) -> None:
    presenter, view = make_presenter(repository)
    presenter.set_period(1)
    target = tmp_path / f"out.{export_format}"

    assert presenter.export(export_format, target) == target

    text = target.read_text(encoding="utf-8-sig")
    if export_format == "csv":
        assert len(text.splitlines()) == 1 + 2  # header + only the filtered results
    else:
        assert json.loads(text)["count"] == 2
    assert view.info == [f"Exported 2 result(s) to {target}"]
    assert presenter.export_formats == ["csv", "json"]


def test_export_without_results(repository: SQLiteResultRepository, tmp_path: Path) -> None:
    presenter, view = make_presenter(repository)
    presenter.load()
    assert presenter.export("csv", tmp_path / "x.csv") is None
    assert "no results to export" in view.errors[-1]
    assert not (tmp_path / "x.csv").exists()


def test_export_unknown_format(
    repository: SQLiteResultRepository, seeded: list[SpeedTestResult], tmp_path: Path
) -> None:
    presenter, view = make_presenter(repository)
    presenter.load()
    assert presenter.export("xml", tmp_path / "x.xml") is None
    assert view.errors[-1] == "Unknown export format: xml"


def test_export_failure_is_shown(
    repository: SQLiteResultRepository,
    seeded: list[SpeedTestResult],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_: object) -> Path:
        raise ExportError("Could not export to X: disk full")

    monkeypatch.setattr(CsvExporter, "export", fail)
    presenter, view = make_presenter(repository)
    presenter.load()
    assert presenter.export("csv", tmp_path / "x.csv") is None
    assert view.errors[-1] == "Could not export to X: disk full"


def test_suggested_export_name(repository: SQLiteResultRepository) -> None:
    presenter, _ = make_presenter(repository)
    expected_day = NOW.astimezone().strftime("%Y-%m-%d")
    assert presenter.suggested_export_name("json") == f"speed-history_{expected_day}.json"


def test_formatting_helpers() -> None:
    moment = datetime(2026, 11, 5, 10, 30, tzinfo=UTC)
    assert format_timestamp(moment) == moment.astimezone().strftime("%Y-%m-%d %H:%M")
    plus_two = datetime(2026, 11, 5, 12, 30, tzinfo=timezone(timedelta(hours=2)))
    assert format_timestamp(plus_two) == format_timestamp(moment)  # same instant
    assert format_number(95.456) == "95.46"
