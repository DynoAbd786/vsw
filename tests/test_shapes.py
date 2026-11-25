import numpy as np
import pytest

from shapes import (bent_tube, count_boundary_loops, side_aneurysm, side_aneurysm_with_branch,
                    side_branch, straight_tube, wide_tube)
from vsw.gpu import default_device


@pytest.mark.parametrize("make,n_ends", [(straight_tube, 2), (bent_tube, 2), (side_aneurysm, 2), (side_branch, 3),
                                         (side_aneurysm_with_branch, 3), (wide_tube, 2)])
def test_shape_open_ends(make, n_ends):
    s = make()
    assert s.is_all_triangles
    assert count_boundary_loops(s) == n_ends


def test_side_aneurysm_dome_on_surface():
    s = side_aneurysm()
    assert np.min(np.linalg.norm(s.points - [0, 7.0, 0], axis=1)) < 0.1


def test_default_device_is_string():
    assert default_device() in ("cuda:0", "cpu")
