# Maintenance guide (US08)

How to keep Speed Tracker healthy after release: where things live, routine
checks, updating dependencies, changing the database, shipping a new version,
and fixing common problems.

## Where things are

| What | Location |
|---|---|
| Installed program (per user, no admin) | `%LOCALAPPDATA%\Programs\Speed Tracker\` |
| Default profile: sign-in and history (SQLite) | `%LOCALAPPDATA%\SpeedTracker\profiles\personal.db` |
| History from 1.0.0 (until protected with a profile) | `%LOCALAPPDATA%\SpeedTracker\speed_tracker.db` |
| Log file (rotates at 1 MB, 3 old files kept) | `%LOCALAPPDATA%\SpeedTracker\logs\speed_tracker.log` |
| Demo databases (`scripts\demo.bat`, a new one per run) | `%LOCALAPPDATA%\SpeedTracker\demo-*.db` |
| Version number (single source) | `src/speed_tracker/__init__.py` → `__version__` |

Uninstalling removes only the program folder. The history and logs stay, so a
reinstall or upgrade keeps all measurements.

## Routine checks

- **Every push to `main`** runs `.github/workflows/checks.yml` on GitHub
  (ruff, strict mypy, all unit/integration/UI tests, ≥ 90 % coverage). A red
  check on GitHub means the last push broke something — fix it first.
- **Locally, before every commit:** `scripts\run_checks.bat`.
- **Before every release:** `scripts\build_installer.bat` (it builds and runs the
  smoke tests against the real `.exe` and installer).

## Updating dependencies

All versions are pinned in `pyproject.toml`. To update one:

1. Change the pin, then `python -m pip install -e ".[measurement,ui,build,dev,ui-test]"`.
2. `scripts\run_checks.bat` and `scripts\build_installer.bat` must both pass.
3. Note the update in `CHANGELOG.md`.

Known constraints:

- **PySide6:** use `PySide6-Essentials`. Full `PySide6` 6.11+ wheels contain file
  paths longer than Windows' default 260-character limit and fail to install in
  deep project folders unless Windows Long Paths are enabled.
- **speedtest-cli** (2.1.3) is no longer actively developed upstream. It is used
  only in `infrastructure/speedtest_provider.py`; if it stops working, write a new
  class implementing the `SpeedTestProvider` protocol (for example around
  Ookla's official CLI) and switch it in `__main__.py` / `ui/app.py`. Nothing in
  `core/` or `ui/` needs to change.
- **PyInstaller:** each release supports specific Python versions; check its
  changelog before moving to a newer Python.

## Changing the database

The schema version is stored in `PRAGMA user_version` (see `infrastructure/database.py`).

1. Increase `SCHEMA_VERSION` and add the SQL for the new version to `_MIGRATIONS`.
2. The step must be safe to re-run (it may be applied twice after a crash).
3. Add an integration test that creates a database in the *previous* layout,
   opens it with the repository and checks that old rows survive
   (see `test_legacy_skeleton_database_is_upgraded_keeping_data`).

Never edit an existing migration step: users already have databases built by it.

## Releasing a new version

1. Update `__version__` in `src/speed_tracker/__init__.py` (semantic versioning:
   fix → 1.0.1, new feature → 1.1.0).
2. Add a section to `CHANGELOG.md`.
3. `scripts\run_checks.bat` → all checks pass.
4. `scripts\build_installer.bat` → creates `dist\installer\SpeedTrackerSetup.exe`
   and runs the smoke tests.
5. Install it once by hand over the previous version and check that the history
   is still there.
6. `scripts\backup.bat vX.Y.Z`, commit (including `dist\installer\SpeedTrackerSetup.exe`),
   push to `main`, then tag the release:
   `git tag vX.Y.Z` and `git push origin vX.Y.Z`. Attach
   `SpeedTrackerSetup.exe` to a GitHub release for that tag.

The installer's `AppId` in `packaging/installer.iss` must never change; it is how
Windows recognizes upgrades and uninstalls.

## Backups

- **Project:** `scripts\backup.bat LABEL` creates `backups\speed-tracker_LABEL_[DATE].zip`
  (committed to GitHub as per-story snapshots; Git history is the main version control).
- **A user's history:** use *Profile → Copy profile…* or the `backup` command. To restore,
  select the copy in the sign-in dialog; the username and password stay the same. Exports (`Export JSON…`) are a readable backup too.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "No internet connection: speedtest.net could not be reached." | DNS/network down, or a firewall blocks speedtest.net. |
| "No speedtest.net server answered." | All servers failed the latency check over HTTPS **and** HTTP. Usually temporary; try later or another network. |
| "Could not save speed test: database is locked" | Another program has the database open (e.g. a DB browser). Close it. |
| "Database schema version N is newer than this application supports" | The database was opened by a newer Speed Tracker. Install the newer version. |
| Window does not open from source | `pip install -e ".[ui]"` missing. |
| `build_installer.bat`: "Inno Setup 6 was not found" | `winget install -e --id JRSoftware.InnoSetup --scope user` |
| `build_installer.bat`: "speedtest-cli is missing from the build environment" | `pip install -e ".[measurement]"`, then build again. |

For anything else, the log file usually contains the technical details
(exception type and message) behind the message shown in the window.
