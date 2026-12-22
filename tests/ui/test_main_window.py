"""Main window behavior with a real QThread worker and a fake provider (US06.1).

Covers button states during a test, live value updates, responsiveness (the
event loop keeps running while a test is in progress), error messages,
the period filter, export and closing during a test.
"""

import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog
from pytestqt.qtbot import QtBot

from speed_tracker.core.errors import SpeedTestError
from speed_tracker.core.interfaces import MetricCallback, ProgressCallback
from speed_tracker.core.models import SpeedTestResult
from speed_tracker.infrastructure.repository import SQLiteResultRepository
from speed_tracker.ui.app import build_main_window
from speed_tracker.ui.main_window import EMPTY, MainWindow
from speed_tracker.ui.presenter import SpeedTrackerPresenter
from speed_tracker.ui.worker import QtBackgroundLauncher
from tests.fakes import FakeProvider

TIMEOUT_MS = 5000


class BlockingProvider:
    """Publishes the ping, then waits until the test releases it (simulates a slow test)."""

    def __init__(self, result: SpeedTestResult, fail_with: str | None = None) -> None:
        self.result = result
        self.fail_with = fail_with
        self.release = threading.Event()
        self.started = threading.Event()

    def run_test(
        self,
        on_progress: ProgressCallback | None = None,
        on_metric: MetricCallback | None = None,
    ) -> SpeedTestResult:
        assert on_progress is not None and on_metric is not None
        on_progress("Measuring download speed")
        on_metric("ping_ms", self.result.ping_ms)
        self.started.set()
        if not self.release.wait(TIMEOUT_MS / 1000):
            raise SpeedTestError("test was never released")
        if self.fail_with is not None:
            raise SpeedTestError(self.fail_with)
        on_metric("download_mbps", self.result.download_mbps)
        on_metric("upload_mbps", self.result.upload_mbps)
        return self.result


Built = tuple[MainWindow, SpeedTrackerPresenter, QtBackgroundLauncher]


@pytest.fixture
def build(qtbot: QtBot, repository: SQLiteResultRepository) -> Iterator[Callable[..., Built]]:
    launchers: list[QtBackgroundLauncher] = []

    def factory(provider: object) -> Built:
        window, presenter, launcher = build_main_window(repository, provider)  # type: ignore[arg-type]
        qtbot.addWidget(window)
        window.show()
        launchers.append(launcher)
        return window, presenter, launcher

    yield factory
    for launcher in launchers:  # never leave a thread running after a test
        launcher.wait_for_all(TIMEOUT_MS)


def wait_idle(
    qtbot: QtBot, presenter: SpeedTrackerPresenter, launcher: QtBackgroundLauncher
) -> None:
    qtbot.waitUntil(
        lambda: not presenter.is_running and launcher.active_workers == 0, timeout=TIMEOUT_MS
    )


def test_empty_database_state(build: Callable[..., Built]) -> None:
    window, _, _ = build(FakeProvider())
    assert window.start_button.isEnabled()
    assert window.history_table.isHidden()
    assert window.history_empty_label.isVisible()
    assert not window.export_csv_button.isEnabled()
    assert not window.export_json_button.isEnabled()
    assert window.download_card.value_label.text() == EMPTY
    assert window.statistics_count_label.text() == "No results in the selected period."
    assert window.statistics_table.item(0, 0).text() == EMPTY
    assert window.error_banner.isHidden()


def test_existing_history_is_displayed(
    build: Callable[..., Built],
    repository: SQLiteResultRepository,
    make_result: Callable[..., SpeedTestResult],
) -> None:
    repository.save(make_result(download=80, server_name="ISP - Sofia"))
    repository.save(make_result(download=120, hours=1))
    window, _, _ = build(FakeProvider())

    assert window.history_table.rowCount() == 2
    assert window.history_table.item(0, 1).text() == "120.00"  # newest first
    assert window.history_table.item(1, 4).text() == "ISP - Sofia"
    assert window.download_card.value_label.text() == "120.00"
    assert window.statistics_table.item(0, 2).text() == "100.00"  # download mean
    assert window.statistics_count_label.text().startswith("2 test(s)")
    assert window.export_csv_button.isEnabled()


