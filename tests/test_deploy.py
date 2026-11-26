import numpy as np
import pytest

from helpers import fixed_placement
from vsw.deploy import (ANEURYSM_OPENING, BRANCH_OPENING, CAPPED, CONTACT, WALL, classify_openings, expand,
                        make_envelope)
from vsw.device import BraidedDevice
from vsw.field import WallField

pytestmark = pytest.mark.vmtk


def _run(vessel, dev, s0, s1):
    env = make_envelope(fixed_placement(vessel, dev, s0, s1))
    return env, expand(env, WallField(vessel.capped), dev)


def test_straight_tube_all_contact(straight_vessel):
    dev = BraidedDevice(4.5, 20.0)
    env, r = _run(straight_vessel, dev, 15, 45)
    assert r.converged and r.frames.shape[1:] == r.points.shape
    core = r.state[20:-20]
    assert (core == CONTACT).mean() > 0.99
    d, _ = WallField(straight_vessel.capped).signed_distance(r.points[20:-20].reshape(-1, 3))
    assert np.abs(d + dev.wire_radius).max() < 0.001   # every wire centre one wire radius inside the wall


def test_bent_tube_no_penetration(bent_vessel):
    dev = BraidedDevice(4.0, 20.0)
    env, r = _run(bent_vessel, dev, 8, 36)
    assert r.converged
    assert (r.state == CONTACT).mean() > 0.99
    d, _ = WallField(bent_vessel.capped).signed_distance(r.points.reshape(-1, 3))
    assert d.max() <= -dev.wire_radius + 0.002


def test_side_aneurysm_opening(side_vessel):
    dev = BraidedDevice(4.5, 12.0)
    env, r = _run(side_vessel, dev, 12, 24)
    assert r.converged
    lab = classify_openings(r, np.array([0, 7.0, 0]))
    z = r.points[..., 2]
    under_neck = (np.abs(z) < 1.5) & (r.points[..., 1] > 2.1)   # beyond the tube wall, inside the sac mouth
    assert under_neck.any() and (lab[under_neck] == ANEURYSM_OPENING).all()
    assert (r.state[under_neck] == CAPPED).all()
    assert (lab[np.abs(z) > 3.0] == WALL).all()
    d, _ = WallField(side_vessel.capped).signed_distance(r.points.reshape(-1, 3))
    assert d.max() <= -dev.wire_radius + 0.002   # including at the sharp rim of the neck


def test_branch_and_aneurysm_openings(sab_vessel):
    dev = BraidedDevice(4.5, 14.0)
    env, r = _run(sab_vessel, dev, 10, 26)
    assert r.converged
    lab = classify_openings(r, np.array([0, 7.0, 0]))
    p = r.points
    branch = (np.abs(p[..., 2] + 4) < 0.4) & (p[..., 0] > 2.1) & (np.abs(p[..., 1]) < 0.4)   # middle of the branch mouth
    sac = (np.abs(p[..., 2]) < 1.5) & (p[..., 1] > 2.1)
    assert branch.any() and (lab[branch] == BRANCH_OPENING).all()
    assert sac.any() and (lab[sac] == ANEURYSM_OPENING).all()


def test_envelope_reaches_a_full_wire_length_upstream(straight_vessel):
    # the braid is laid from the far end towards the catheter and can get longer than predicted in a
    # narrowing vessel: the envelope must reach as far upstream as a fully stretched wire could
    dev = BraidedDevice(4.0, 10.0)
    env = make_envelope(fixed_placement(straight_vessel, dev, 30, 40))
    assert env.u[0] <= max(0.0, 40 - dev.wire_length) + 0.06
    assert env.u[-1] >= 40.0


def test_floating_rings_are_not_openings(straight_vessel):
    # review C1: a device narrower than the vessel caps whole rings away from any wall; that is a floating
    # stent, not a branch opening, and must fail apposition
    from vsw.checks import check_apposition
    from vsw.braid import lay_braid
    dev = BraidedDevice(3.5, 12.0)                     # rated 3.5 mm in a 4 mm vessel
    env, r = _run(straight_vessel, dev, 20, 40)
    lab = classify_openings(r, np.array([0, 2.0, 30.0]))
    assert (lab == WALL).all()
    b = lay_braid(r.points, env.u, dev, 20.0)
    assert not check_apposition(b, WallField(straight_vessel.capped), dev, lab).passed


def test_aneurysm_opening_must_overlap_the_neck(side_vessel):
    # review I3: the patch nearest the point is only the aneurysm opening if it overlaps the neck span
    dev = BraidedDevice(4.5, 12.0)
    env, r = _run(side_vessel, dev, 12, 24)
    far_rows = (env.u >= 3) & (env.u <= 6)             # a "neck span" nowhere near the sac (s≈15.8–20.2)
    lab = classify_openings(r, np.array([0, 7.0, 0]), neck_rows=far_rows)
    assert not (lab == ANEURYSM_OPENING).any()


def test_dense_wires_do_not_cut_the_rim(side_vessel):
    # review C2: between wire vertices the straight segments cut the reflex rim of the neck
    from vsw.checks import _dense_wires
    from vsw.pipeline import finish_braid
    from vsw.braid import lay_braid
    dev = BraidedDevice(4.0, 12.0)
    env, r = _run(side_vessel, dev, 12, 24)
    f = WallField(side_vessel.capped)
    b = finish_braid(lay_braid(r.points, env.u, dev, 12.0), f, dev)
    d, _ = f.signed_distance(_dense_wires(b, 0.002))
    assert d.max() + dev.wire_radius <= 0.005


