import numpy as np
import pytest

from conftest import fixed_placement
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


def test_envelope_reaches_a_full_wire_length(straight_vessel):
    # a braid in a narrowing vessel can get longer than predicted; the envelope must reach as far as a
    # fully stretched wire could (or the vessel end)
    dev = BraidedDevice(4.0, 10.0)
    env = make_envelope(fixed_placement(straight_vessel, dev, 10, 20))
    path_len = straight_vessel.paths[0].length
    assert env.u[-1] >= min(path_len, 10 + dev.wire_length) - 0.06
