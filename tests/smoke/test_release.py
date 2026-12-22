"""Smoke tests of the built release (US07): the .exe and the installer.

Run by scripts/build_installer.bat after building, or manually with
``python -m pytest -m smoke tests/smoke``. They are excluded from the normal
test run because they need the build output in dist/.

The app is always started with a temporary LOCALAPPDATA, so the real user
database is never touched, and Qt runs off-screen, so no window appears.
"""

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from speed_tracker import __version__
from speed_tracker.core.models import SpeedTestResult
from speed_tracker.infrastructure.profiles import register_profile
from speed_tracker.infrastructure.repository import SQLiteResultRepository

ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / "dist" / "SpeedTracker" / "SpeedTracker.exe"
SETUP = ROOT / "dist" / "installer" / "SpeedTrackerSetup.exe"
APP_ID = "{3121DD23-2E82-4B8E-9457-1CA968885CFF}_is1"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"
TIMEOUT_S = 60

pytestmark = [
    pytest.mark.smoke,
    pytest.mark.skipif(sys.platform != "win32", reason="the release is a Windows build"),
]


def require(path: Path) -> None:
    if not path.exists():
        pytest.skip(f"{path.name} not built yet: run scripts\\build_installer.bat")


def app_environment(local_app_data: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["LOCALAPPDATA"] = str(local_app_data)
    env["QT_QPA_PLATFORM"] = "offscreen"
    return env


def run(
    args: list[str | Path], env: dict[str, str] | None = None, password: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(a) for a in args],
        capture_output=True,
        input=password,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT_S,
        env=env,
    )


def wait_for(condition_met: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + TIMEOUT_S
    while not condition_met():
        if time.monotonic() > deadline:
            pytest.fail(f"Timed out waiting for: {what}")
        time.sleep(0.25)


@pytest.fixture
def processes() -> Iterator[list[subprocess.Popen[bytes]]]:
    """Apps started by a test; any still running afterwards are killed."""
    started: list[subprocess.Popen[bytes]] = []
    yield started
    for process in started:
        if process.poll() is None:
            process.kill()
            process.wait(TIMEOUT_S)


def launch_window(
    exe: Path, local_app_data: Path, processes: list[subprocess.Popen[bytes]]
) -> Path:
    """Start the sign-in window; seed a profile to verify uninstall retention."""
    database = local_app_data / "SpeedTracker" / "profiles" / "personal.db"
    register_profile(database, "smoke", "smoke-test-only")
    process = subprocess.Popen([str(exe)], env=app_environment(local_app_data))
    processes.append(process)
    log_file = local_app_data / "SpeedTracker" / "logs" / "speed_tracker.log"
    wait_for(lambda: database.exists() and log_file.exists(), "database and log file")
    time.sleep(2)  # the window must keep running, not crash right after start-up
    assert process.poll() is None, f"the app exited with code {process.returncode}"
    assert "Starting Speed Tracker UI" in log_file.read_text(encoding="utf-8")
    process.terminate()
    process.wait(TIMEOUT_S)
    return database


def test_exe_reports_version() -> None:
    require(EXE)
    result = run([EXE, "--version"])
    assert result.returncode == 0
    assert result.stdout.strip() == f"speed_tracker {__version__}"


def test_exe_command_line_pipeline(tmp_path: Path) -> None:
    """Database, statistics and export work inside the frozen build."""
    require(EXE)
    database = tmp_path / "Измервания" / "history.db"  # Cyrillic path on purpose
    register_profile(database, "smoke", "smoke-test-only")
    flags = [EXE, "--db", database, "--username", "smoke", "--password-stdin"]
    assert run([*flags, "init-db"], password="smoke-test-only\n").returncode == 0
    repository = SQLiteResultRepository(database)
    for download in (80.0, 100.0, 120.0):
        repository.save(SpeedTestResult(download, 20.0, 10.0, server_name="Smoke test"))

    stats = run([*flags, "stats"], password="smoke-test-only\n")
    assert stats.returncode == 0
    assert stats.stdout.startswith("3 test(s)")

    export = tmp_path / "export.json"
    assert run([*flags, "export", "json", export], password="smoke-test-only\n").returncode == 0
    document = json.loads(export.read_text(encoding="utf-8"))
    assert document["count"] == 3
    assert document["summary"]["download"]["mean"] == 100.0


def test_exe_reports_errors_without_traceback(tmp_path: Path) -> None:
    require(EXE)
    blocker = tmp_path / "file"
    blocker.write_text("x")
    result = run([EXE, "--db", blocker / "db.sqlite3", "list"])
    assert result.returncode == 1
    assert result.stderr.startswith("Error: ")
    assert "Traceback" not in result.stderr


def test_exe_window_starts(processes: list[subprocess.Popen[bytes]], tmp_path: Path) -> None:
    require(EXE)
    launch_window(EXE, tmp_path / "LocalAppData", processes)


def _uninstall_entry_exists() -> bool:
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY))
    except FileNotFoundError:
        return False
    return True


def test_installer_install_launch_uninstall_keeps_user_data(
    processes: list[subprocess.Popen[bytes]], tmp_path: Path
) -> None:
    require(SETUP)
    if _uninstall_entry_exists():
        pytest.skip("Speed Tracker is installed on this machine; uninstall it to run this test")
    install_dir = tmp_path / "Program" / "Speed Tracker"
    local_app_data = tmp_path / "LocalAppData"

    # 1. Silent install, without shortcuts, into a temporary folder
    install = run(
        [
            SETUP,
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            "/NOICONS",
            f"/DIR={install_dir}",
            f"/LOG={tmp_path / 'install.log'}",
        ]
    )
    assert install.returncode == 0, (tmp_path / "install.log").read_text(errors="replace")
    installed_exe = install_dir / "SpeedTracker.exe"
    uninstaller = install_dir / "unins000.exe"
    assert installed_exe.exists() and uninstaller.exists()
    assert _uninstall_entry_exists()

    # 2. The installed app launches and creates its data in LOCALAPPDATA
    database = launch_window(installed_exe, local_app_data, processes)

    # 3. Silent uninstall removes the program but keeps the user's data
    uninstall = run([uninstaller, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
    assert uninstall.returncode == 0
    # The uninstaller finishes in a background copy of itself: wait for it.
    wait_for(lambda: not installed_exe.exists(), "program files to be removed")
    wait_for(lambda: not _uninstall_entry_exists(), "uninstall registry entry to be removed")
    assert database.exists(), "uninstall must keep the user's measurement history"
