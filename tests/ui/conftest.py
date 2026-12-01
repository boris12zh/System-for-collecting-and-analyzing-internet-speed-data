"""UI test setup: run Qt without opening windows on screen (also works in CI)."""

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    # The offscreen platform has no font database of its own.
    os.environ.setdefault(
        "QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
    )

pytest.importorskip("PySide6.QtWidgets", reason='UI tests need: pip install -e ".[ui,ui-test]"')
