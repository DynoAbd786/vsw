import pytest

from vsw.device import RATED_DIAMETERS, RATED_LENGTHS, BraidedDevice


def test_device_numbers():
    d = BraidedDevice(4.0, 20.0)
    assert d.wire_length == pytest.approx(58.476, abs=0.01)
    assert d.deployed_length(d.rated_envelope_radius) == pytest.approx(20.0, abs=1e-6)
    assert d.deployed_length(1.735) == pytest.approx(33.35, rel=0.01)


def test_catalogue():
    assert RATED_DIAMETERS[0] == 2.5 and RATED_DIAMETERS[-1] == 5.0 and len(RATED_DIAMETERS) == 11
    assert RATED_LENGTHS == (10, 12, 14, 16, 18, 20, 25, 30, 35)
