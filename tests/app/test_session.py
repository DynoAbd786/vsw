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
