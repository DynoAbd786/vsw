import pytest
import pyvista as pv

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


def test_replay_frame_draws_wires_and_catheter_then_the_result_replaces_them(qtbot):
    import numpy as np
    from types import SimpleNamespace
    from vsw.app.viewer import Viewer
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().show()
    v.show_vessel(straight_tube())
    wires = [np.c_[np.cos(np.linspace(0, 6, 40)), np.sin(np.linspace(0, 6, 40)), np.linspace(0, 10, 40)]]
    catheter = np.c_[np.zeros(5), np.zeros(5), np.linspace(-30, -5, 5)]
    v.show_replay_frame(wires, catheter)
    assert {"replay", "catheter"} <= v.layers()
    v.show_replay_frame(wires[:1], catheter[:3])                 # next frame: same layers, new geometry
    assert {"replay", "catheter"} <= v.layers()
    v.show_result(SimpleNamespace(stent=pv.Sphere(radius=1.0)))
    assert "stent" in v.layers() and not ({"replay", "catheter"} & v.layers())
    v.show_replay_frame(wires, catheter)
    v.show_plan(None)                                            # a new plan clears a replay frame
    assert not ({"replay", "catheter"} & v.layers())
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


def test_picking_does_not_move_the_rotation_centre(qtbot):
    # review: the pick fires on press and the app disarms it there, so the release then counted as a click
    import numpy as np
    from PySide6.QtCore import QPoint, Qt
    v = _shown(qtbot)
    got = []
    v.enable_surface_pick(lambda p: (got.append(p), v.disable_pick()))
    before = np.array(v.widget().camera.focal_point)
    x, y = _display_xy(v, (0.0, -2.0, 10.0))
    w = v.widget()
    ratio = w.devicePixelRatioF()
    qtbot.mouseClick(w, Qt.LeftButton, pos=QPoint(int(x / ratio), int(w.height() - y / ratio)))
    qtbot.waitUntil(lambda: len(got) == 1, timeout=2000)
    qtbot.wait(100)
    assert np.allclose(v.widget().camera.focal_point, before) and "focus" not in v.layers()
    v.close()


def test_result_gap_colouring_is_computed_once_per_deployment(qtbot, monkeypatch):
    # review: the replay's last frame redrew the result, recomputing the gap on every loop
    from types import SimpleNamespace
    from vsw.app.viewer import Viewer
    calls = []
    real = pv.PolyData.compute_implicit_distance
    monkeypatch.setattr(pv.PolyData, "compute_implicit_distance",
                        lambda self, *a, **k: calls.append(1) or real(self, *a, **k))
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().show()
    v.show_vessel(straight_tube())
    dep = SimpleNamespace(stent=pv.Sphere(radius=1.0))
    for _ in range(3):
        v.show_result(dep)
    assert len(calls) == 1
    v.show_result(SimpleNamespace(stent=pv.Sphere(radius=1.2)))   # a new deployment is coloured afresh
    assert len(calls) == 2
    v.close()


def test_blocked_plan_is_drawn_red(qtbot):
    import numpy as np
    from types import SimpleNamespace
    from vsw.app.viewer import Viewer
    from vsw.device import BraidedDevice
    from vsw.placement import place
    from vsw.vessel import Path
    s = np.arange(0.0, 60.0 + 1e-9, 0.1)
    v = SimpleNamespace(paths=[Path(points=np.c_[0 * s, 0 * s, s], radius=np.full_like(s, 1.5), s=s)])
    viewer = Viewer()
    qtbot.addWidget(viewer.widget())
    viewer.widget().show()
    viewer.show_plan(place(v, 0, far_end_s=30.0, device=BraidedDevice(3.0, 10.0)))
    blue = tuple(viewer._actors["plan"].prop.color)
    viewer.show_plan(place(v, 0, far_end_s=4.0, device=BraidedDevice(3.0, 10.0)))      # runs past the start
    red = tuple(viewer._actors["plan"].prop.color)
    assert red != blue and red[0] > 0.7 and red[2] < 0.3
    viewer.close()


def test_a_pick_that_misses_the_vessel_is_ignored(qtbot):
    import numpy as np
    # the aneurysm marker appeared in empty space: a click on the background still reported a point
    from PySide6.QtCore import QPoint, Qt
    v = _shown(qtbot)
    got = []
    v.enable_surface_pick(got.append)
    w = v.widget()
    qtbot.mouseClick(w, Qt.LeftButton, pos=QPoint(5, 5))          # a corner: background only
    qtbot.wait(150)
    assert got == []
    x, y = _display_xy(v, (0.0, -2.0, 10.0))
    ratio = w.devicePixelRatioF()
    qtbot.mouseClick(w, Qt.LeftButton, pos=QPoint(int(x / ratio), int(w.height() - y / ratio)))
    qtbot.waitUntil(lambda: len(got) == 1, timeout=2000)
    p = got[0]
    assert abs(np.hypot(p[0], p[1]) - 2.0) < 0.1                 # on the tube wall (r=2)
    v.close()
