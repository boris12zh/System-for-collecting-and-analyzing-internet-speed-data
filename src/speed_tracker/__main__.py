"""Application composition root and command-line interface.

Commands (all work without PySide6; --db and --username identify the profile):

    register [--adopt]             create a profile or protect legacy history
    backup OUTPUT                 copy the complete profile

    init-db                       create or upgrade the SQLite database
    run                           perform one real speed test and save it
    list                          print the stored history, newest first
    stats [--days N]              print min/max/mean/median/stdev
    export {csv,json} OUTPUT      export history (JSON includes statistics)
           [--days N]

With no command, the PySide6 window is opened (``--db`` works there too).
"""

import argparse
import io
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from getpass import getpass
from pathlib import Path

from speed_tracker import __version__
from speed_tracker.core.errors import SpeedTrackerError
from speed_tracker.core.interfaces import ResultExporter, ResultRepository, SpeedTestProvider
from speed_tracker.core.models import MetricSummary, SpeedTestResult
from speed_tracker.core.statistics import calculate_statistics
from speed_tracker.core.test_runner import SpeedTestRunner
from speed_tracker.infrastructure.database import initialize_database
from speed_tracker.infrastructure.exporters import CsvExporter, JsonExporter
from speed_tracker.infrastructure.logging_setup import configure_logging
from speed_tracker.infrastructure.paths import get_default_profile_path
from speed_tracker.infrastructure.profiles import backup_profile, register_profile, sign_in
from speed_tracker.infrastructure.repository import SQLiteResultRepository
from speed_tracker.infrastructure.speedtest_provider import SpeedtestCliProvider

EXPORTERS: dict[str, type[ResultExporter]] = {"csv": CsvExporter, "json": JsonExporter}


def _positive_int(text: str) -> int:
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be a positive whole number")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="speed_tracker", description="Collect and analyze internet speed measurements."
    )
    parser.add_argument("--db", type=Path, help="Use this database file instead of the default")
    parser.add_argument("--username", help="Profile username (CLI commands)")
    parser.add_argument(
        "--password-stdin", action="store_true", help="Read password from redirected stdin"
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="command")
    register = commands.add_parser("register", help="Create a personal profile")
    register.add_argument("--adopt", action="store_true", help="Protect your existing history")
    commands.add_parser("init-db", help="Check or upgrade the signed-in profile")
    backup = commands.add_parser("backup", help="Copy your complete profile")
    backup.add_argument("output", type=Path)
    commands.add_parser("run", help="Run one speed test and save the result")
    commands.add_parser("list", help="Show saved results, newest first")
    stats = commands.add_parser("stats", help="Show statistics for saved results")
    stats.add_argument("--days", type=_positive_int, help="Only the last N days")
    export = commands.add_parser("export", help="Export saved results to CSV or JSON")
    export.add_argument("format", choices=sorted(EXPORTERS))
    export.add_argument("output", type=Path)
    export.add_argument("--days", type=_positive_int, help="Only the last N days")
    return parser


def format_result(result: SpeedTestResult) -> str:
    server = f" [{result.server_name}]" if result.server_name else ""
    return (
        f"#{result.id}: {result.measured_at.isoformat()} "
        f"download={result.download_mbps:.2f} Mbps, "
        f"upload={result.upload_mbps:.2f} Mbps, ping={result.ping_ms:.2f} ms{server}"
    )


def _format_metric(label: str, unit: str, metric: MetricSummary) -> str:
    return (
        f"{label:<9} min {metric.minimum:9.2f}  max {metric.maximum:9.2f}  "
        f"mean {metric.mean:9.2f}  median {metric.median:9.2f}  "
        f"stdev {metric.standard_deviation:8.2f}  {unit}"
    )


def _load(repository: ResultRepository, days: int | None) -> list[SpeedTestResult]:
    if days is None:
        return repository.list_all()
    return repository.list_between(start=datetime.now(UTC) - timedelta(days=days))


