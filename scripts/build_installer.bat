@echo off
setlocal
REM Builds the Windows release (US07):
REM   1. dist\SpeedTracker\SpeedTracker.exe       (PyInstaller, packaging\speed_tracker.spec)
REM   2. dist\installer\SpeedTrackerSetup.exe     (Inno Setup, packaging\installer.iss)
REM   3. runs the smoke tests against both         (tests\smoke)
REM Needs: pip install -e ".[measurement,ui,build,dev,ui-test]" and Inno Setup 6
REM        (winget install -e --id JRSoftware.InnoSetup --scope user)
cd /d "%~dp0\.."
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"

set "ISCC="
for %%P in ("%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe") do (
    if exist "%%~P" set "ISCC=%%~P"
)
if not defined ISCC (
    echo Inno Setup 6 was not found. Install it with:
    echo     winget install -e --id JRSoftware.InnoSetup --scope user
    exit /b 1
)

for /f "usebackq delims=" %%V in (`python -c "import speed_tracker; print(speed_tracker.__version__)"`) do set "VERSION=%%V"
if not defined VERSION (
    echo Could not read the version. Run: pip install -e ".[measurement,ui,build]"
    exit /b 1
)

echo === 1/3  PyInstaller: SpeedTracker.exe %VERSION%
python -m PyInstaller --noconfirm --clean --log-level WARN --distpath dist --workpath build packaging\speed_tracker.spec || exit /b 1

echo === 2/3  Inno Setup: SpeedTrackerSetup.exe %VERSION%
"%ISCC%" /Q /DAppVersion=%VERSION% packaging\installer.iss || exit /b 1

echo === 3/3  Smoke tests (exe and installer)
python -m pytest -m smoke tests\smoke -v || exit /b 1

echo.
echo Release %VERSION% ready: dist\installer\SpeedTrackerSetup.exe
