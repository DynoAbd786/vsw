import numpy as np
import pytest

from conftest import cylinder_points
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
    assert np.allclose(r, dev.rated_envelope_radius, atol=0.002)   # wires stay on the envelope


def test_braid_lengthens_in_narrow_vessel():
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(1.735, 50.0)
    z = np.concatenate(lay_braid(pts, u, dev, 0.0).wires)[:, 2]
    assert z.max() - z.min() == pytest.approx(33.35, rel=0.02)


def test_braid_runs_off_envelope():
    pts, u = cylinder_points(1.735, 20.0)
    with pytest.raises(BraidError):
        lay_braid(pts, u, BraidedDevice(4.0, 20.0), 0.0)
