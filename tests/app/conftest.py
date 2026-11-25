import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))  # fake_viewer

# Qt fixes its platform once per process: widget tests run offscreen unless VSW_GUI=1, which runs every
# app test (including `gui` ones) on the real desktop.
GUI = os.environ.get("VSW_GUI") == "1"
if not GUI:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QT_API", "pyside6")


def pytest_runtest_setup(item):
    if item.get_closest_marker("gui") and not GUI:
        pytest.skip("needs the real desktop: run with VSW_GUI=1")
