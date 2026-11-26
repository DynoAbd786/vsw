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
    assert s.completed() == Step.PLAN and s.placement.aneurysm_point is None      # a default plan, no aneurysm
    s.set_aneurysm(np.array([0, 7.0, 0]))
    assert s.placement.neck_span is not None and s.completed() == Step.PLAN
    dep = s.deploy()
    assert dep.passed and s.completed() == Step.INSPECT
    run = s.export(tmp_path / "runs")
    assert (run / "combined.vtm").exists() and (run / "metrics.json").exists()
    assert s.completed() == Step.EXPORT


def test_default_plan_after_centrelines(tmp_path):
    from vsw.app.session import Action
    s = _ready(tmp_path)
    p = s.placement
    assert p is not None and p.blocked is None and s.aneurysm_point is None
    assert p.s_end == pytest.approx(min(p.path.length / 2 + 5.0, p.path.length))
    assert s.next_action() == Action.DEPLOY


def test_out_of_range_plan_warns_but_deploys(tmp_path):
    from vsw.app.session import Action
    msgs = []
    s = _ready(tmp_path, side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0))
    s.add_listener(msgs.append)
    s.set_aneurysm(np.array([0, 10.0, 0]))
    assert "diameter" in {w.code for w in s.placement.warnings} and s.plan_error is None
    assert s.next_action() == Action.DEPLOY and s.blocked_reason(Action.DEPLOY) is None
    assert any(m.startswith("Warning: ") for m in msgs)


def test_blocked_plan_blocks_deploy_with_reason(tmp_path):
    from vsw.app.session import Action
    s = _ready(tmp_path)
    s.plan(path_index=0, far_end_s=2.0, diameter=4.5, length=20)
    assert s.placement.blocked and s.next_action() == Action.PLAN
    assert "vessel start" in s.blocked_reason(Action.DEPLOY)


def test_set_aneurysm_suggests(tmp_path):
    s = _ready(tmp_path)
    s.set_aneurysm(np.array([0, 7.0, 0]))
    p = s.placement
    assert np.allclose(p.aneurysm_point, [0, 7.0, 0], atol=0.05) and p.neck_span is not None   # snapped onto the mesh
    assert p.s_start <= p.neck_span[0] - 3.0 + 1e-6 and p.s_end >= p.neck_span[1] + 3.0 - 1e-6


def test_role_change_clears_and_announces(tmp_path):
    msgs = []
    s = _ready(tmp_path)
    s.add_listener(msgs.append)
    other = 1 - s.end_roles.index("inlet")
    s.set_end_role(other, "inlet")
    assert s.end_roles[other] == "inlet" and s.vessel is None and s.placement is None
    assert any("end labels changed" in m for m in msgs)


def test_no_inlet_blocks_find_centrelines(tmp_path):
    from vsw.app.session import Action
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    s = Session()
    s.load(src)
    assert s.end_roles.count("inlet") == 1
    for k in range(len(s.ends)):
        s.set_end_role(k, "outlet")
    assert s.blocked_reason(Action.FIND_CENTRELINES) == "Label at least one inlet and one outlet"


def test_path_change_clamps_far_end(tmp_path):
    from shapes import side_aneurysm_with_branch
    s = _ready(tmp_path, side_aneurysm_with_branch())
    lengths = [p.length for p in s.vessel.paths]
    long, short = int(np.argmax(lengths)), int(np.argmin(lengths))
    s.plan(path_index=long, far_end_s=lengths[long] - 1.0)
    s.plan(path_index=short, far_end_s=s.placement.s_end)
    assert s.placement.path_index == short and s.placement.s_end == pytest.approx(lengths[short])
    assert s.placement.blocked is None or "past the end" not in s.placement.blocked


def test_going_back_clears_later_results(tmp_path):
    s = _ready(tmp_path)
    s.set_aneurysm(np.array([0, 7.0, 0]))
    s.deploy()
    s.set_aneurysm(np.array([0, 6.9, 0.3]))
    assert s.deployment is None and s.completed() == Step.PLAN
    s.prepare(inlet=_inlet(s))
    assert s.aneurysm_point is None and s.placement.aneurysm_point is None and s.completed() == Step.PLAN


def test_load_error_leaves_session_unchanged(tmp_path):
    s = _ready(tmp_path)
    bad = tmp_path / "m.vtp"
    straight_tube().scale(0.001).save(bad)
    with pytest.raises(UnitsError):
        s.load(bad)
    assert s.surface is not None and s.vessel is not None and s.completed() == Step.PLAN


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
    assert s.next_action() == Action.DEPLOY                  # a default plan: the aneurysm is optional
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
    assert s.blocked_reason(Action.DEPLOY) is None and s.blocked_reason(Action.PICK_ANEURYSM) is None
    assert s.blocked_reason(Action.EXPORT) == "Deploy first"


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
    assert HINTS[Action.PLAN] == "Next: move the stent until it can be deployed"
    assert HINTS[Action.DEPLOY] == "Next: deploy the stent (Ctrl+D), or mark the aneurysm for a suggestion"


def test_preview_plan_changes_nothing(tmp_path):
    s = _ready(tmp_path)
    s.set_aneurysm(np.array([0, 7.0, 0]))
    before, said = s.placement, []
    s.add_listener(said.append)
    p = s.preview_plan(path_index=before.path_index, far_end_s=before.s_end - 2.0)
    assert p.s_end == pytest.approx(before.s_end - 2.0) and p.blocked is None
    assert s.placement is before and said == []
    p = s.preview_plan(path_index=before.path_index, far_end_s=1.0)    # the braid would run past the start
    assert "vessel start" in p.blocked and s.placement is before


def test_aneurysm_point_is_snapped_onto_the_wall_and_said_so(tmp_path):
    # a marker appeared in empty space beside the vessel: whatever the source, the point must lie on the wall
    msgs = []
    s = _ready(tmp_path)
    s.add_listener(msgs.append)
    s.set_aneurysm(np.array([0, 10.0, 0]))                  # 3 mm beyond the sac's dome at (0, 7, 0)
    d = np.min(np.linalg.norm(np.asarray(s.vessel.surface.points) - s.aneurysm_point, axis=1))
    assert d < 0.3 and abs(s.aneurysm_point[1] - 7.0) < 0.3
    assert any("off the vessel" in m for m in msgs)
    msgs.clear()
    s.set_aneurysm(np.array([0, 7.0, 0]))                   # on the wall: no message about moving it
    assert not any("off the vessel" in m for m in msgs)
