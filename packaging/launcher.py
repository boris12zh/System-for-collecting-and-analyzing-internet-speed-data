"""Entry point of the packaged SpeedTracker.exe (PyInstaller, US07).

The .exe is a windowed application, so it has no console of its own. When it is
started without redirected output (double-click), give print() a harmless
target instead of crashing; when started with redirected output (scripts,
smoke tests), command-line commands such as ``init-db`` print normally.
"""

import os
import sys

from speed_tracker.__main__ import main

if __name__ == "__main__":
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    raise SystemExit(main())
