import numpy as np
import pytest

from helpers import cylinder_points
from vsw.braid import BraidError, lay_braid
from vsw.device import BraidedDevice


def test_braid_rated_cylinder():
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(dev.rated_envelope_radius, 30.0)
    b = lay_braid(pts, u, dev, u_start=0.0)
    assert len(b.wires) == 48 and sorted(set(b.direction.tolist())) == [-1, 1]
    lengths = [np.linalg.norm(np.diff(w, axis=0), axis=1).sum() for w in b.wires]
    assert np.allclose(lengths, dev.wire_length, rtol=0.01)
    z = np.concatenate(b.wires)[:, 2]
    assert z.max() - z.min() == pytest.approx(20.0, rel=0.01)
    t = np.diff(b.wires[0], axis=0)
    ang = np.degrees(np.arccos(np.abs(t[:, 2]) / np.linalg.norm(t, axis=1)))
    assert np.median(ang) == pytest.approx(70.0, abs=1.0)
    r = np.linalg.norm(np.concatenate(b.wires)[:, :2], axis=1)
    assert np.allclose(r, dev.rated_envelope_radius, atol=0.003)   # wires stay on the (96-sided) envelope


def test_braid_lengthens_in_narrow_vessel():
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(1.735, 50.0)
    z = np.concatenate(lay_braid(pts, u, dev, 0.0).wires)[:, 2]
    assert z.max() - z.min() == pytest.approx(33.35, rel=0.02)


def test_braid_runs_off_envelope():
    pts, u = cylinder_points(1.735, 20.0)
    with pytest.raises(BraidError):
        lay_braid(pts, u, BraidedDevice(4.0, 20.0), 0.0)


def test_braid_stays_even_on_an_oval_with_uneven_columns():
    # Real expanded envelopes are not round and their grid columns are not evenly spaced. A braid's
    # interlacing keeps wires evenly spaced around the stent; per-wire helices drifted and bunched
    # (spacing ratio 2 → 400 on Aneurisk vessels).
    from vsw.checks import check_spacing, check_wire_lengths
    dev = BraidedDevice(4.0, 20.0)
    u = np.linspace(0, 40, 801)
    th = 2 * np.pi * np.arange(96) / 96
    th = th + 0.35 * np.sin(th)                         # uneven columns
    a, b = 1.95, 1.55                                   # oval
    x, y = a * np.cos(th), b * np.sin(th)
    pts = np.stack(np.broadcast_arrays(x[None, :], y[None, :], u[:, None]), axis=-1).astype(float)
    br = lay_braid(pts, u, dev, 0.0)
    assert check_spacing(br).passed, check_spacing(br)
    assert check_wire_lengths(br, dev).passed, check_wire_lengths(br, dev)


def test_every_wire_keeps_its_length_over_a_one_sided_bulge():
    # Over an aneurysm opening the stent bulges out on one side only (capped at its rated radius), so wires
    # crossing the bulge travel further than wires on the other side. Each wire must still be exactly its
    # design length (it simply ends at a slightly different place) and stay evenly spaced.
    from vsw.checks import check_spacing, check_wire_lengths
    dev = BraidedDevice(4.5, 20.0)
    u = np.linspace(0, 40, 801)
    th = 2 * np.pi * np.arange(96) / 96
    r = np.full((len(u), len(th)), 1.85)
    bulge = (np.abs(u - 10)[:, None] < 3) & (np.cos(th)[None, :] > 0.5)
    r[bulge] = dev.rated_envelope_radius
    pts = np.stack([r * np.cos(th)[None, :], r * np.sin(th)[None, :], np.broadcast_to(u[:, None], r.shape)], axis=-1)
    br = lay_braid(pts, u, dev, 0.0)
    assert check_wire_lengths(br, dev).value < 0.002, check_wire_lengths(br, dev)
    assert check_spacing(br).passed


def test_braid_laid_upstream_from_the_far_end():
    # unsheathing: the far end grips first, so the braid is laid from there towards the catheter
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(1.735, 50.0)
    b = lay_braid(pts, u, dev, 45.0, toward=-1)
    assert np.allclose([w[0][2] for w in b.wires], 45.0, atol=0.03)
    z = np.concatenate(b.wires)[:, 2]
    assert z.max() == pytest.approx(45.0, abs=0.03) and z.max() - z.min() == pytest.approx(33.35, rel=0.02)
    lengths = [np.linalg.norm(np.diff(w, axis=0), axis=1).sum() for w in b.wires]
    assert np.allclose(lengths, dev.wire_length, rtol=0.01)
    assert all(np.all(np.diff(uv[:, 0]) <= 0) for uv in b.uv)        # row coordinates run upstream


def test_braid_runs_off_envelope_upstream():
    pts, u = cylinder_points(1.735, 20.0)
    with pytest.raises(BraidError):
        lay_braid(pts, u, BraidedDevice(4.0, 20.0), 19.0, toward=-1)


def test_partial_braid_stops_where_the_envelope_ends():
    # replay frames: wire beyond the envelope is still in the catheter
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(1.735, 20.0)
    b = lay_braid(pts, u, dev, 19.0, toward=-1, partial=True)
    z = np.concatenate(b.wires)[:, 2]
    assert z.min() == pytest.approx(0.0, abs=0.06)
    lengths = [np.linalg.norm(np.diff(w, axis=0), axis=1).sum() for w in b.wires]
    assert max(lengths) < dev.wire_length