def _run_ui(database_path: Path | None, provider: SpeedTestProvider | None) -> int:
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        from speed_tracker.ui.app import attach_profile_actions, build_main_window
        from speed_tracker.ui.profile_dialog import ProfileDialog
    except ImportError:
        print('The window requires PySide6: pip install -e ".[ui]"', file=sys.stderr)
        return 1
    log_file = configure_logging()
    logging.getLogger(__name__).info("Starting Speed Tracker UI (log: %s)", log_file)
    existing = QApplication.instance()
    application = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    application.setApplicationName("Speed Tracker")
    dialog = ProfileDialog(database_path)
    if not dialog.exec() or dialog.profile is None:
        return 0
    profile = dialog.profile
    try:
        repository = SQLiteResultRepository(profile.path)
    except SpeedTrackerError as exc:
        QMessageBox.critical(None, "Speed Tracker", f"Speed Tracker cannot start.\n\n{exc}")
        return 1
    window, _presenter, launcher = build_main_window(repository, provider or SpeedtestCliProvider())
    attach_profile_actions(window, profile)
    window.show()
    exit_code = int(application.exec())
    launcher.wait_for_all()
    return exit_code


def _read_password(prompt: str, from_stdin: bool) -> str:
    if from_stdin:
        if sys.stdin is None:
            raise EOFError
        line = sys.stdin.readline()
        if not line:
            raise EOFError
        return line.rstrip("\r\n")
    return getpass(prompt)


def _tolerate_unprintable_output() -> None:
    """Print '?' instead of crashing when a path does not fit the console code page."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")


def main(
    argv: Sequence[str] | None = None,
    provider: SpeedTestProvider | None = None,
) -> int:
    """Entry point. ``provider`` can be injected so tests avoid the network."""
    _tolerate_unprintable_output()
    args = build_parser().parse_args(argv)
    if args.command is None:
        return _run_ui(args.db, provider)

    try:
        path = args.db or get_default_profile_path()
        if not args.username:
            print("Error: specify --username before the command.", file=sys.stderr)
            return 1
        try:
            password = _read_password("Profile password: ", args.password_stdin)
            if args.command == "register":
                confirmation = _read_password("Confirm password: ", args.password_stdin)
                if confirmation != password:
                    raise SpeedTrackerError("Passwords do not match.")
        except (EOFError, OSError):
            print(
                "Error: password input unavailable. Use the desktop sign-in dialog.",
                file=sys.stderr,
            )
            return 1
        if args.command == "register":
            profile = register_profile(path, args.username, password, adopt=args.adopt)
            print(f"Profile created: {profile.path}")
            return 0
        profile = sign_in(path, args.username, password)
        if args.command == "init-db":
            print(f"SQLite database ready: {initialize_database(profile.path)}")
            return 0
        if args.command == "backup":
            print(f"Profile copied: {backup_profile(profile, args.output)}")
            return 0

        repository = SQLiteResultRepository(profile.path)

        if args.command == "run":
            runner = SpeedTestRunner(provider or SpeedtestCliProvider(), repository)
            result = runner.run(on_progress=lambda message: print(f"... {message}"))
            print(format_result(result))
        elif args.command == "list":
            records = repository.list_all()
            if not records:
                print("No speed test results saved yet.")
            for record in records:
                print(format_result(record))
        elif args.command == "stats":
            records = _load(repository, args.days)
            if not records:
                print("No speed test results to analyze.")
                return 0
            summary = calculate_statistics(records)
            print(
                f"{summary.count} test(s) from {summary.first_measured_at.isoformat()} "
                f"to {summary.last_measured_at.isoformat()}"
            )
            print(_format_metric("Download", "Mbps", summary.download))
            print(_format_metric("Upload", "Mbps", summary.upload))
            print(_format_metric("Ping", "ms", summary.ping))
        elif args.command == "export":
            if args.output.resolve() == profile.path or args.output.suffix.lower() not in (
                "",
                f".{args.format}",
            ):
                raise SpeedTrackerError("Choose a CSV or JSON file, not a profile database.")
            records = _load(repository, args.days)
            export_summary = calculate_statistics(records) if records else None
            path = EXPORTERS[args.format]().export(records, args.output, export_summary)
            print(f"Exported {len(records)} result(s) to {path}")
    except SpeedTrackerError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
