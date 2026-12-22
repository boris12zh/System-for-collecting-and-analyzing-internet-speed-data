# Speed Tracker — collect and analyze internet speed data

A Python 3.12+ desktop application that measures your internet connection
(download, upload, ping) with speedtest.net, stores every measurement in a local
SQLite database, computes statistics, and exports history to CSV or JSON — from a
PySide6 window or from the command line.

## Status

| Story | Scope | State |
|---|---|---|
| US03.1 | Python skeleton | done |
| US03.2 | SQLite database, schema versioning and migrations | done |
| US03.3 | Speed test engine, statistics, CSV/JSON export | done |
| US04.1 | Backend unit and integration tests | done |
| US04.2 | Backend bug fixing and code cleanup | done |
| US05.1 | Main window and live speed test panel | done |
| US05.2 | History table, statistics panel and export buttons | done |
| US06.1 | UI tests (pytest-qt) and responsiveness check | done |
| US06.2 | UI bug fixing and error messages | done |
| US07 | Full pipeline: `.exe`, installer, smoke tests | done |
| US08 | Maintenance: CI on GitHub, maintenance guide | done |
| 1.1.0 | Password-protected local profiles, profile backup, history grouped by day | done |

- **Users:** run `SpeedTrackerSetup.exe` (see [Installing](#installing)).
- **Presentation:** [DEMO.md](DEMO.md) (`scripts\demo.bat`).
- **Maintainers:** [MAINTENANCE.md](MAINTENANCE.md) — updates, releases, troubleshooting.

## Installing

`dist\installer\SpeedTrackerSetup.exe` (in this repository) installs Speed Tracker for the current Windows user — no
administrator rights needed — into `%LOCALAPPDATA%\Programs\Speed Tracker`, with
a Start-menu entry (and an optional desktop icon). The installer is available in
English and Bulgarian. Uninstall it from *Settings → Apps*; your measurement
history in `%LOCALAPPDATA%\SpeedTracker` is kept.

To build the installer yourself (needs Inno Setup 6:
`winget install -e --id JRSoftware.InnoSetup --scope user`):

```console
python -m pip install -e ".[measurement,ui,build,dev,ui-test]"
scripts\build_installer.bat
```

It creates `dist\SpeedTracker\SpeedTracker.exe` (PyInstaller) and
`dist\installer\SpeedTrackerSetup.exe` (Inno Setup), then runs the smoke tests:
the `.exe` commands, the window start-up, and a silent install → launch →
uninstall cycle that checks the user's data survives.

## Setup

From the project folder:

```console
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[measurement,ui,dev,ui-test]"
python -m speed_tracker          # opens the window
```

On Windows, `scripts\start.bat` does all of this in one step.

On Linux/macOS use `source .venv/bin/activate`. Extras:

| Extra | Contents | Needed for |
|---|---|---|
| `measurement` | speedtest-cli | real measurements (window and `run` command) |
| `ui` | PySide6-Essentials (Qt Widgets) | the window |
| `dev` | pytest, pytest-cov, ruff, mypy | checks |
| `ui-test` | pytest-qt | UI tests; requires `ui` |
| `build` | PyInstaller | building the `.exe` |

> `pytest-qt` refuses to load without a Qt binding, so it lives in `ui-test`,
> not `dev`. The UI uses `PySide6-Essentials` 6.10.3: newer full `PySide6` wheels
> contain file paths longer than the default Windows 260-character limit and fail
> to install in deeply nested project folders.

## The window

- **Sign-in** — the window opens after you sign in to a local profile (one database
  file per profile). First time: enter a username and a password (8+ characters),
  confirm it and press *Create profile*.
- **Upgrading from 1.0.0** — the old history is not opened automatically. In the
  sign-in dialog, *Browse…* to `%LOCALAPPDATA%\SpeedTracker\speed_tracker.db`, fill in
  a new username, password and confirmation, and press *Protect old history…*.
  Select that same file when signing in later.
- **Profile menu** — *Copy profile…* saves a complete copy (history and sign-in) for
  backup or another computer; *Sign out* closes the window.
- **Live speed test** — *Start speed test* runs the measurement on a background
  thread; ping, download and upload appear as soon as each is measured, and the
  window stays responsive. The button is disabled while a test runs, and the
  window cannot be closed mid-test.
- **Show** — filter history and statistics: all time, last 24 hours, 7 or 30 days.
- **History** — every saved test, newest first, in local time; *Group history by day*
  adds a heading per date.
- **Statistics** — min, max, mean, median and standard deviation per metric.
- **Export CSV… / Export JSON…** — export the results currently shown.
- **Errors** — shown in a red banner in plain language (for example *"No internet
  connection: speedtest.net could not be reached."*); failed tests save nothing.
  Technical details go to `%LOCALAPPDATA%\SpeedTracker\logs\speed_tracker.log`.

`python -m speed_tracker --db demo.db` opens the sign-in dialog on another profile file.

The password controls access inside the application only: the database file is not
encrypted, and a forgotten password cannot be reset from the application.

## Command-line usage

Every command needs `--username NAME` **before** the command and asks for the
password (or reads it from redirected input with `--password-stdin`).

```console
python -m speed_tracker --username me register                 # create a profile
python -m speed_tracker --username me run                      # measure once and save
python -m speed_tracker --username me list                     # history, newest first
python -m speed_tracker --username me stats                    # min/max/mean/median/stdev
python -m speed_tracker --username me stats --days 7           # ...for the last 7 days only
python -m speed_tracker --username me export csv history.csv   # one row per measurement
python -m speed_tracker --username me export json history.json --days 30   # results + statistics
python -m speed_tracker --username me backup copy.db           # copy the complete profile
python -m speed_tracker --username me init-db                  # check/upgrade the database
python -m speed_tracker --db other.db --username me list       # use a different profile file
python -m speed_tracker --db old.db --username me register --adopt   # protect 1.0.0 history
python -m speed_tracker --version                              # show the version (no sign-in)
```

Failures such as no internet connection, an unwritable export path or a damaged
database are reported as one-line `Error: ...` messages with exit code 1.

The default profile is `%LOCALAPPDATA%\SpeedTracker\profiles\personal.db` on Windows
and `profiles/personal.db` in `$XDG_DATA_HOME/SpeedTracker/` (default
`~/.local/share/SpeedTracker/`) elsewhere.

## Checks

```console
python -m pytest
python -m ruff check src tests scripts packaging
python -m ruff format --check src tests scripts packaging
python -m mypy src/speed_tracker
```

On Windows `scripts\run_checks.bat` runs all of them and requires at least 90 %
coverage of the whole package. Tests never use the network (the speed test
provider is replaced by fakes) and UI tests run off-screen (`QT_QPA_PLATFORM=offscreen`).
The same checks run on GitHub for every push to `main`
(`.github/workflows/checks.yml`).

| Folder | What is tested |
|---|---|
| `tests/unit/` | models, statistics, runner, speedtest-cli adapter (fake client), friendly error messages, presenter (UI logic without Qt), logging, paths |
| `tests/integration/` | real SQLite files (schema, migrations, queries, errors), real export files, full CLI pipeline run → list → stats → export |
| `tests/ui/` | real window with pytest-qt: button states, live updates, responsiveness during a test, UI-thread updates, error banner, period filter, export dialogs, closing during a test, start-up through `python -m speed_tracker` |
| `tests/smoke/` | the built `.exe` and installer (marker `smoke`, run by `build_installer.bat`, skipped in the normal run) |

## Architecture

```text
src/speed_tracker/
├── __main__.py            # composition root + CLI
├── core/                  # pure Python: no SQLite, network, files or Qt
│   ├── models.py          # SpeedTestResult, MetricSummary, StatisticsSummary
│   ├── interfaces.py      # SpeedTestProvider / ResultRepository / ResultExporter protocols
│   ├── statistics.py      # calculate_statistics()
│   ├── test_runner.py     # SpeedTestRunner: measure, then save
│   └── errors.py          # SpeedTrackerError, SpeedTestError, ExportError
├── infrastructure/        # adapters to the outside world
│   ├── database.py        # connections, schema, migrations, DatabaseError
│   ├── profiles.py        # register, sign in, adopt old history, copy a profile
│   ├── repository.py      # SQLiteResultRepository
│   ├── speedtest_provider.py  # SpeedtestCliProvider (speedtest-cli)
│   ├── exporters.py       # CsvExporter, JsonExporter (atomic writes)
│   ├── logging_setup.py   # rotating log file in the data folder
│   └── paths.py           # per-user data folder
└── ui/                    # PySide6, Model-View-Presenter
    ├── presenter.py       # all UI logic, no Qt imports (unit-tested)
    ├── profile_dialog.py  # sign-in / registration dialog
    ├── main_window.py     # widgets and layout only
    ├── worker.py          # QThread running SpeedTestRunner off the UI thread
    └── app.py             # wires window + presenter + backend

packaging/
├── launcher.py            # entry point of SpeedTracker.exe
├── speed_tracker.spec     # PyInstaller build (fails if speedtest-cli is missing)
├── installer.iss          # Inno Setup: per-user install, keeps data on uninstall
└── assets/icon.ico        # application icon (copy in src/speed_tracker/ui/)
```

All expected failures derive from `SpeedTrackerError`, so the CLI and the window
catch a single exception type and show its message.

## Database schema

Table `speed_tests` (schema version 2, stored in `PRAGMA user_version`):

| Column | SQLite type | Purpose |
|---|---|---|
| `id` | INTEGER PRIMARY KEY | Assigned on insert |
| `measured_at` | TEXT NOT NULL | UTC ISO 8601 timestamp (text order = time order) |
| `download_mbps` | REAL NOT NULL, ≥ 0 | Download speed in Mbps |
| `upload_mbps` | REAL NOT NULL, ≥ 0 | Upload speed in Mbps |
| `ping_ms` | REAL NOT NULL, ≥ 0 | Latency in ms |
| `server_name` | TEXT NULL | Test server, e.g. `ISP - Sofia, Bulgaria` (added in v2) |

An index on `(measured_at DESC, id DESC)` serves history and date-range queries.
Databases created by 0.1.0 are upgraded automatically and keep their data; a
database from a newer application version is refused instead of being damaged.

Table `profile` holds one row per file: username, random salt and PBKDF2-SHA256
password hash. The password itself is never stored.

## Export formats

- **CSV** — UTF-8 with BOM (opens correctly in Excel, including Cyrillic),
  columns `id, measured_at, download_mbps, upload_mbps, ping_ms, server_name`.
  Contains results only.
- **JSON** — `{format_version, exported_at, count, results: [...], summary}` where
  `summary` holds min/max/mean/median/standard deviation per metric (or `null`
  when there are no results).

Both are written to a temporary file and then moved into place, so a failed
export never leaves a half-written file.
