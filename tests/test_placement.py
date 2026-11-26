import numpy as np
import pytest

from shapes import side_aneurysm, straight_tube
from vsw.placement import OutOfDeviceRange, PlacementError, plan_placement
from vsw.vessel import prepare_vessel


@pytest.fixture(scope="module")
def side():
    return prepare_vessel(side_aneurysm(), inlet_near=np.array([0, 0, -18]))


@pytest.mark.vmtk
def test_place_side_aneurysm(side):
    p = plan_placement(side, np.array([0, 7.0, 0]))
    assert p.neck_span[0] == pytest.approx(18 - 2.236, abs=0.3)
    assert p.neck_span[1] == pytest.approx(18 + 2.236, abs=0.3)
    assert p.device.diameter in (4.0, 4.25)          # inscribed radius can creep up next to the neck
    assert (p.s_start + p.s_end) / 2 == pytest.approx(18.0, abs=0.3)
    assert p.s_end - p.s_start >= (p.neck_span[1] - p.neck_span[0]) + 6.0 - 1e-6
    moved = plan_placement(side, np.array([0, 7.0, 0]), centre_s=17.0)
    assert (moved.s_start + moved.s_end) / 2 == pytest.approx(17.0, abs=1e-6)


@pytest.mark.vmtk
def test_wide_vessel_out_of_range():
    v = prepare_vessel(side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0), inlet_near=np.array([0, 0, -18]))
    with pytest.raises(OutOfDeviceRange) as e:
        plan_placement(v, np.array([0, 10.0, 0]))
    assert e.value.reason == "diameter"


@pytest.mark.vmtk
def test_aneurysm_near_end_out_of_range():
    v = prepare_vessel(side_aneurysm(sac_z=15.0), inlet_near=np.array([0, 0, -18]))
    with pytest.raises(OutOfDeviceRange) as e:
        plan_placement(v, np.array([0, 7.0, 15.0]))
    assert e.value.reason == "vessel end"


@pytest.mark.vmtk
def test_point_far_from_vessel():
    v = prepare_vessel(straight_tube(), inlet_near=np.array([0, 0, -30]))
    with pytest.raises(PlacementError, match="mm"):
        plan_placement(v, np.array([0, 25.0, 0]))


@pytest.mark.vmtk
def test_parent_chosen_over_branch_near_dome():
    from shapes import side_aneurysm_with_near_branch
    v = prepare_vessel(side_aneurysm_with_near_branch(), inlet_near=np.array([0, 0, -18]))
    dome = np.array([0, 7.0, 0])
    p = plan_placement(v, dome)
    assert p.path.points[-1][2] == pytest.approx(18, abs=0.5)          # the parent, not the branch to y=9
    assert p.neck_span[0] == pytest.approx(18 - 2.236, abs=0.3)
    assert p.neck_span[1] == pytest.approx(18 + 2.236, abs=0.3)


@pytest.mark.vmtk
def test_parent_chosen_over_short_twig_just_downstream():
    from shapes import side_aneurysm_with_short_twig
    from vsw.placement import locate_anchor
    v = prepare_vessel(side_aneurysm_with_short_twig(), inlet_near=np.array([0, 0, -18]))
    assert len(v.paths) == 2
    i, _ = locate_anchor(v, np.array([0, 7.0, 0]))
    assert v.paths[i].points[-1][2] == pytest.approx(40, abs=0.5)      # the parent, not the twig to x=4


@pytest.mark.vmtk
@pytest.mark.data
def test_aneurisk_0012_neck_next_to_anchor(data_dir):
    # the line-of-sight anchor sits at the rim, where the sideways ray grazes the wall (1.4 radii);
    # the opening starts 0.5 mm upstream
    from vsw.vessel import load_surface
    v = prepare_vessel(load_surface(data_dir / "models/0012.vtp"))
    from vsw.placement import estimate_neck_span, locate_anchor
    a = np.array([53.3508, 37.7388, 33.0466])   # its guess in data/aneurisk_points.csv
    i, s_a = locate_anchor(v, a)
    s0, s1 = estimate_neck_span(v, v.paths[i], a, s_a)
    assert s1 - s0 > 1.0   # (the vessel is 2.08 mm wide here, so full placement is out of device range)


@pytest.mark.vmtk
@pytest.mark.data
def test_device_sized_over_the_whole_stent(data_dir):
    # Aneurisk 0065: sized only next to the neck it got a 2.5 mm device, but the stent reaches vessel
    # about 2.9 mm wide, where its rings floated
    from vsw.vessel import load_surface
    v = prepare_vessel(load_surface(data_dir / "models/0065.vtp"))
    import csv
    row = next(r for r in csv.DictReader(open("data/aneurisk_points.csv")) if r["case_id"] == "0065")
    p = plan_placement(v, np.array([float(row[k]) for k in "xyz"]))
    covered = (p.path.s >= p.s_start) & (p.path.s <= p.s_end)
    assert p.device.diameter >= 2 * p.path.radius[covered].max() - 1e-9


@pytest.mark.vmtk
def test_too_much_taper_is_out_of_range():
    from shapes import side_aneurysm_tapered
    v = prepare_vessel(side_aneurysm_tapered(), inlet_near=np.array([0, 0, -18]))
    with pytest.raises(OutOfDeviceRange) as e:
        plan_placement(v, np.array([0, 7.0, 0]))
    assert e.value.reason == "taper"


@pytest.mark.vmtk
@pytest.mark.data
def test_sizing_ignores_the_vessel_under_the_neck(data_dir):
    # Aneurisk 0063: under its wide neck the inscribed sphere grows to 6 mm; the device must be sized to
    # the vessel, not the aneurysm (it may still be out of range for its 1 mm distal taper)
    import csv
    from vsw.vessel import load_surface
    v = prepare_vessel(load_surface(data_dir / "models/0063.vtp"))
    row = next(r for r in csv.DictReader(open("data/aneurisk_points.csv")) if r["case_id"] == "0063")
    try:
        p = plan_placement(v, np.array([float(row[k]) for k in "xyz"]))
        assert p.device.diameter <= 5.0
    except OutOfDeviceRange as e:
        assert e.reason != "diameter", str(e)


@pytest.mark.vmtk
def test_moderate_taper_within_30_percent_is_allowed():
    # Li et al. 2024 deployed braided devices up to 30% below their resting size; an end about 2.96 mm wide under a
    # 4.0 mm device (26%) is fine, though more than 1.0 mm narrower
    from shapes import side_aneurysm_tapered
    v = prepare_vessel(side_aneurysm_tapered(r_narrow=1.3), inlet_near=np.array([0, 0, -18]))
    p = plan_placement(v, np.array([0, 7.0, 0]))
    assert p.device.diameter == 4.0


@pytest.mark.vmtk
def test_opened_profile_stays_inside_the_vessel(side):
    from vsw.device import BraidedDevice
    from vsw.placement import opened_profile
    p = plan_placement(side, np.array([0, 7.0, 0]), device=BraidedDevice(4.5, 14))   # oversized for r=2
    s, pts, r = opened_profile(p, n=200)
    assert len(s) == len(pts) == len(r) == 200
    vessel_r = np.array([p.path.radius_at(x) for x in s])
    assert np.allclose(r, np.minimum(2.25, vessel_r))
    assert r.max() < 2.25           # the r=2 vessel holds it in everywhere, the opening included (the far wall)


@pytest.mark.vmtk
def test_ray_locator_is_built_once_per_vessel(side):
    from vsw.placement import _locator
    assert _locator(side) is _locator(side)
