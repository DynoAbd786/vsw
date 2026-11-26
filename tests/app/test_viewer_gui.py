import pytest

from shapes import straight_tube

pytestmark = pytest.mark.gui


def test_real_viewer_draws_a_vessel(qtbot):
    from vsw.app.viewer import Viewer
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().show()
    v.show_vessel(straight_tube())
    qtbot.wait(300)
    assert v.widget().isVisible() and "vessel" in v.layers()
    v.close()


def test_end_markers_do_not_pile_up(qtbot):
    # review: add_point_labels makes a second "points" actor that was never removed
    import numpy as np
    from vsw.app.viewer import Viewer
    from vsw.vessel import OpenEnd
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().show()
    v.show_vessel(straight_tube())
    ends = [OpenEnd(np.array([0, 0, -30.0]), 2.0), OpenEnd(np.array([0, 0, 30.0]), 2.0)]
    v.show_ends(ends, 0)
    n = v.widget().renderer.GetActors().GetNumberOfItems()
    for inlet in (1, 0, 1):
        v.show_ends(ends, inlet)
    assert v.widget().renderer.GetActors().GetNumberOfItems() == n
    v.close()


def test_replay_runs_to_the_end_then_shows_the_result(qtbot):
    import numpy as np
    from vsw.app.viewer import Viewer
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().show()
    frames = np.stack([np.stack(np.broadcast_arrays(r * np.cos(np.linspace(0, 6.28, 8, endpoint=False))[None, :],
                                                    r * np.sin(np.linspace(0, 6.28, 8, endpoint=False))[None, :],
                                                    np.arange(5.0)[:, None]), axis=-1) for r in (0.5, 1.0, 1.5)])
    finished = []
    v.play_expansion(frames, interval_ms=10, on_finished=lambda: finished.append(1))
    assert "envelope" in v.layers()
    qtbot.waitUntil(lambda: finished == [1], timeout=2000)
    v.close()


def test_viewer_applies_remembered_visibility(qtbot):
    from vsw.app.viewer import Viewer
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().show()
    v.set_layer_visible("vessel", False)
    v.show_vessel(straight_tube())
    assert v.layer_visible("vessel") is False and not v._actors["vessel"].GetVisibility()
    v.frame("vessel")
    v.set_opacity("vessel", 0.8)
    v.close()


def test_replay_stops_when_the_plan_changes(qtbot):
    import numpy as np
    from vsw.app.viewer import Viewer
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().show()
    frames = np.zeros((20, 3, 8, 3)) + np.arange(8)[None, None, :, None]
    finished = []
    v.play_expansion(frames, interval_ms=20, on_finished=lambda: finished.append(1))
    v.show_plan(None)
    qtbot.wait(800)
    assert finished == [] and "envelope" not in v.layers()
    v.close()


def test_f_frames_even_when_the_3d_view_has_focus(qtbot, tmp_path):
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtTest import QTest
    from vsw.app.hybrid import HybridWindow
    from vsw.app.session import Session
    from vsw.app.viewer import Viewer
    w = HybridWindow(Session(), Viewer(), settings=QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    qtbot.addWidget(w)
    w.show()
    framed = []
    w.viewer.frame = lambda name: framed.append(name)
    w.viewer.widget().setFocus()
    QTest.keyClick(w.viewer.widget(), Qt.Key_F)
    assert framed == ["vessel"]
