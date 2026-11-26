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


# ---- automatic placement on a hand-made diameter profile (the surface steps are stubbed out) ------------

def _profile_vessel(monkeypatch, radius_of_s, neck=(48.0, 50.5)):
    from types import SimpleNamespace
    from vsw import placement as P
    from vsw.vessel import Path
    s = np.round(np.arange(0.0, 100.0 + 1e-9, 0.1), 6)
    path = Path(points=np.c_[np.zeros_like(s), np.zeros_like(s), s], radius=radius_of_s(s), s=s)
    monkeypatch.setattr(P, "_locator", lambda v: None)
    monkeypatch.setattr(P, "locate_anchor", lambda v, a, i=None, t=None: (0, sum(neck) / 2))
    monkeypatch.setattr(P, "estimate_neck_span", lambda v, p, a, s_a=None, t=None: neck)
    return SimpleNamespace(paths=[path]), np.array([0.0, 3.0, sum(neck) / 2])


def test_automatic_placement_slides_off_a_narrowing(monkeypatch):
    # Aneurisk 0001: centred on the opening, the far end sat on a sharp narrowing; ~0.25 mm upstream it fits
    v, a = _profile_vessel(monkeypatch, lambda s: np.where(s >= 53.6, 0.6, 1.5))
    with pytest.raises(OutOfDeviceRange) as e:
        plan_placement(v, a, centre_s=49.25)                 # a position the user chose stays where it is
    assert e.value.reason == "taper"
    p = plan_placement(v, a)
    assert p.device.diameter == 3.0
    assert p.s_end < 54.25 - 0.2                            # slid upstream of the centred position
    assert p.s_start <= 48.0 - 3.0 and p.s_end >= 50.5 + 3.0   # still covers the opening and both landing zones


def test_sizing_ignores_short_spikes_but_not_wide_sections(monkeypatch):
    # the inscribed sphere swells for ~1 mm at a branch junction or a sac edge; that is not vessel to fit
    spike = lambda s: np.where((s >= 53.0) & (s <= 53.8), 2.2, 1.5)
    v, a = _profile_vessel(monkeypatch, spike, neck=(48.0, 51.0))
    assert plan_placement(v, a).device.diameter == 3.0
    wide = lambda s: np.where((s >= 52.0) & (s <= 57.0), 2.0, 1.5)
    v, a = _profile_vessel(monkeypatch, wide, neck=(48.0, 51.0))
    assert plan_placement(v, a).device.diameter >= 4.0      # a real 4 mm section is sized for, not filtered out


def test_a_wide_spot_that_fits_is_never_smoothed_away(monkeypatch):
    # batch regression (0004, 0064, 0067): smoothing first chose one size smaller and the rings floated
    # over a real wide spot; the smoothed profile is only a fallback when nothing fits on the real one
    bulge = lambda s: np.where((s >= 52.5) & (s <= 54.5), 1.6, 1.5)
    v, a = _profile_vessel(monkeypatch, bulge, neck=(48.0, 51.0))
    assert plan_placement(v, a).device.diameter == 3.25


# ---- place by far end (user-led): warnings and blocks, never refusals ---------------------------------

def test_place_by_far_end_on_a_uniform_vessel(monkeypatch):
    from vsw.device import BraidedDevice
    from vsw.placement import place
    v, _ = _profile_vessel(monkeypatch, lambda s: np.full_like(s, 1.5))
    p = place(v, 0, far_end_s=60.0, device=BraidedDevice(3.0, 10.0))
    assert p.s_end == 60.0 and p.s_start == pytest.approx(50.0, abs=0.1) and p.warnings == () and p.blocked is None
    q = place(v, 0, far_end_s=65.0, device=BraidedDevice(3.0, 10.0))
    assert q.s_start - p.s_start == pytest.approx(5.0, abs=0.1)


def test_near_end_follows_a_narrowing(monkeypatch):
    # the braid lengthens where it opens less: the near end is walked through the vessel, not a median
    from vsw.device import BraidedDevice
    from vsw.placement import place
    v, _ = _profile_vessel(monkeypatch, lambda s: np.where(s < 55.0, 1.2, 1.5))
    p = place(v, 0, far_end_s=60.0, device=BraidedDevice(3.0, 10.0))
    assert 60.0 - p.s_start > 10.5


def test_out_of_range_is_a_warning_not_a_refusal(monkeypatch):
    from vsw.placement import place
    v, _ = _profile_vessel(monkeypatch, lambda s: np.where(s >= 58.0, 0.6, 1.5))
    p = place(v, 0, far_end_s=60.0, device=None)
    assert {w.code for w in p.warnings} == {"taper"} and p.blocked is None


def test_auto_diameter_too_wide_takes_the_largest_and_warns(monkeypatch):
    from vsw.placement import place
    v, _ = _profile_vessel(monkeypatch, lambda s: np.full_like(s, 2.7))
    p = place(v, 0, far_end_s=60.0)
    assert p.device.diameter == 5.0 and p.device.length == 10.0 and "diameter" in {w.code for w in p.warnings}


def test_blocked_past_either_end(monkeypatch):
    from vsw.device import BraidedDevice
    from vsw.placement import place
    v, _ = _profile_vessel(monkeypatch, lambda s: np.full_like(s, 1.5))
    assert "past the end" in place(v, 0, far_end_s=101.0, device=BraidedDevice(3.0, 10.0)).blocked
    assert "vessel start" in place(v, 0, far_end_s=4.0, device=BraidedDevice(3.0, 10.0)).blocked


def test_suggest_never_raises_for_anatomy(monkeypatch):
    from vsw.placement import suggest
    v, a = _profile_vessel(monkeypatch, lambda s: np.where(s >= 52.5, 0.3, 1.5))   # narrows inside the coverage: nothing fits
    p = suggest(v, a)
    assert p.blocked is None and "taper" in {w.code for w in p.warnings} and p.neck_span == (48.0, 50.5)


def test_auto_length_does_not_overshoot_when_the_far_end_is_short_of_the_opening(monkeypatch):
    # the far end is 1 mm short of the downstream landing zone: no length fixes that, so Auto must not
    # reach for the longest device (which runs past the vessel start); it covers the upstream side and warns
    from vsw.placement import place
    v, _ = _profile_vessel(monkeypatch, lambda s: np.full_like(s, 1.5))
    p = place(v, 0, far_end_s=52.5, neck_span=(40.0, 50.5))
    assert p.blocked is None and p.device.length < 35 and p.s_start <= 37.0
    assert "length" in {w.code for w in p.warnings}



def test_a_chosen_device_narrower_than_the_vessel_warns(monkeypatch):
    # review I5: only Auto warned about diameter
    from vsw.device import BraidedDevice
    from vsw.placement import place
    v, _ = _profile_vessel(monkeypatch, lambda s: np.full_like(s, 2.75))      # a 5.5 mm vessel
    p = place(v, 0, far_end_s=60.0, device=BraidedDevice(3.0, 10.0))
    assert "diameter" in {w.code for w in p.warnings}
    q = place(v, 0, far_end_s=60.0, device=BraidedDevice(5.0, 10.0))
    assert "diameter" in {w.code for w in q.warnings}                       # still wider than the largest device
