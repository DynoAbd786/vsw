import dataclasses

import numpy as np
import pytest
import pyvista as pv

from helpers import cylinder_points
from vsw.braid import lay_braid
from vsw.checks import (check_apposition, check_converged, check_no_penetration, check_outputs, check_spacing,
                        check_wire_lengths, metal_coverage)
from vsw.deploy import ANEURYSM_OPENING, WALL, ExpansionResult
from vsw.device import BraidedDevice
from vsw.export import fluid_solid, stent_mesh
from vsw.field import WallField


def _fresh(b):
    return dataclasses.replace(b, wires=[w.copy() for w in b.wires])


@pytest.fixture(scope="module")
def cyl_base():
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(dev.rated_envelope_radius - 0.0006, 30.0)
    b = lay_braid(pts, u, dev, 5.0)                                     # braid on z ∈ [5, 25]
    vessel = pv.Cylinder(center=(0, 0, 15), direction=(0, 0, 1), radius=2.0, height=40, resolution=128).triangulate()
    return b, WallField(vessel), dev, np.full(pts.shape[:2], WALL, np.int8), pts, vessel


@pytest.fixture
def cyl(cyl_base):
    b, f, dev, labels, _, _ = cyl_base
    return _fresh(b), f, dev, labels


def test_clean_braid_passes(cyl):
    b, f, dev, labels = cyl
    assert check_no_penetration(b, f, dev).passed
    assert check_apposition(b, f, dev, labels).passed
    assert check_wire_lengths(b, dev).passed and check_spacing(b).passed


def test_penetration_detected(cyl):
    b, f, dev, _ = cyl
    b.wires[3][100] *= np.array([1.02, 1.02, 1.0])   # push one point ~0.04 mm out radially
    c = check_no_penetration(b, f, dev)
    assert not c.passed and c.value > 0.02


def test_floating_wire_detected(cyl):
    b, f, dev, labels = cyl
    b.wires[5][:, :2] *= 0.85                          # whole wire pulled 0.3 mm inward
    assert not check_apposition(b, f, dev, labels).passed


def test_stretched_wire_detected(cyl):
    b, f, dev, _ = cyl
    b.wires[0] = b.wires[0] * np.array([1, 1, 1.2])   # +20 % axially ≈ +2.5 % wire length at 70°
    assert not check_wire_lengths(b, dev).passed


def test_bunched_wires_detected(cyl):
    b, f, dev, _ = cyl
    b.wires[1] = b.wires[0] + np.array([0.0, 0.0, 0.01])            # wire 1 lies on top of wire 0
    assert not check_spacing(b).passed


def test_coverage_rated_cylinder(cyl_base):
    b, _, dev, _, pts, _ = cyl_base
    u = np.linspace(0, 30, pts.shape[0])
    labels = np.where(((u >= 7) & (u <= 23))[:, None], ANEURYSM_OPENING, WALL).astype(np.int8)
    labels = np.broadcast_to(labels, pts.shape[:2]).copy()
    assert metal_coverage(b, pts, labels, dev) == pytest.approx(0.309, abs=0.03)
    assert metal_coverage(b, pts, np.full(pts.shape[:2], WALL, np.int8), dev) is None


def test_converged_and_outputs(cyl_base):
    b, _, dev, _, pts, vessel = cyl_base
    res = ExpansionResult(points=pts, state=np.zeros(pts.shape[:2], np.int8), converged=True, steps=300,
                          seconds=0.1, frames=pts[None].astype(np.float32))
    assert check_converged(res).passed
    assert not check_converged(dataclasses.replace(res, converged=False)).passed
    assert check_outputs(stent_mesh(b, dev), fluid_solid(vessel, b, dev), None).passed
    bad = check_outputs(stent_mesh(b, dev), None, "boolean failed")
    assert not bad.passed and "boolean failed" in bad.detail


def test_apposition_fails_when_no_wire_touches_the_wall(cyl):
    b, f, dev, labels = cyl
    assert not check_apposition(b, f, dev, np.full(labels.shape, 2, np.int8)).passed   # all "branch"



def test_aneurysm_opening_check():
    from vsw.checks import check_aneurysm_opening
    assert not check_aneurysm_opening(np.zeros((5, 8), np.int8)).passed
    assert check_aneurysm_opening(np.full((5, 8), ANEURYSM_OPENING, np.int8)).passed


