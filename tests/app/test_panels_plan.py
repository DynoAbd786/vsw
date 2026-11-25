import numpy as np
import pytest

from vsw.app.session import Step

pytestmark = pytest.mark.vmtk


def test_pick_plans_automatically(qtbot, prepared_window):
    w, fv = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    assert w.session.placement is not None and w.step_enabled(Step.DEPLOY)
    assert any(c[0] == "show_plan" and c[1][0] is not None for c in fv.calls)
    assert any(c[0] == "show_aneurysm" for c in fv.calls)


def test_out_of_range_disables_deploy_then_recovers(qtbot, prepared_window):
    w, _ = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    w.plan_panel.set_centre(1.0)                          # the stent would run off the vessel start
    assert "vessel end" in w.plan_panel.error_text() and not w.step_enabled(Step.DEPLOY)
    w.plan_panel.set_centre(18.0)
    assert w.plan_panel.error_text() == "" and w.step_enabled(Step.DEPLOY)


def test_manual_device(qtbot, prepared_window):
    w, _ = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    w.plan_panel.set_device(4.5, 14)
    assert (w.session.placement.device.diameter, w.session.placement.device.length) == (4.5, 14.0)
    w.plan_panel.set_device(None, None)                   # back to automatic sizing
    assert w.session.placement.device.diameter == 4.0


def test_suggest_uses_the_library_guess(qtbot, prepared_window):
    w, _ = prepared_window
    w.aneurysm_panel.suggest()
    assert np.linalg.norm(w.session.aneurysm_point - [0, 7.0, 0]) < 1.0
