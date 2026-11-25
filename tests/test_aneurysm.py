import numpy as np
import pytest

from shapes import side_aneurysm, straight_tube
from vsw.aneurysm import NoAneurysmFound, guess_aneurysm_point
from vsw.vessel import prepare_vessel

pytestmark = pytest.mark.vmtk


def test_guess_side_aneurysm():
    v = prepare_vessel(side_aneurysm(), inlet_near=np.array([0, 0, -18]))
    assert np.linalg.norm(guess_aneurysm_point(v) - [0, 7.0, 0]) < 1.0


def test_no_aneurysm_in_straight_tube():
    with pytest.raises(NoAneurysmFound):
        guess_aneurysm_point(prepare_vessel(straight_tube(), inlet_near=np.array([0, 0, -30])))