def test_gaps_right_next_to_an_opening_are_not_scored(cyl_base):
    # wires lift off a little at the rim of an opening; only gaps further than 0.5 mm from it count
    b, f, dev, labels, pts, _ = cyl_base
    lab = labels.copy()
    lab[300:320, 0:6] = ANEURYSM_OPENING                       # a small opening patch around z≈20, v≈0
    patch = pts[300:320, 0:6].reshape(-1, 3)
    for dist, expect in [(0.3, True), (1.5, False)]:
        bb = _fresh(b)
        best = None
        for wi, w in enumerate(bb.wires):                      # the wire vertex closest to `dist` from the opening
            d = np.min(np.linalg.norm(w[:, None, :] - patch[None], axis=2), axis=1)
            k = int(np.argmin(np.abs(d - dist)))
            if best is None or abs(d[k] - dist) < best[0]:
                best = (abs(d[k] - dist), wi, k)
        _, wi, k = best
        bb.wires[wi][k, :2] *= 0.9                             # lift it 0.2 mm off the wall
        assert check_apposition(bb, f, dev, lab, envelope_points=pts).passed is expect


def test_kinked_wire_detected(cyl):
    from vsw.checks import check_kinks
    b, f, dev, _ = cyl
    assert check_kinks(b, dev).passed
    w = b.wires[7]
    w[201] = w[201] + np.array([0, 0, 0.3])                # a 0.3 mm jog along the axis
    assert not check_kinks(b, dev).passed


def test_kink_limit_comes_from_the_wire(cyl):
    # the sharpest allowed bend follows from the wire: minimum bend radius = wire radius / max strain
    import dataclasses
    import math
    from vsw.checks import check_kinks
    b, f, dev, _ = cyl
    assert dev.min_bend_radius == pytest.approx(0.015 / 0.08)
    assert check_kinks(b, dev).limit == pytest.approx(math.degrees(0.1 / dev.min_bend_radius))   # ≈ 30.6°
    thick = dataclasses.replace(dev, wire_diameter=0.060)
    assert check_kinks(b, thick).limit == pytest.approx(check_kinks(b, dev).limit / 2)
    stiff = dataclasses.replace(dev, max_wire_strain=0.04)
    assert check_kinks(b, stiff).limit == pytest.approx(check_kinks(b, dev).limit / 2)


def test_tool_and_finding_kinds(cyl_base):
    from vsw.checks import check_kinks
    b, f, dev, labels, pts, _ = cyl_base
    res = ExpansionResult(points=pts, state=np.zeros(pts.shape[:2], np.int8), converged=True, steps=300,
                          seconds=0.1, frames=pts[None].astype(np.float32))
    assert {check_no_penetration(b, f, dev).kind, check_wire_lengths(b, dev).kind, check_converged(res).kind,
            check_outputs(stent_mesh(b, dev), None, "x").kind} == {"tool"}
    assert {check_apposition(b, f, dev, labels).kind, check_spacing(b).kind, check_kinks(b, dev).kind} == {"finding"}


def test_no_aneurysm_point_makes_aneurysm_check_not_applicable():
    from vsw.checks import check_aneurysm_opening
    c = check_aneurysm_opening(np.zeros((5, 8), np.int8), has_aneurysm=False)
    assert c.passed is None and c.kind == "finding"


def test_opening_coverage_per_opening(cyl_base):
    from vsw.checks import opening_coverage
    from vsw.deploy import BRANCH_OPENING
    b, _, dev, _, pts, _ = cyl_base
    u = np.linspace(0, 30, pts.shape[0])
    rows = np.where((u >= 7) & (u <= 12), ANEURYSM_OPENING, np.where((u >= 16) & (u <= 20), BRANCH_OPENING, WALL))
    labels = np.broadcast_to(rows[:, None], pts.shape[:2]).astype(np.int8).copy()
    cov = opening_coverage(b, pts, labels, dev)
    assert [c["label"] for c in cov] == ["aneurysm", "branch"]
    assert all(0.2 < c["coverage"] < 0.45 for c in cov)


def test_tiny_openings_are_not_listed(cyl_base):
    # a speck of one or two open cells (common near the stent ends) is not an opening worth reporting
    from vsw.checks import MIN_OPENING_AREA, opening_coverage
    b, _, dev, _, pts, _ = cyl_base
    u = np.linspace(0, 30, pts.shape[0])
    labels = np.broadcast_to(np.where((u >= 7) & (u <= 12), ANEURYSM_OPENING, WALL)[:, None],
                             pts.shape[:2]).astype(np.int8).copy()
    labels[300, 10] = 2                                                  # one stray branch cell
    cov = opening_coverage(b, pts, labels, dev)
    assert [c["label"] for c in cov] == ["aneurysm"]
    assert cov[0]["area"] > MIN_OPENING_AREA and cov[0]["area"] == pytest.approx(2 * np.pi * 1.985 * 5, rel=0.05)
