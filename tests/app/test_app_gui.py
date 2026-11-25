import os

import numpy as np
import pytest
from PySide6.QtGui import QGuiApplication

from shapes import side_aneurysm
from vsw.app.session import Session, Step
from vsw.app.window import MainWindow

pytestmark = [pytest.mark.gui, pytest.mark.vmtk]


def test_whole_workflow_on_the_desktop(qtbot, tmp_path):
    from vsw.app.viewer import Viewer
    if os.environ.get("WAYLAND_DISPLAY"):
        assert QGuiApplication.platformName() == "wayland"     # a native Wayland window, not XWayland
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    w = MainWindow(Session(), Viewer())
    qtbot.addWidget(w)
    w.show()
    w.load_panel.open_path(src)
    qtbot.waitUntil(lambda: w.step_enabled(Step.ENDS) and not w.busy, timeout=20000)
    w.ends_panel.choose_inlet_near(np.array([0, 0, -18.0]))
    w.ends_panel.find_centrelines()
    qtbot.waitUntil(lambda: w.step_enabled(Step.ANEURYSM) and not w.busy, timeout=60000)
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    w.deploy_panel.deploy()
    qtbot.waitUntil(lambda: w.step_enabled(Step.INSPECT) and not w.busy, timeout=90000)
    qtbot.wait(1500)                                            # let the expansion replay run
    assert all(ok for _, ok in w.inspect_panel.rows())
    shot = tmp_path / "app.png"
    w.viewer.screenshot(shot)
    assert shot.stat().st_size > 10_000
