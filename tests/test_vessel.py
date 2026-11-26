import numpy as np
import pytest
import pyvista as pv
from scipy.spatial import cKDTree

from shapes import bent_tube, side_branch, straight_tube
from vsw.vessel import NoOpenEndsError, UnitsError, find_open_ends, load_surface, prepare_vessel


def test_open_ends_side_branch():
    ends = find_open_ends(side_branch())
    assert len(ends) == 3
    assert ends[-1].radius == pytest.approx(0.8, abs=0.05)


def test_metres_rejected_then_scaled(tmp_path):
    p = tmp_path / "m.vtp"
    straight_tube().scale(0.001).save(p)
    with pytest.raises(UnitsError, match="--scale 1000"):
        load_surface(p)
    assert load_surface(p, scale=1000).length == pytest.approx(straight_tube().length, rel=1e-3)


@pytest.mark.vmtk
def test_prepare_bent_tube_paths():
    v = prepare_vessel(bent_tube())
    assert len(v.paths) == 1
    assert v.paths[0].length == pytest.approx(20 + np.pi * 15 / 2, rel=0.02)
    assert np.median(v.paths[0].radius) == pytest.approx(1.8, abs=0.03)


@pytest.mark.vmtk
def test_closed_surface_needs_seeds():
    closed = straight_tube().fill_holes(100).triangulate()
    with pytest.raises(NoOpenEndsError, match="--inlet-point"):
        prepare_vessel(closed)
    v = prepare_vessel(closed, seeds=(np.array([0, 0, -29.5]), [np.array([0, 0, 29.5])]))
    assert v.paths[0].length > 55


@pytest.mark.vmtk
def test_path_queries():
    v = prepare_vessel(straight_tube(), inlet_near=np.array([0, 0, -30]))
    p = v.paths[0]
    assert p.point_at(10.0)[2] == pytest.approx(p.points[0][2] + 10.0, abs=0.05)
    assert np.allclose(p.tangent_at(10.0), [0, 0, 1], atol=0.01)
    assert p.radius_at(30.0) == pytest.approx(2.0, abs=0.03)
    s, d = p.project(np.array([0, 5.0, 0]))
    assert s == pytest.approx(-p.points[0][2], abs=0.1) and d == pytest.approx(5.0, abs=0.05)


@pytest.mark.vmtk
@pytest.mark.data
def test_aneurisk_0001_matches_reference(data_dir):
    v = prepare_vessel(load_surface(data_dir / "models/0001.vtp"))
    ref = pv.read(data_dir / "centerlines/0001.vtp")
    assert len(v.ends) == 8 and len(v.paths) == 7
    d, _ = cKDTree(ref.points).query(v.centrelines.points)
    assert d.mean() < 0.1


@pytest.mark.vmtk
def test_two_inlets_give_a_path_per_inlet_and_outlet():
    from shapes import h_vessel
    from vsw.vessel import find_open_ends
    s = h_vessel()
    ends = find_open_ends(s)
    assert len(ends) == 4
    roles = ["inlet" if e.centre[2] < 0 else "outlet" for e in ends]
    v = prepare_vessel(s, roles=roles)
    assert v.roles == roles and len(v.paths) == 4
    pairs = sorted(zip(v.path_inlet, v.path_outlet))
    assert pairs == sorted((i, o) for i in range(4) if roles[i] == "inlet" for o in range(4) if roles[o] == "outlet")
    for p, i in zip(v.paths, v.path_inlet):
        assert np.linalg.norm(p.points[0] - ends[i].centre) < 1.0          # each path starts at its own inlet
    for p, o in zip(v.paths, v.path_outlet):
        assert np.linalg.norm(p.points[-1] - ends[o].centre) < 1.0


@pytest.mark.vmtk
def test_capped_surface_keeps_cap_ids(straight_vessel):
    ids = np.asarray(straight_vessel.capped.cell_data["CellEntityIds"])
    assert set(np.unique(ids).tolist()) == {1} | set(straight_vessel.cap_end)
    assert sorted(straight_vessel.cap_end.values()) == [0, 1]


def test_roles_need_an_inlet_and_an_outlet():
    with pytest.raises(ValueError, match="at least one inlet and one outlet"):
        prepare_vessel(straight_tube(), roles=["outlet", "outlet"])


def test_default_roles_from_several_inlet_points():
    from shapes import h_vessel
    from vsw.vessel import default_roles
    ends = find_open_ends(h_vessel())
    near = np.array([[-6.0, 0, -15.0], [6.0, 0, -15.0]])
    roles = default_roles(ends, near)
    assert sorted(e.centre[2] < 0 for e, r in zip(ends, roles) if r == "inlet") == [True, True]
    assert roles.count("outlet") == 2
