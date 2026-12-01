"""Runs speed tests on a QThread so the window never freezes (US05.1).

The job (``SpeedTestRunner.run``) executes in the worker thread. Its progress,
live metrics and final outcome are emitted as Qt signals and delivered to the
callbacks with queued connections, i.e. always on the UI thread.
"""

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, QThread, Signal

from speed_tracker.core.errors import SpeedTrackerError
from speed_tracker.core.interfaces import MetricCallback, ProgressCallback
from speed_tracker.core.models import SpeedTestResult
from speed_tracker.ui.presenter import TestJob

logger = logging.getLogger(__name__)

QUEUED = Qt.ConnectionType.QueuedConnection


class SpeedTestWorker(QThread):
    progress = Signal(str)
    metric = Signal(str, float)
    result_ready = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, job: TestJob, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._job = job

    def run(self) -> None:
        try:
            result = self._job(self.progress.emit, self.metric.emit)
        except SpeedTrackerError as exc:
            logger.warning("Speed test did not complete: %s", exc)
            self.error_occurred.emit(str(exc))
        except Exception as exc:  # A bug must not leave the UI stuck in "running".
            logger.exception("Unexpected error during speed test")
            self.error_occurred.emit(f"Unexpected error: {exc}.")
        else:
            self.result_ready.emit(result)


class QtBackgroundLauncher(QObject):
    """``BackgroundLauncher`` implementation used by the real application."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._workers: set[SpeedTestWorker] = set()

    def launch(
        self,
        job: TestJob,
        on_progress: ProgressCallback,
        on_metric: MetricCallback,
        on_success: Callable[[SpeedTestResult], None],
        on_error: Callable[[str], None],
    ) -> None:
        worker = SpeedTestWorker(job)
        worker.progress.connect(on_progress, QUEUED)
        worker.metric.connect(on_metric, QUEUED)
        worker.result_ready.connect(on_success, QUEUED)
        worker.error_occurred.connect(on_error, QUEUED)
        worker.finished.connect(lambda: self._forget(worker), QUEUED)
        self._workers.add(worker)  # keep a reference until the thread has finished
        worker.start()

    def _forget(self, worker: SpeedTestWorker) -> None:
        self._workers.discard(worker)
        worker.deleteLater()

    @property
    def active_workers(self) -> int:
        return len(self._workers)

    def wait_for_all(self, timeout_ms: int = 60_000) -> bool:
        """Block until every running test thread has stopped (used at shutdown)."""
        return all(worker.wait(timeout_ms) for worker in list(self._workers))
