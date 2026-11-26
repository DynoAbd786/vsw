import os

import numpy as np
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QGuiApplication

from shapes import side_aneurysm
from vsw.app.session import Action, Session

pytestmark = [pytest.mark.gui, pytest.mark.vmtk]


def test_follow_the_hints_on_the_desktop(qtbot, tmp_path):
    from vsw.app.hybrid import HybridWindow
    from vsw.app.viewer import Viewer
    if os.environ.get("WAYLAND_DISPLAY"):
        assert QGuiApplication.platformName() == "wayland"     # a native Wayland window, not XWayland
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    w = HybridWindow(Session(), Viewer(), settings=QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    qtbot.addWidget(w)
    w.show()
    assert w.session.next_action() == Action.OPEN
    w.handle_drop([src])
    qtbot.waitUntil(lambda: w.session.next_action() == Action.FIND_CENTRELINES and not w.busy, timeout=20000)
    w.vessel_tab.ends.choose_inlet_near(np.array([0, 0, -18.0]))
    w.run_action(Action.FIND_CENTRELINES)
    qtbot.waitUntil(lambda: w.session.next_action() == Action.PICK_ANEURYSM and not w.busy, timeout=60000)
    w.vessel_tab.aneurysm.pick(np.array([0, 7.0, 0]))
    assert w.session.next_action() == Action.DEPLOY
    w.run_action(Action.DEPLOY)
    qtbot.waitUntil(lambda: w.session.next_action() == Action.EXPORT and not w.busy, timeout=90000)
    qtbot.waitUntil(lambda: "stent" in w.viewer.layers(), timeout=10000)       # the replay ran, then the result
    assert all(ok for _, ok in w.results_tab.rows())
    w.results_tab.export_group.folder.setText(str(tmp_path / "runs"))
    w.run_action(Action.EXPORT)
    qtbot.waitUntil(lambda: w.session.next_action() == Action.DONE and not w.busy, timeout=60000)
    assert w.next_label.text() == "Done: results exported"
    shot = tmp_path / "app.png"
    w.viewer.screenshot(shot)
    assert shot.stat().st_size > 10_000
