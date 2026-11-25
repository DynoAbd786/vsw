import numpy as np
import pytest
import pyvista as pv

from vsw.field import WallField


def test_signed_distance_cylinder():
    f = WallField(pv.Cylinder(direction=(0, 0, 1), radius=2.0, height=40, resolution=128).triangulate())
    pts = np.array([[0, 0, 0], [1.5, 0, 0], [2.5, 0, 0], [0, 0, 19.9]])
    d, closest = f.signed_distance(pts)
    assert d[0] == pytest.approx(-2.0, abs=0.01) and d[1] == pytest.approx(-0.5, abs=0.01)
    assert d[2] == pytest.approx(0.5, abs=0.01) and d[3] == pytest.approx(-0.1, abs=0.01)
    assert closest[2] == pytest.approx([2.0, 0, 0], abs=0.01)
