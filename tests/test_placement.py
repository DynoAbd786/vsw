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