def test_running_test_updates_live_and_stays_responsive(
    qtbot: QtBot, build: Callable[..., Built], make_result: Callable[..., SpeedTestResult]
) -> None:
    provider = BlockingProvider(make_result(download=94.2, upload=38.1, ping=11.5))
    window, presenter, launcher = build(provider)

    qtbot.mouseClick(window.start_button, Qt.MouseButton.LeftButton)

    # Button states while the test runs
    assert not window.start_button.isEnabled()
    assert window.start_button.text() == "Testing…"
    assert window.progress_bar.isVisible()
    assert not window.period_combo.isEnabled()
    assert window.download_card.value_label.text() == EMPTY

    # Live values arrive while the worker is still busy
    qtbot.waitUntil(lambda: window.ping_card.value_label.text() == "11.50", timeout=TIMEOUT_MS)
    assert window.status_label.text() == "Measuring download speed"
    assert provider.started.is_set() and not provider.release.is_set()

    # Responsiveness: the UI event loop keeps processing events during the test
    ticks: list[int] = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(10)
    qtbot.waitUntil(lambda: len(ticks) >= 5, timeout=TIMEOUT_MS)
    timer.stop()
    assert presenter.is_running

    provider.release.set()
    wait_idle(qtbot, presenter, launcher)

    assert window.start_button.isEnabled()
    assert window.start_button.text() == "Start speed test"
    assert window.progress_bar.isHidden()
    assert window.download_card.value_label.text() == "94.20"
    assert window.upload_card.value_label.text() == "38.10"
    assert window.history_table.rowCount() == 1
    assert window.status_label.text() == "Speed test complete"
    assert window.measured_label.text().startswith("Last test: ")
    qtbot.waitUntil(lambda: window.measured_label.height() > 0, timeout=TIMEOUT_MS)
    assert "Saved: 94.20 Mbps down" in window.statusBar().currentMessage()


