import os
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parent))  # fake_viewer (appended: must not shadow tests/)

# Qt fixes its platform once per process: widget tests run offscreen unless VSW_GUI=1, which runs every
# app test (including `gui` ones) on the real desktop.
GUI = os.environ.get("VSW_GUI") == "1"
if not GUI:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QT_API", "pyside6")


def pytest_runtest_setup(item):
    if item.get_closest_marker("gui") and not GUI:
        pytest.skip("needs the real desktop: run with VSW_GUI=1")


@pytest.fixture
def prepared_window(qtbot, tmp_path):
    """A window with side_aneurysm() loaded and its centrelines found through the panels."""
    import numpy as np
    from fake_viewer import FakeViewer
    from shapes import side_aneurysm
    from vsw.app.session import Session, Step
    from vsw.app.window import MainWindow
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    fv = FakeViewer()
    w = MainWindow(Session(), fv)
    qtbot.addWidget(w)
    w.load_panel.open_path(src)
    qtbot.waitUntil(lambda: w.step_enabled(Step.ENDS) and not w.busy, timeout=20000)
    w.ends_panel.choose_inlet_near(np.array([0, 0, -18.0]))
    w.ends_panel.find_centrelines()
    qtbot.waitUntil(lambda: w.step_enabled(Step.ANEURYSM) and not w.busy, timeout=60000)
    return w, fv


@pytest.fixture
def hybrid(qtbot, tmp_path):
    """A fresh HybridWindow with a FakeViewer and throwaway settings."""
    from PySide6.QtCore import QSettings
    from fake_viewer import FakeViewer
    from vsw.app.hybrid import HybridWindow
    from vsw.app.session import Session
    fv = FakeViewer()
    w = HybridWindow(Session(), fv, settings=QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    qtbot.addWidget(w)
    return w, fv


@pytest.fixture
def prepared_hybrid(qtbot, tmp_path, hybrid):
    """HybridWindow with side_aneurysm() loaded and its centrelines found through the Vessel tab."""
    import numpy as np
    from shapes import side_aneurysm
    from vsw.app.session import Action
    w, fv = hybrid
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    w.vessel_tab.load.open_path(src)
    qtbot.waitUntil(lambda: w.session.next_action() == Action.FIND_CENTRELINES and not w.busy, timeout=20000)
    w.vessel_tab.ends.choose_inlet_near(np.array([0, 0, -18.0]))
    w.vessel_tab.ends.find_centrelines()
    qtbot.waitUntil(lambda: w.session.next_action() == Action.PICK_ANEURYSM and not w.busy, timeout=60000)
    return w, fv
