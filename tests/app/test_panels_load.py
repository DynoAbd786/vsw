import numpy as np
import pytest
from PySide6.QtWidgets import QMessageBox

from fake_viewer import FakeViewer
from shapes import side_aneurysm, straight_tube
from vsw.app.session import Session, Step
from vsw.app.window import MainWindow


@pytest.mark.vmtk
def test_load_and_prepare_via_panels(qtbot, tmp_path):
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    fv = FakeViewer()
    w = MainWindow(Session(), fv)
    qtbot.addWidget(w)
    w.load_panel.open_path(src)
    qtbot.waitUntil(lambda: w.step_enabled(Step.ENDS) and not w.busy, timeout=20000)
    assert [c[0] for c in fv.calls if c[0] != "disable_pick"][0] == "show_vessel"
    assert w.ends_panel.row_count() == 2
    w.ends_panel.choose_inlet_near(np.array([0, 0, -18.0]))
    w.ends_panel.find_centrelines()
    qtbot.waitUntil(lambda: w.step_enabled(Step.ANEURYSM) and not w.busy, timeout=60000)
    assert any(c[0] == "show_centrelines" for c in fv.calls)
    assert np.allclose(w.session.ends[w.session.inlet].centre[2], -18, atol=0.5)


def test_load_error_is_shown_and_app_stays_usable(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    p = tmp_path / "m.vtp"
    straight_tube().scale(0.001).save(p)
    w = MainWindow(Session(), FakeViewer())
    qtbot.addWidget(w)
    w.load_panel.open_path(p)
    qtbot.waitUntil(lambda: not w.busy, timeout=10000)
    assert "--scale 1000" in w.last_error and not w.step_enabled(Step.ENDS)
    w.load_panel.set_scale(1000)
    w.load_panel.open_path(p)
    qtbot.waitUntil(lambda: w.step_enabled(Step.ENDS), timeout=10000)
