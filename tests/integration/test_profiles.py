"""Profile isolation, credentials, legacy migration and portable copies."""

import sqlite3
from pathlib import Path

import pytest

from speed_tracker.__main__ import main
from speed_tracker.core.models import SpeedTestResult
from speed_tracker.core.statistics import calculate_statistics
from speed_tracker.infrastructure.profiles import (
    ProfileError,
    backup_profile,
    register_profile,
    sign_in,
)
from speed_tracker.infrastructure.repository import SQLiteResultRepository


def test_profiles_are_isolated_and_survive_sessions(tmp_path: Path) -> None:
    a = register_profile(tmp_path / "Ани.db", "Ани", "safe-password-a")
    b = register_profile(tmp_path / "Борис.db", "Борис", "safe-password-b")
    saved = SQLiteResultRepository(a.path).save(SpeedTestResult(100, 25, 16))
    with pytest.raises(ProfileError, match="Incorrect"):
        sign_in(a.path, b.username, "safe-password-b")
    assert SQLiteResultRepository(sign_in(b.path, b.username, "safe-password-b").path).count() == 0
    reopened = sign_in(a.path, "ани", "safe-password-a")
    assert SQLiteResultRepository(reopened.path).list_all() == [saved]
    with sqlite3.connect(a.path) as connection:
        salt, digest = connection.execute("SELECT salt, password_hash FROM profile").fetchone()
        assert len(salt) == 16 and len(digest) == 32
        assert digest != b"safe-password-a"


def test_backup_has_all_data_and_original_credentials(tmp_path: Path) -> None:
    profile = register_profile(tmp_path / "original.db", "user", "safe-password")
    repository = SQLiteResultRepository(profile.path)
    repository.save(SpeedTestResult(10, 4, 20))
    repository.save(SpeedTestResult(100, 40, 4))
    copied = backup_profile(profile, tmp_path / "other-computer" / "copy.db")
    copy = sign_in(copied, "user", "safe-password")
    rows = SQLiteResultRepository(copy.path).list_all()
    assert rows == repository.list_all()
    assert calculate_statistics(rows) == calculate_statistics(repository.list_all())
    with pytest.raises(ProfileError, match="exists"):
        backup_profile(profile, copied)
    with pytest.raises(ProfileError, match="Incorrect"):
        sign_in(copied, "user", "wrong-password")


def test_legacy_history_is_preserved_and_cannot_be_reclaimed(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    repository = SQLiteResultRepository(path)
    saved = repository.save(SpeedTestResult(80, 20, 12))
    with pytest.raises(ProfileError):
        sign_in(path, "owner", "safe-password")
    with pytest.raises(ProfileError, match="exists"):
        register_profile(path, "owner", "safe-password")
    profile = register_profile(path, "owner", "safe-password", adopt=True)
    assert SQLiteResultRepository(profile.path).list_all() == [saved]
    with pytest.raises(ProfileError, match="unprotected"):
        register_profile(path, "intruder", "another-password", adopt=True)
    assert sign_in(path, "owner", "safe-password") == profile


def test_cli_cannot_read_other_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = register_profile(tmp_path / "private.db", "owner", "safe-password")
    db = ["--db", str(profile.path)]
    assert main([*db, "list"]) == 1
    monkeypatch.setattr("speed_tracker.__main__.getpass", lambda _: "invalid-password")
    assert main([*db, "--username", "owner", "list"]) == 1
    monkeypatch.setattr("speed_tracker.__main__.getpass", lambda _: "safe-password")
    assert main([*db, "--username", "owner", "list"]) == 0


@pytest.mark.parametrize("username,password", [("", "safe-password"), ("user", "short")])
def test_invalid_registration(tmp_path: Path, username: str, password: str) -> None:
    path = tmp_path / "invalid.db"
    with pytest.raises(ProfileError):
        register_profile(path, username, password)
    assert not path.exists()


def test_cli_register_backup_and_wrong_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from io import StringIO

    db = tmp_path / "cli.db"
    args = ["--db", str(db), "--username", "cli", "--password-stdin"]
    monkeypatch.setattr("sys.stdin", StringIO("safe-password\nwrong-confirmation\n"))
    assert main([*args, "register"]) == 1
    assert not db.exists()
    monkeypatch.setattr("sys.stdin", StringIO("safe-password\nsafe-password\n"))
    assert main([*args, "register"]) == 0
    monkeypatch.setattr("sys.stdin", StringIO("safe-password\n"))
    destination = tmp_path / "backup.db"
    assert main([*args, "backup", str(destination)]) == 0
    assert sign_in(destination, "cli", "safe-password").username == "cli"
    monkeypatch.setattr("sys.stdin", StringIO("safe-password\n"))
    assert main([*args, "export", "json", str(db)]) == 1
    assert sign_in(db, "cli", "safe-password").username == "cli"
    monkeypatch.setattr("sys.stdin", StringIO(""))
    assert main([*args, "list"]) == 1
