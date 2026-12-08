# Development practices (from US02)

- Python 3.12+, PEP 8 naming, type hints and small single-purpose modules.
- Respect layering: `core` cannot import Qt, SQLite, speedtest, CSV or JSON.
- Implement adapters in `infrastructure`; compose dependencies in `__main__.py`.
- Use `ruff`, `mypy`, and `pytest`; add unit/integration/UI tests as stories grow.
- Keep DB writes atomic and present friendly errors on I/O failures.
- Before/after stories, make a local dated backup using `scripts/backup.bat`.
- Update `CHANGELOG.md` with each completed story.

## Definition of done (target for full project)

Checks pass; local backup exists; changelog updated; the UI remains responsive;
the final installed app works. Backend (US03, US04) and UI (US05, US06) are
complete and must keep ≥ 90 % coverage (`scripts\run_checks.bat`). A release also
needs `scripts\build_installer.bat` to pass (it runs the smoke tests); see
MAINTENANCE.md for the release steps. GitHub Actions must be green on `main`.
UI logic belongs in `ui/presenter.py` (no Qt imports); `main_window.py` only
displays. Long operations must run on the worker thread.
Tests must never use the real network — inject a fake `SpeedTestProvider` or a
fake speedtest client (see `tests/fakes.py`).
