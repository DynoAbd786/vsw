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


def _shown(qtbot):
    from vsw.app.viewer import Viewer
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().resize(600, 400)
    v.widget().show()
    v.show_vessel(straight_tube())
    v.widget().view_xz()
    qtbot.wait(200)
    return v


def _display_xy(v, p):
    ren = v.widget().renderer
    ren.SetWorldPoint(*p, 1.0)
    ren.WorldToDisplay()
    x, y, _ = ren.GetDisplayPoint()
    return int(round(x)), int(round(y))


def test_click_on_the_vessel_sets_the_rotation_centre(qtbot):
    # the original app's control: click a point, the view rotates about it
    import numpy as np
    v = _shown(qtbot)
    cam = v.widget().camera
    direction, distance = np.array(cam.direction), cam.distance
    v._click_at(*_display_xy(v, (0.0, -2.0, 10.0)))        # the near wall (r=2) at z=10, facing the camera
    f = np.array(cam.focal_point)
    assert abs(f[2] - 10.0) < 0.5 and abs(np.hypot(f[0], f[1]) - 2.0) < 0.1   # a wall point near z=10
    assert np.allclose(cam.direction, direction, atol=1e-6) and cam.distance == pytest.approx(distance)
    assert "focus" in v.layers()
    v.close()


def test_click_while_picking_does_not_move_the_camera(qtbot):
    import numpy as np
    v = _shown(qtbot)
    v.enable_surface_pick(lambda p: None)
    before = np.array(v.widget().camera.focal_point)
    v._click_at(*_display_xy(v, (0.0, -2.0, 10.0)))
    assert np.allclose(v.widget().camera.focal_point, before) and "focus" not in v.layers()
    v.close()


def test_click_on_empty_space_changes_nothing(qtbot):
    import numpy as np
    v = _shown(qtbot)
    before = np.array(v.widget().camera.focal_point)
    v._click_at(2, 2)                                      # a corner: background
    assert np.allclose(v.widget().camera.focal_point, before)
    v.close()


def test_real_mouse_click_sets_the_rotation_centre(qtbot):
    import numpy as np
    from PySide6.QtCore import QPoint, Qt
    v = _shown(qtbot)
    x, y = _display_xy(v, (0.0, -2.0, 10.0))
    w = v.widget()
    ratio = w.devicePixelRatioF()
    pos = QPoint(int(x / ratio), int(w.height() - y / ratio))   # VTK counts pixels from the bottom
    qtbot.mouseClick(w, Qt.LeftButton, pos=pos)
    qtbot.waitUntil(lambda: "focus" in v.layers(), timeout=2000)
    assert abs(np.array(w.camera.focal_point)[2] - 10.0) < 0.5
    v.close()
