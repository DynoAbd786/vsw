import numpy as np
import pytest

from vsw.app.session import Action

pytestmark = pytest.mark.vmtk


def _pick(w):
    w.vessel_tab.aneurysm.pick(np.array([0, 7.0, 0]))


def test_pick_plans_and_moves_to_the_stent_tab(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _pick(w)
    assert w.tabs.currentWidget() is w.stent_tab
    assert w.actions[Action.DEPLOY].isEnabled() and w.actions[Action.DEPLOY].font().bold()
    assert any(c[0] == "show_plan" and c[1][0] is not None for c in fv.calls)


def test_device_line_shows_the_stent_parameters(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    _pick(w)
    line = w.stent_tab.device.params_label.text()
    assert "48 wires × 30 µm" in line and "70°" in line and "8%" in line


def test_out_of_range_goes_to_banner_and_reason(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    _pick(w)
    w.stent_tab.placement.set_centre(1.0)                 # the stent would run off the vessel start
    assert "vessel end" in w.banner.text() and "vessel end" in w.stent_tab.deploy.reason_label.text()
    assert not w.actions[Action.DEPLOY].isEnabled()
    w.stent_tab.placement.set_centre(18.0)
    assert w.banner.text() == "" and w.actions[Action.DEPLOY].isEnabled()


def test_manual_device_and_back_to_auto(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    _pick(w)
    w.stent_tab.device.set_device(4.5, 14)
    assert (w.session.placement.device.diameter, w.session.placement.device.length) == (4.5, 14.0)
    w.stent_tab.device.set_device(None, None)
    assert w.session.placement.device.diameter == 4.0


def test_result_is_drawn_only_after_the_replay(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _pick(w)
    w.run_action(Action.DEPLOY)
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    assert "show_result" not in [c[0] for c in fv.calls]
    fv.finish_replay()
    assert fv.calls[-1][0] == "show_result"
    assert w.actions[Action.EXPORT].font().bold()


def test_armed_pick_is_disarmed_when_deploy_starts(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _pick(w)
    w.vessel_tab.aneurysm.start_pick()
    w.stent_tab.deploy.deploy()
    assert fv.pick_callback is None
    before = w.session.aneurysm_point.copy()
    w.vessel_tab.aneurysm.pick(np.array([0, 6.9, 0.3]))
    assert np.allclose(w.session.aneurysm_point, before)
    qtbot.waitUntil(lambda: not w.busy, timeout=90000)


def test_deploy_explains_why_it_is_disabled(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    assert w.stent_tab.deploy.reason_label.text() == "Mark the aneurysm first"
    assert not w.stent_tab.deploy.body.isEnabled()


def test_replay_never_draws_a_stale_stent(qtbot, prepared_hybrid):
    # review: a replay still running when the plan changed drew the old stent back when it finished
    w, fv = prepared_hybrid
    _pick(w)
    w.stent_tab.deploy.deploy()
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    w.vessel_tab.aneurysm.pick(np.array([0, 6.9, 0.3]))    # mid-replay: the deployment is cleared
    n = len(fv.calls)
    fv.finish_replay()
    assert "show_result" not in [c[0] for c in fv.calls[n:]]
