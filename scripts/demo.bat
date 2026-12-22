@echo off
setlocal
cd /d "%~dp0\.."
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
set "DEMO_DB=%LOCALAPPDATA%\SpeedTracker\demo-%RANDOM%-%RANDOM%.db"
python scripts\demo_database.py --db "%DEMO_DB%" || exit /b 1
echo Demo credentials: demo / demo-only-2026
python -m speed_tracker --db "%DEMO_DB%"
