# Changelog

## 1.1.0 — personal profiles

- Password-protected local profiles, one SQLite file each
  (`infrastructure/profiles.py`), with a sign-in dialog before the window opens.
- *Protect old history…* / `register --adopt` attaches a profile to a 1.0.0 database.
- *Copy profile…* / `backup OUTPUT` copies a complete profile.
- **Changed:** CLI commands require `--username` and a password (`--password-stdin`
  for scripts); the default database is now `profiles\personal.db`.
- *Group history by day* option in the history table.
- Exports refuse to overwrite the open profile database or use a wrong file extension.
- `scripts\start.bat` sets up and starts the app; every `scripts\demo.bat` run uses
  a new demo profile.
- Fixed: commands crashed when printing a Cyrillic path with redirected output on
  Windows systems that use a Western code page.
- `backup.bat` also archives `DEMO.md` and `MAINTENANCE.md`.

## 1.0.0 — US07 full pipeline, US08 maintenance

### Release pipeline (US07)
- `SpeedTracker.exe` built with PyInstaller 6.22.3 (`packaging/speed_tracker.spec`,
  windowed, with icon). The build fails if speedtest-cli would be missing, because
  it is imported lazily and PyInstaller cannot see it on its own.
- `SpeedTrackerSetup.exe` built with Inno Setup 6 (`packaging/installer.iss`):
  per-user install without admin rights, Start-menu entry, optional desktop icon,
  English and Bulgarian, uninstall keeps `%LOCALAPPDATA%\SpeedTracker`.
- `scripts\build_installer.bat` builds both and runs the smoke tests.
- Smoke tests (`tests/smoke`, marker `smoke`): `--version`, CLI pipeline in a
  Cyrillic path, readable errors without traceback, window start-up, and silent
  install → launch → uninstall with the user's data kept.
- Verified by hand: a real speed test from the packaged `.exe`.

### Maintenance (US08)
- GitHub Actions workflow runs ruff, strict mypy and all tests with ≥ 90 %
  coverage on Windows / Python 3.14 for every push and pull request.
- `MAINTENANCE.md`: locations, routine checks, dependency updates, database
  migrations, release procedure, backups and troubleshooting.
- `--version` option; the version is defined once in `speed_tracker/__init__.py`
  and read by `pyproject.toml` and the installer.

### Fixes
- `speed_tracker.__version__` still said 0.1.0 while the package was 0.3.0; the
  version now has a single source (regression test in `tests/unit/test_packaging.py`).
- The window now has the application icon (also in the `.exe` build).
- `pyinstaller==6.12.0` could not build for Python 3.14 → 6.22.3.
- `run_checks.bat` and CI also lint `packaging/`.

## 0.3.0 — Sprint 3: US05, US06 (+ demo)

### Window (US05.1 / US05.2)
- PySide6 main window (MVP): live speed test panel with download/upload/ping
  cards, start button, busy indicator and status text; history table; statistics
  panel; period filter (all time / 24 h / 7 / 30 days); CSV and JSON export with
  a save dialog. `--db` also works for the window.
- Speed tests run on a `QThread`; results are delivered to the UI thread.
- Live metrics: providers report ping, download and upload as soon as each is
  measured (`MetricCallback`), so the cards fill in during the test.
- Rotating log file in `%LOCALAPPDATA%\SpeedTracker\logs`.

### UI tests (US06.1)
- Presenter unit tests without Qt; pytest-qt tests on the real window, including
  a responsiveness check (the event loop keeps running during a test) and a check
  that all view updates happen on the UI thread.

### Fixes and error messages (US06.2)
- Network failures are shown in plain language ("No internet connection…",
  "timed out…", "server list…") instead of raw library errors; details are logged.
- Unexpected exceptions in the worker can no longer leave the UI stuck in
  "Testing…"; double clicks cannot start two tests; closing during a test is refused.
- `PySide6==6.8.3` (no Python 3.14 wheels) replaced by `PySide6-Essentials==6.10.3`;
  newer full PySide6 wheels fail under the Windows 260-character path limit.
- `pytest-qt` updated to 4.5.0.

### Demo
- `DEMO.md`: 10-minute presentation plan with fallbacks.
- `scripts\demo.bat` and `scripts/demo_database.py`: sample history in a separate
  demo database (rows labeled "Sample data (not measured)").
- `run_checks.bat` now type-checks and measures coverage for the whole package.

## 0.2.0 — US03.2, US03.3, US04.1, US04.2

### Database (US03.2)
- Schema versioning through `PRAGMA user_version` with in-place, re-runnable
  migrations; 0.1.0 databases are upgraded without losing data.
- New nullable `server_name` column.
- Repository: `list_between(start, end)`, `delete(id)`, `count()`.
- Databases from a newer app version are refused with a clear message.

### Speed test engine, statistics, export (US03.3)
- `SpeedtestCliProvider` performs real measurements via speedtest-cli, reports
  progress, converts bit/s to Mbps and records the server.
- `SpeedTestRunner` measures and saves; failed measurements save nothing.
- `calculate_statistics` computes min/max/mean/median/sample stdev per metric.
- `CsvExporter` (UTF-8 BOM) and `JsonExporter` (with statistics), atomic writes.
- CLI commands `run`, `stats [--days N]`, `export {csv,json} OUTPUT [--days N]`
  and a global `--db PATH` option.
- Error hierarchy in `core/errors.py`; `DatabaseError` now derives from
  `SpeedTrackerError`.

### Tests (US04.1)
- 72 tests: unit tests with fakes (models, statistics, runner, provider, paths)
  and integration tests on real files (database, migrations, exporters, full
  CLI pipeline). Backend coverage 96 %; no test uses the network.

### Cleanup (US04.2)
- `pytest-qt` moved from `dev` to a new `ui-test` extra: without a Qt binding it
  prevented the whole test suite from starting.
- mypy now also checks `__main__.py`; ruff isort treats `tests` as first-party.
- `run_checks.bat` enforces 90 % backend coverage.
- Added `.gitignore`; removed outdated "no Git" / skeleton notes from the docs.
- Models reject non-numeric values (e.g. strings, booleans) explicitly.
- Locked databases produce a readable `DatabaseError` (tested); wait time is
  `BUSY_TIMEOUT_SECONDS` in `database.py`.
- `backup.bat` takes a label (`backup.bat US03_complete`); backup zips are
  ignored by Git. US03 completion backup created.

## 0.1.0 — US03.1 / US03.2

- Added the layered Python 3.12 `src/` skeleton.
- Added typed core result models and repository/provider/export contracts.
- Implemented SQLite initialization, schema, insertion, read by ID and history.
- Added per-user data directories and friendly DB errors.
- Created placeholders for speed measurement, statistics, exports, UI and packaging.
- Added CLI, local example script and DB-focused tests.
