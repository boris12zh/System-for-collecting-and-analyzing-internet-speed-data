"""Consistency checks between the package and the packaging files (US07)."""

from pathlib import Path

import speed_tracker
from speed_tracker.ui import main_window

ROOT = Path(__file__).resolve().parents[2]


def test_window_icon_matches_installer_icon() -> None:
    """The window icon is a copy of the installer icon; they must not drift apart."""
    packaged = Path(main_window.__file__).with_name("icon.ico")
    assert packaged.read_bytes() == (ROOT / "packaging" / "assets" / "icon.ico").read_bytes()


def test_installer_has_no_uninstall_delete_of_user_data() -> None:
    script = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
    sections = [line.strip() for line in script.splitlines() if line.startswith("[")]
    assert "[UninstallDelete]" not in sections  # never delete %LOCALAPPDATA%\SpeedTracker
    assert "PrivilegesRequired=lowest" in script


def test_version_is_single_sourced() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = { attr = "speed_tracker.__version__" }' in pyproject
    assert speed_tracker.__version__.count(".") == 2