def test_open_rings_under_a_wide_neck_are_the_aneurysm():
    # 0063-like: under a fusiform bulge whole rings are open; that is the aneurysm, not a floating stent
    from shapes import fusiform
    from vsw.vessel import prepare_vessel
    v = prepare_vessel(fusiform(), inlet_near=np.array([0, 0, -18]))
    dev = BraidedDevice(4.5, 12.0)
    env, r = _run(v, dev, 12, 24)
    neck = (env.u >= 15.5) & (env.u <= 20.5)
    lab = classify_openings(r, np.array([0, 3.5, 0]), neck_rows=neck)
    assert (lab[neck] == ANEURYSM_OPENING).mean() > 0.9


def test_capped_within_reach_of_the_wall_is_contact(side_vessel):
    # a device the same size as the vessel stops at its rated radius a few µm from the wall: that is wall
    # contact, not an opening (the side_aneurysm shape has no branches)
    dev = BraidedDevice(4.0, 10.0)
    env, r = _run(side_vessel, dev, 12.66, 23.44)
    neck = (env.u >= 15.8) & (env.u <= 20.3)
    lab = classify_openings(r, np.array([0, 7.0, 0]), neck_rows=neck, field=WallField(side_vessel.capped),
                            wire_radius=dev.wire_radius)
    assert (lab == BRANCH_OPENING).sum() == 0
    assert (lab == ANEURYSM_OPENING).any()


def _ledge(points, centres):
    """Largest radius jump between neighbouring envelope points (rows and columns)."""
    r = np.linalg.norm(points - centres[:, None, :], axis=2)
    return max(np.abs(np.diff(r, axis=0)).max(), np.abs(np.diff(r, axis=1)).max())


def test_opening_is_bridged_without_a_ledge(side_vessel):
    # the stent must not balloon to its rated radius over the neck and fold back at the rim
    from vsw.deploy import bridge_openings
    dev = BraidedDevice(4.5, 12.0)                       # rated radius well above the 2 mm vessel
    env, r = _run(side_vessel, dev, 12, 24)
    f = WallField(side_vessel.capped)
    assert _ledge(r.points[40:-40], env.centres[40:-40]) > 0.1          # the ledge exists before
    b = bridge_openings(r, env, f, dev)
    assert _ledge(b.points[40:-40], env.centres[40:-40]) < 0.05
    z = b.points[..., 2]
    over_neck = (np.abs(z) < 1.0) & (b.points[..., 1] > 1.5)
    rad = np.linalg.norm(b.points - env.centres[:, None, :], axis=2)[over_neck]
    assert rad.max() < 2.1                                # spans the neck near the vessel radius
    d, _ = f.signed_distance(b.points.reshape(-1, 3))
    assert d.max() <= -dev.wire_radius + 0.002            # still inside the wall
    lab = classify_openings(b, np.array([0, 7.0, 0]), neck_rows=(env.u >= 15.8) & (env.u <= 20.3), field=f,
                            wire_radius=dev.wire_radius)
    assert (lab == ANEURYSM_OPENING).any()                # the opening is still found


def test_unsheathing_opens_the_far_end_first(straight_vessel):
    # the device leaves the microcatheter downstream end first; each ring opens as it is released
    dev = BraidedDevice(4.5, 20.0)
    env, r = _run(straight_vessel, dev, 15, 45)
    n_u = len(env.u)
    assert r.front.shape == (len(r.frames),) and r.front[0] == n_u and r.front[-1] == 0
    assert np.all(np.diff(r.front) <= 0)                                  # the front only moves upstream
    k = len(r.frames) // 4
    radius = np.linalg.norm(r.frames[k] - env.centres[:, None, :], axis=2).mean(axis=1)
    released = np.arange(n_u) >= r.front[k]
    assert 0 < released.sum() < n_u
    assert radius[~released].max() < 0.31                                 # still crimped in the catheter
    assert radius[-60:-20].mean() > 1.9          # the far end is open (tube r=2; the last 20 rings meet the cap)
    assert r.converged and (r.state[20:-20] == CONTACT).mean() > 0.99      # and the end result is unchanged


def test_rings_are_released_one_by_one_only_across_the_stent(straight_vessel):
    # review: releasing the whole upstream envelope ring by ring doubled the steps and frames for nothing
    dev = BraidedDevice(4.5, 10.0)
    env = make_envelope(fixed_placement(straight_vessel, dev, 30, 40))
    field = WallField(straight_vessel.capped)
    whole = expand(env, field, dev)
    span = expand(env, field, dev, release_span=(28.0, 40.0))
    row = lambda s: int(np.searchsorted(env.u, s))
    assert span.front[1] <= row(40.0)                          # everything downstream of the far end at once
    assert not np.any((span.front > 0) & (span.front < row(28.0) - 1))   # upstream of the span: at once too
    assert span.steps < 0.7 * whole.steps and span.converged
    assert np.allclose(span.points[row(31):row(39)], whole.points[row(31):row(39)], atol=0.002)
