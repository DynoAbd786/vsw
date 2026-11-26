import numpy as np
import pytest

from shapes import side_aneurysm, straight_tube
from vsw.app.session import Session, Step
from vsw.vessel import UnitsError

pytestmark = pytest.mark.vmtk


def _inlet(s):
    return int(np.argmin([np.linalg.norm(e.centre - [0, 0, -18]) for e in s.ends]))


def _ready(tmp_path, shape=None):
    src = tmp_path / "v.vtp"
    (shape if shape is not None else side_aneurysm()).save(src)
    s = Session()
    s.load(src)
    s.prepare(inlet=_inlet(s))
    return s


def test_full_workflow(tmp_path):
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    s = Session()
    assert s.completed() is None
    s.load(src)
    assert s.completed() == Step.LOAD and len(s.ends) == 2
    s.prepare(inlet=_inlet(s))
    assert s.completed() == Step.ENDS
    s.set_aneurysm(np.array([0, 7.0, 0]))
    assert s.placement is not None and s.completed() == Step.PLAN
    dep = s.deploy()
    assert dep.passed and s.completed() == Step.INSPECT
    run = s.export(tmp_path / "runs")
    assert (run / "combined.vtm").exists() and (run / "metrics.json").exists()
    assert s.completed() == Step.EXPORT


def test_out_of_range_plan_sets_error(tmp_path):
    s = _ready(tmp_path, side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0))
    s.set_aneurysm(np.array([0, 10.0, 0]))
    assert s.placement is None and "devices treat" in s.plan_error
    assert s.completed() == Step.ANEURYSM


def test_going_back_clears_later_results(tmp_path):
    s = _ready(tmp_path)
    s.set_aneurysm(np.array([0, 7.0, 0]))
    s.deploy()
    s.set_aneurysm(np.array([0, 6.9, 0.3]))
    assert s.deployment is None and s.completed() == Step.PLAN
    s.prepare(inlet=_inlet(s))
    assert s.placement is None and s.aneurysm_point is None and s.completed() == Step.ENDS


def test_load_error_leaves_session_unchanged(tmp_path):
    s = _ready(tmp_path)
    bad = tmp_path / "m.vtp"
    straight_tube().scale(0.001).save(bad)
    with pytest.raises(UnitsError):
        s.load(bad)
    assert s.surface is not None and s.vessel is not None and s.completed() == Step.ENDS


def test_device_needs_both_sizes(tmp_path):
    s = _ready(tmp_path)
    s.set_aneurysm(np.array([0, 7.0, 0]))
    with pytest.raises(ValueError):
        s.plan(diameter=4.0)


def test_next_action_walks_the_workflow(tmp_path):
    from vsw.app.session import Action
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    s = Session()
    assert s.next_action() == Action.OPEN
    s.load(src)
    assert s.next_action() == Action.FIND_CENTRELINES
    s.prepare(inlet=_inlet(s))
    assert s.next_action() == Action.PICK_ANEURYSM
    s.set_aneurysm(np.array([0, 7.0, 0]))
    assert s.next_action() == Action.DEPLOY
    s.deploy()
    assert s.next_action() == Action.EXPORT
    s.export(tmp_path / "runs")
    assert s.next_action() == Action.DONE


def test_blocked_reasons(tmp_path):
    from vsw.app.session import Action
    s = Session()
    assert s.blocked_reason(Action.OPEN) is None
    assert s.blocked_reason(Action.FIND_CENTRELINES) == "Load a vessel first"
    assert s.blocked_reason(Action.DEPLOY) == "Load a vessel first"     # always the first missing step
    s = _ready(tmp_path)
    assert s.blocked_reason(Action.DEPLOY) == "Mark the aneurysm first"
    assert s.blocked_reason(Action.EXPORT) == "Mark the aneurysm first"
    s = _ready(tmp_path, side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0))
    s.set_aneurysm(np.array([0, 10.0, 0]))
    assert s.next_action() == Action.PLAN
    assert s.blocked_reason(Action.DEPLOY).startswith("No device fits this plan:")


def test_clearing_is_announced(tmp_path):
    msgs = []
    s = _ready(tmp_path)
    s.add_listener(msgs.append)
    s.set_aneurysm(np.array([0, 7.0, 0]))
    s.deploy()
    s.prepare(inlet=_inlet(s))
    assert any(m.startswith("Cleared") and "deployment" in m and "aneurysm point" in m for m in msgs)
    assert any("Deployed" in m for m in msgs)


def test_hints_cover_every_action():
    from vsw.app.session import HINTS, Action
    assert set(HINTS) == set(Action) and HINTS[Action.OPEN] == "Next: open a vessel (Ctrl+O)"


def test_preview_plan_changes_nothing(tmp_path):
    s = _ready(tmp_path)
    s.set_aneurysm(np.array([0, 7.0, 0]))
    before, said = s.placement, []
    s.add_listener(said.append)
    centre = (before.s_start + before.s_end) / 2
    p, err = s.preview_plan(path_index=before.path_index, centre_s=centre - 2.0)
    assert err is None and (p.s_start + p.s_end) / 2 == pytest.approx(centre - 2.0)
    assert s.placement is before and said == []
    p, err = s.preview_plan(path_index=before.path_index, centre_s=1.0)   # runs off the vessel start
    assert p is None and "vessel end" in err and s.plan_error is None
