@echo off
setlocal
REM Lint, format, type checks and all tests (unit, integration, UI) with coverage.
REM Needs: pip install -e ".[measurement,ui,dev,ui-test]"
cd /d "%~dp0\.."
python -m ruff check src tests scripts packaging || exit /b 1
python -m ruff format --check src tests scripts packaging || exit /b 1
python -m mypy src\speed_tracker || exit /b 1
python -m pytest --cov=speed_tracker --cov-report=term-missing --cov-fail-under=90 tests || exit /b 1
echo All checks passed.
