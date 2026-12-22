@echo off
setlocal
cd /d "%~dp0\.."
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv || python -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -c "import PySide6, speedtest, speed_tracker" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -e ".[measurement,ui]" || exit /b 1
)
".venv\Scripts\python.exe" -m speed_tracker
exit /b %ERRORLEVEL%
