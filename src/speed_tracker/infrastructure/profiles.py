"""One local SQLite file per profile: account, password verifier and history.

The password gates application access. The SQLite file itself is not encrypted;
the operating system must protect the file from other users of the computer.
"""

import hashlib
import hmac
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from speed_tracker.core.errors import SpeedTrackerError
from speed_tracker.infrastructure.database import initialize_database, open_connection

ITERATIONS = 600_000
_PROFILE_SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    username TEXT NOT NULL,
    salt BLOB NOT NULL,
    password_hash BLOB NOT NULL
)
"""


class ProfileError(SpeedTrackerError):
    """Readable account or backup error."""


@dataclass(frozen=True, slots=True)
class Profile:
    username: str
    path: Path


def _password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)


def _read_only(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _reserve(path: Path) -> None:
    """Create only a new file, never overwrite a profile or another document."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)


def register_profile(path: Path, username: str, password: str, *, adopt: bool = False) -> Profile:
    """Create an account; adoption explicitly protects an existing legacy history."""
    username = username.strip()
    if not 1 <= len(username) <= 64 or not username.isprintable():
        raise ProfileError("Enter a username containing 1–64 printable characters.")
    if not 8 <= len(password) <= 256:
        raise ProfileError("Password must contain 8–256 characters.")

    path = path.resolve()
    created = False
    try:
        if adopt:
            with closing(_read_only(path)) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
            if "profile" in tables or "speed_tests" not in tables:
                raise ProfileError("Choose an unprotected Speed Tracker history database.")
        else:
            _reserve(path)
            created = True

        initialize_database(path)
        salt = os.urandom(16)
        with open_connection(path) as connection:
            connection.execute(_PROFILE_SCHEMA)
            connection.execute(
                "INSERT INTO profile (id, username, salt, password_hash) VALUES (1, ?, ?, ?)",
                (username, salt, _password_hash(password, salt)),
            )
    except FileExistsError as exc:
        raise ProfileError("This file already exists. Sign in, or choose a new file.") from exc
    except (OSError, sqlite3.Error, SpeedTrackerError) as exc:
        if created:
            path.unlink(missing_ok=True)
        if isinstance(exc, ProfileError):
            raise
        raise ProfileError("Could not create the profile. Check the file and permissions.") from exc
    return Profile(username, path)


def sign_in(path: Path, username: str, password: str) -> Profile:
    """Check credentials before opening any history in the application."""
    if not 1 <= len(password) <= 256:
        raise ProfileError("Incorrect username or password.")
    try:
        with closing(_read_only(path)) as connection:
            record = connection.execute(
                "SELECT username, salt, password_hash FROM profile WHERE id = 1"
            ).fetchone()
    except (OSError, sqlite3.Error) as exc:
        raise ProfileError(
            "Cannot open this profile. Choose an existing profile file or protect legacy history."
        ) from exc
    if record is None:
        raise ProfileError("This file has no registered profile.")
    salt, expected = record["salt"], record["password_hash"]
    if (
        not isinstance(salt, bytes)
        or len(salt) != 16
        or not isinstance(expected, bytes)
        or len(expected) != 32
    ):
        raise ProfileError("The profile credentials are damaged. Restore a backup.")
    digest = _password_hash(password, salt)
    if not hmac.compare_digest(digest, expected) or (
        username.strip().casefold() != str(record["username"]).casefold()
    ):
        raise ProfileError("Incorrect username or password.")
    return Profile(str(record["username"]), path.resolve())


def backup_profile(profile: Profile, destination: Path) -> Path:
    """Copy the complete profile using SQLite's consistent snapshot API."""
    destination = destination.resolve()
    created = False
    try:
        _reserve(destination)
        created = True
        with (
            closing(_read_only(profile.path)) as source,
            closing(sqlite3.connect(destination)) as target,
        ):
            source.backup(target)
    except FileExistsError as exc:
        raise ProfileError("Backup file already exists. Choose a new name.") from exc
    except (OSError, sqlite3.Error) as exc:
        if created:
            destination.unlink(missing_ok=True)
        raise ProfileError("Could not copy the profile. Check the destination.") from exc
    return destination
