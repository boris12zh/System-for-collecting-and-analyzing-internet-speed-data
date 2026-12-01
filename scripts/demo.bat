@echo off
setlocal
REM One-click demo: sample history in a SEPARATE demo database, then the window.
REM Your real database (%LOCALAPPDATA%\SpeedTracker\speed_tracker.db) is not touched.
cd /d "%~dp0\.."
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
set "DEMO_DB=%LOCALAPPDATA%\SpeedTracker\demo.db"

echo === 1/3  Preparing demo database with 14 days of sample history
python scripts\demo_database.py --db "%DEMO_DB%" --reset || exit /b 1
echo.
echo === 2/3  Backend without UI: statistics for the last 7 days
python -m speed_tracker --db "%DEMO_DB%" stats --days 7 || exit /b 1
echo.
echo === 3/3  Opening the Speed Tracker window on the demo database
python -m speed_tracker --db "%DEMO_DB%"
