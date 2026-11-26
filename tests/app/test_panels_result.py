import numpy as np
import pytest

from vsw.app.session import Step

pytestmark = pytest.mark.vmtk


def _deployed(qtbot, w):
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    w.deploy_panel.deploy()
    qtbot.waitUntil(lambda: w.step_enabled(Step.INSPECT) and not w.busy, timeout=90000)
    w.viewer.finish_replay()


def test_deploy_inspect_export(qtbot, prepared_window, tmp_path):
    w, fv = prepared_window
    _deployed(qtbot, w)
    assert [c[0] for c in fv.calls if c[0] in ("play_expansion", "show_result")] == ["play_expansion", "show_result"]
    rows = w.inspect_panel.rows()
    assert rows and all(ok for _, ok in rows)
    w.inspect_panel.set_layer("stent", False)
    assert ("set_layer_visible", ("stent", False)) in fv.calls
    w.export_panel.export(tmp_path / "runs")
    qtbot.waitUntil(lambda: w.export_panel.last_run is not None and not w.busy, timeout=90000)
    assert (w.export_panel.last_run / "fluid.stl").exists()
    assert w.session.completed() == Step.EXPORT


def test_new_point_after_deploy_clears_result(qtbot, prepared_window):
    w, _ = prepared_window
    _deployed(qtbot, w)
    w.aneurysm_panel.pick(np.array([0, 6.9, 0.3]))
    assert not w.step_enabled(Step.INSPECT) and w.inspect_panel.rows() == []


def test_deploy_button_disabled_without_a_plan(qtbot, prepared_window):
    w, _ = prepared_window
    assert not w.deploy_panel.deploy_button.isEnabled()
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    assert w.deploy_panel.deploy_button.isEnabled()


def test_result_is_drawn_only_after_the_replay(qtbot, prepared_window):
    # review: show_result straight after play_expansion cancelled the replay before a frame was drawn
    w, fv = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    w.deploy_panel.deploy()
    qtbot.waitUntil(lambda: w.step_enabled(Step.INSPECT) and not w.busy, timeout=90000)
    names = [c[0] for c in fv.calls]
    assert "play_expansion" in names and "show_result" not in names
    fv.finish_replay()
    assert [c[0] for c in fv.calls][-1] == "show_result"


def test_armed_pick_is_disarmed_when_a_job_starts(qtbot, prepared_window):
    # review: a pick left armed could change the aneurysm while a deploy ran on the worker thread
    w, fv = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    w.aneurysm_panel._start_pick()
    assert fv.pick_callback is not None
    w.deploy_panel.deploy()
    assert fv.pick_callback is None
    before = w.session.aneurysm_point.copy()
    w.aneurysm_panel.pick(np.array([0, 6.9, 0.3]))      # a click that still arrives mid-job is ignored
    assert np.allclose(w.session.aneurysm_point, before)
    qtbot.waitUntil(lambda: not w.busy, timeout=90000)


def test_refinding_centrelines_clears_the_old_view(qtbot, prepared_window):
    w, fv = prepared_window
    _deployed(qtbot, w)
    n = len(fv.calls)
    w.ends_panel.find_centrelines()
    qtbot.waitUntil(lambda: w.step_enabled(Step.ANEURYSM) and not w.busy, timeout=60000)
    later = fv.calls[n:]
    assert ("show_aneurysm", (None,)) in later and ("show_plan", (None,)) in later
