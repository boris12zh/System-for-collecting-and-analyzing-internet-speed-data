"""Main window: widgets and layout only (US05.1, US05.2).

All decisions live in ``SpeedTrackerPresenter``; this class just displays what
the presenter tells it and forwards button clicks to it.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtGui import QCloseEvent, QFont, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from speed_tracker.core.models import MetricSummary, SpeedTestResult, StatisticsSummary
from speed_tracker.ui.presenter import PERIODS, format_number, format_timestamp

if TYPE_CHECKING:
    from speed_tracker.ui.presenter import SpeedTrackerPresenter

EMPTY = "—"
ICON_PATH = Path(__file__).with_name("icon.ico")
HISTORY_COLUMNS = ("Date & time", "Download (Mbps)", "Upload (Mbps)", "Ping (ms)", "Server")
STATISTIC_COLUMNS = ("Min", "Max", "Mean", "Median", "Std dev")
STATISTIC_ROWS = ("Download (Mbps)", "Upload (Mbps)", "Ping (ms)")
NUMBER_ALIGNMENT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter

STYLE = """
QFrame#metricCard { background: palette(base); border: 1px solid palette(mid);
                    border-radius: 8px; }
QLabel#metricValue { font-size: 30px; font-weight: 600; }
QLabel#metricTitle, QLabel#metricUnit { color: palette(placeholder-text); }
QFrame#errorBanner { background: #fdecea; border: 1px solid #f5c2c0; border-radius: 6px; }
QFrame#errorBanner QLabel { color: #8a1f17; }
QPushButton#startButton { font-size: 15px; font-weight: 600; padding: 10px 22px; }
"""


class MetricCard(QFrame):
    """Big number with a title and a unit, e.g. "Download / 94.20 / Mbps"."""

    def __init__(self, title: str, unit: str) -> None:
        super().__init__()
        self.setObjectName("metricCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        heading = QLabel(title)
        heading.setObjectName("metricTitle")
        self.value_label = QLabel(EMPTY)
        self.value_label.setObjectName("metricValue")
        unit_label = QLabel(unit)
        unit_label.setObjectName("metricUnit")
        for label in (heading, self.value_label, unit_label):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label)

    def set_value(self, value: float | None) -> None:
        self.value_label.setText(EMPTY if value is None else format_number(value))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._presenter: SpeedTrackerPresenter | None = None
        self._shown_results: list[SpeedTestResult] = []
        self.setWindowTitle("Speed Tracker")
        if ICON_PATH.exists():  # also bundled next to this module in the .exe build
            self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.resize(1000, 720)
        self.setMinimumSize(760, 560)
        self.setStyleSheet(STYLE)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        layout.addWidget(self._build_error_banner())
        layout.addWidget(self._build_live_panel())
        layout.addLayout(self._build_period_row())
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_history_panel())
        splitter.addWidget(self._build_statistics_panel())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setChildrenCollapsible(False)
        layout.addWidget(splitter, stretch=1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Ready")

    # ----- construction ------------------------------------------------------
    def _build_error_banner(self) -> QFrame:
        self.error_banner = QFrame()
        self.error_banner.setObjectName("errorBanner")
        row = QHBoxLayout(self.error_banner)
        row.setContentsMargins(10, 6, 6, 6)
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.error_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.dismiss_error_button = QToolButton()
        self.dismiss_error_button.setText("✕")
        self.dismiss_error_button.setToolTip("Dismiss")
        self.dismiss_error_button.setAutoRaise(True)
        self.dismiss_error_button.clicked.connect(self.clear_error)
        row.addWidget(self.error_label, stretch=1)
        row.addWidget(self.dismiss_error_button)
        self.error_banner.hide()
        return self.error_banner

    def _build_live_panel(self) -> QGroupBox:
        box = QGroupBox("Live speed test")
        row = QHBoxLayout(box)
        self.download_card = MetricCard("Download", "Mbps")
        self.upload_card = MetricCard("Upload", "Mbps")
        self.ping_card = MetricCard("Ping", "ms")
        for card in (self.download_card, self.upload_card, self.ping_card):
            row.addWidget(card)

        controls = QVBoxLayout()
        self.start_button = QPushButton("Start speed test")
        self.start_button.setObjectName("startButton")
        self.start_button.setEnabled(False)  # enabled by bind()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # indeterminate "busy" animation
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.hide()
        self.status_label = QLabel("Press start to measure your connection.")
        self.status_label.setWordWrap(True)
        self.measured_label = QLabel()
        self.measured_label.setWordWrap(True)
        small = QFont()
        small.setPointSizeF(max(small.pointSizeF() - 1, 7))
        self.measured_label.setFont(small)
        controls.addWidget(self.start_button)
        controls.addWidget(self.progress_bar)
        controls.addWidget(self.status_label)
        controls.addWidget(self.measured_label)
        controls.addStretch()
        holder = QWidget()
        holder.setLayout(controls)
        holder.setFixedWidth(230)
        row.addWidget(holder)
        return box

    def _build_period_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(QLabel("Show:"))
        self.period_combo = QComboBox()
        for label, days in PERIODS.items():
            self.period_combo.addItem(label, days)
        row.addWidget(self.period_combo)
        self.group_by_day = QCheckBox("Group history by day")
        self.group_by_day.toggled.connect(lambda _: self.show_history(self._shown_results))
        row.addWidget(self.group_by_day)
        row.addStretch()
        return row

    def _build_history_panel(self) -> QGroupBox:
        box = QGroupBox("History")
        layout = QVBoxLayout(box)
        self.history_table = QTableWidget(0, len(HISTORY_COLUMNS))
        self.history_table.setHorizontalHeaderLabels(HISTORY_COLUMNS)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.history_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.history_table.setAlternatingRowColors(True)
        header = self.history_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        self.history_empty_label = QLabel("No speed tests yet. Run your first test above.")
        self.history_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        buttons = QHBoxLayout()
        self.export_csv_button = QPushButton("Export CSV…")
        self.export_json_button = QPushButton("Export JSON…")
        buttons.addStretch()
        buttons.addWidget(self.export_csv_button)
        buttons.addWidget(self.export_json_button)

        layout.addWidget(self.history_table)
        layout.addWidget(self.history_empty_label)
        layout.addLayout(buttons)
        return box

    def _build_statistics_panel(self) -> QGroupBox:
        box = QGroupBox("Statistics")
        layout = QVBoxLayout(box)
        self.statistics_count_label = QLabel()
        self.statistics_count_label.setWordWrap(True)
        self.statistics_table = QTableWidget(len(STATISTIC_ROWS), len(STATISTIC_COLUMNS))
        self.statistics_table.setHorizontalHeaderLabels(STATISTIC_COLUMNS)
        self.statistics_table.setVerticalHeaderLabels(STATISTIC_ROWS)
        self.statistics_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.statistics_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.statistics_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.statistics_table.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.statistics_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.statistics_table.setSizeAdjustPolicy(
            QAbstractItemView.SizeAdjustPolicy.AdjustToContents
        )
        self.statistics_table.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum
        )
        layout.addWidget(self.statistics_count_label)
        layout.addWidget(self.statistics_table)
        layout.addStretch()
        return box

    # ----- wiring ------------------------------------------------------------
    def bind(self, presenter: "SpeedTrackerPresenter") -> None:
        self._presenter = presenter
        self.start_button.clicked.connect(presenter.start_test)
        self.period_combo.currentIndexChanged.connect(
            lambda _index: presenter.set_period(self.period_combo.currentData())
        )
        self.export_csv_button.clicked.connect(lambda: self._export("csv"))
        self.export_json_button.clicked.connect(lambda: self._export("json"))
        self.start_button.setEnabled(True)

    def ask_save_path(self, export_format: str, suggested_name: str) -> Path | None:
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        path, _ = QFileDialog.getSaveFileName(
            self,
            f"Export history as {export_format.upper()}",
            str(Path(documents) / suggested_name),
            f"{export_format.upper()} files (*.{export_format})",
        )
        if not path:
            return None
        chosen = Path(path)
        if chosen.suffix and chosen.suffix.lower() != f".{export_format}":
            self.show_error(f"Choose a .{export_format} file, not a profile database.")
            return None
        return chosen if chosen.suffix else chosen.with_suffix(f".{export_format}")

    def _export(self, export_format: str) -> None:
        if self._presenter is None:
            return
        destination = self.ask_save_path(
            export_format, self._presenter.suggested_export_name(export_format)
        )
        if destination is not None:
            self._presenter.export(export_format, destination)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt API name)
        if self._presenter is not None and not self._presenter.can_close():
            event.ignore()
            self.show_error(
                "A speed test is still running. Please wait until it finishes, "
                "then close the window."
            )
            return
        event.accept()

    # ----- SpeedTrackerView implementation ----------------------------------
    def set_test_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.start_button.setText("Testing…" if running else "Start speed test")
        self.progress_bar.setVisible(running)
        self.period_combo.setEnabled(not running)

    def show_progress(self, message: str) -> None:
        self.status_label.setText(message)

    def show_live_metric(self, metric: str, value: float) -> None:
        card = {
            "download_mbps": self.download_card,
            "upload_mbps": self.upload_card,
            "ping_ms": self.ping_card,
        }.get(metric)
        if card is not None:
            card.set_value(value)

    def clear_live_metrics(self) -> None:
        for card in (self.download_card, self.upload_card, self.ping_card):
            card.set_value(None)
        self.measured_label.clear()

    def show_latest_result(self, result: SpeedTestResult) -> None:
        self.download_card.set_value(result.download_mbps)
        self.upload_card.set_value(result.upload_mbps)
        self.ping_card.set_value(result.ping_ms)
        server = f"\n{result.server_name}" if result.server_name else ""
        self.measured_label.setText(f"Last test: {format_timestamp(result.measured_at)}{server}")

    def show_history(self, results: Sequence[SpeedTestResult]) -> None:
        table = self.history_table
        self._shown_results = list(results)
        grouped = self.group_by_day.isChecked()
        dates = {result.measured_at.astimezone().date() for result in results}
        table.clearSpans()
        table.clearContents()
        table.setRowCount(len(results) + (len(dates) if grouped else 0))
        row = 0
        previous_day = None
        for result in results:
            day = result.measured_at.astimezone().date()
            if grouped and day != previous_day:
                heading = QTableWidgetItem(day.isoformat())
                font = heading.font()
                font.setBold(True)
                heading.setFont(font)
                table.setItem(row, 0, heading)
                table.setSpan(row, 0, 1, len(HISTORY_COLUMNS))
                row += 1
                previous_day = day
            values = (
                format_timestamp(result.measured_at),
                format_number(result.download_mbps),
                format_number(result.upload_mbps),
                format_number(result.ping_ms),
                result.server_name or "",
            )
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                if 1 <= column <= 3:
                    item.setTextAlignment(NUMBER_ALIGNMENT)
                table.setItem(row, column, item)
            row += 1
        has_rows = bool(results)
        table.setVisible(has_rows)
        self.history_empty_label.setVisible(not has_rows)
        self.export_csv_button.setEnabled(has_rows)
        self.export_json_button.setEnabled(has_rows)

    def show_statistics(self, summary: StatisticsSummary | None) -> None:
        if summary is None:
            self.statistics_count_label.setText("No results in the selected period.")
            metrics: tuple[MetricSummary | None, ...] = (None, None, None)
        else:
            self.statistics_count_label.setText(
                f"{summary.count} test(s) from {format_timestamp(summary.first_measured_at)} "
                f"to {format_timestamp(summary.last_measured_at)}"
            )
            metrics = (summary.download, summary.upload, summary.ping)
        for row, metric in enumerate(metrics):
            values = (
                (None,) * 5
                if metric is None
                else (
                    metric.minimum,
                    metric.maximum,
                    metric.mean,
                    metric.median,
                    metric.standard_deviation,
                )
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(EMPTY if value is None else format_number(value))
                item.setTextAlignment(NUMBER_ALIGNMENT)
                self.statistics_table.setItem(row, column, item)

    def show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_banner.show()

    def clear_error(self) -> None:
        self.error_label.clear()
        self.error_banner.hide()

    def show_info(self, message: str) -> None:
        self.statusBar().showMessage(message, 15_000)