def test_view_updates_happen_on_the_ui_thread(
    qtbot: QtBot,
    build: Callable[..., Built],
    make_result: Callable[..., SpeedTestResult],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window, presenter, launcher = build(FakeProvider(make_result()))
    threads: list[bool] = []
    original = window.show_progress

    def recording(message: str) -> None:
        threads.append(QThread.currentThread() is QApplication.instance().thread())  # type: ignore[union-attr]
        original(message)

    monkeypatch.setattr(window, "show_progress", recording)
    window.start_button.click()
    wait_idle(qtbot, presenter, launcher)
    assert threads and all(threads)


def test_failed_test_shows_error_banner(
    qtbot: QtBot,
    build: Callable[..., Built],
    repository: SQLiteResultRepository,
) -> None:
    window, presenter, launcher = build(FakeProvider(error="Speed test failed: no internet."))
    window.start_button.click()
    wait_idle(qtbot, presenter, launcher)

    assert window.error_banner.isVisible()
    assert window.error_label.text().startswith("Speed test failed: no internet.")
    assert window.start_button.isEnabled()
    assert window.status_label.text() == "Speed test failed - nothing was saved"
    assert repository.count() == 0

    window.dismiss_error_button.click()
    assert window.error_banner.isHidden()


def test_unexpected_exception_does_not_freeze_the_ui(
    qtbot: QtBot, build: Callable[..., Built]
) -> None:
    class BuggyProvider:
        def run_test(self, *_: object) -> SpeedTestResult:
            raise ZeroDivisionError("division by zero")

    window, presenter, launcher = build(BuggyProvider())
    window.start_button.click()
    wait_idle(qtbot, presenter, launcher)
    assert window.start_button.isEnabled()
    assert "Unexpected error: division by zero." in window.error_label.text()


def test_close_is_refused_while_testing(
    qtbot: QtBot, build: Callable[..., Built], make_result: Callable[..., SpeedTestResult]
) -> None:
    provider = BlockingProvider(make_result())
    window, presenter, launcher = build(provider)
    window.start_button.click()
    qtbot.waitUntil(provider.started.is_set, timeout=TIMEOUT_MS)

    assert window.close() is False
    assert window.isVisible()
    assert "still running" in window.error_label.text()

    provider.release.set()
    wait_idle(qtbot, presenter, launcher)
    assert window.close() is True


def test_period_filter_changes_table_and_statistics(
    build: Callable[..., Built], repository: SQLiteResultRepository
) -> None:
    now = datetime.now(UTC)
    repository.save(SpeedTestResult(10, 1, 1, measured_at=now - timedelta(days=20)))
    repository.save(SpeedTestResult(30, 1, 1, measured_at=now - timedelta(hours=2)))
    window, _, _ = build(FakeProvider())
    assert window.history_table.rowCount() == 2

    window.period_combo.setCurrentText("Last 7 days")
    assert window.history_table.rowCount() == 1
    assert window.statistics_table.item(0, 2).text() == "30.00"

    window.period_combo.setCurrentText("Last 24 hours")
    assert window.history_table.rowCount() == 1

    window.period_combo.setCurrentText("All time")
    assert window.history_table.rowCount() == 2


@pytest.mark.parametrize(
    ("export_format", "chosen_name", "expected_name"),
    [("csv", "history.csv", "history.csv"), ("json", "history", "history.json")],
)
def test_export_buttons(
    build: Callable[..., Built],
    repository: SQLiteResultRepository,
    make_result: Callable[..., SpeedTestResult],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    export_format: str,
    chosen_name: str,
    expected_name: str,
) -> None:
    repository.save(make_result())
    window, _, _ = build(FakeProvider())
    suggestions: list[str] = []

    def fake_dialog(_parent: object, _title: str, suggested: str, _filter: str) -> tuple[str, str]:
        suggestions.append(Path(suggested).name)
        return str(tmp_path / chosen_name), ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", fake_dialog)
    button = window.export_csv_button if export_format == "csv" else window.export_json_button
    button.click()

    assert suggestions[0].startswith("speed-history_") and suggestions[0].endswith(export_format)
    assert (tmp_path / expected_name).exists()
    assert window.statusBar().currentMessage() == (
        f"Exported 1 result(s) to {tmp_path / expected_name}"
    )


def test_cancelled_export_writes_nothing(
    build: Callable[..., Built],
    repository: SQLiteResultRepository,
    make_result: Callable[..., SpeedTestResult],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    repository.save(make_result())
    window, _, _ = build(FakeProvider())
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: ("", ""))
    window.export_csv_button.click()
    assert list(tmp_path.glob("*.csv")) == []
    assert window.error_banner.isHidden()


def test_window_fits_small_screens(build: Callable[..., Built]) -> None:
    window, _, _ = build(FakeProvider())
    window.resize(760, 560)  # the declared minimum size
    assert window.width() >= 760 and window.height() >= 560
    assert window.minimumSizeHint().width() <= 760


def test_group_by_day_keeps_statistics(
    build: Callable[..., Built], repository: SQLiteResultRepository
) -> None:
    first_day = datetime(2026, 1, 1, 12, tzinfo=UTC)
    second_day = first_day + timedelta(days=2)
    repository.save(SpeedTestResult(80, 20, 12, measured_at=first_day))
    repository.save(SpeedTestResult(120, 25, 16, measured_at=second_day))
    window, _, _ = build(FakeProvider())
    original = window.statistics_table.item(0, 2).text()
    window.group_by_day.setChecked(True)
    assert window.history_table.rowCount() == 4
    assert window.history_table.item(0, 0).text() == second_day.astimezone().date().isoformat()
    assert window.history_table.item(1, 1).text() == "120.00"
    assert window.statistics_table.item(0, 2).text() == original
    window.group_by_day.setChecked(False)
    assert window.history_table.rowCount() == 2
