# PyInstaller build definition for SpeedTracker.exe (US07).
#
# Build with scripts\build_installer.bat, or directly from the project folder:
#   python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\speed_tracker.spec
# Result: dist\SpeedTracker\SpeedTracker.exe (one folder, packaged by installer.iss).
# Needs: pip install -e ".[measurement,ui,build]"

from pathlib import Path

ROOT = Path(SPECPATH).parent  # noqa: F821 - SPECPATH is provided by PyInstaller
ICON = ROOT / "packaging" / "assets" / "icon.ico"

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    # speedtest-cli is imported lazily (importlib), so PyInstaller cannot see it.
    hiddenimports=["speedtest"],
    datas=[(str(ROOT / "src" / "speed_tracker" / "ui" / "icon.ico"), "speed_tracker/ui")],
    excludes=["tkinter", "pytest", "pytestqt", "mypy", "ruff"],
    noarchive=False,
)

# Without speedtest-cli the .exe would start but every speed test would fail,
# so refuse to build instead of shipping a broken application.
if not any(entry[0] == "speedtest" for entry in a.pure):
    raise SystemExit(
        'speedtest-cli is missing from the build environment: pip install -e ".[measurement]"'
    )

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SpeedTracker",
    icon=str(ICON),
    console=False,  # windowed application: no console window
    upx=False,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    name="SpeedTracker",
    upx=False,
)
