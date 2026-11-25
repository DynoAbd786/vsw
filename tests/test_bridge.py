import numpy as np
import pytest
import pyvista as pv

from shapes import straight_tube
from vsw.bridge import BridgeError, run_job


@pytest.mark.vmtk
def test_version_job():
    _, info = run_job("version", {}, {})
    assert info["vtk"] == "9.2.6" and info["vmtk"].startswith("1.5")


@pytest.mark.vmtk
def test_prepare_straight_tube():
    s = straight_tube()
    out, info = run_job("prepare", {"surface": s},
                        {"cap": True, "source": [0, 0, -30], "targets": [[0, 0, 30]], "step": 0.1})
    assert out["capped"].n_open_edges == 0
    cl = out["centrelines"]
    assert cl.n_cells == 1
    assert np.allclose(cl["MaximumInscribedSphereRadius"][50:-50], 2.0, atol=0.03)


@pytest.mark.vmtk
def test_worker_error_is_reported():
    with pytest.raises(BridgeError) as e:
        run_job("prepare", {"surface": pv.PolyData()},
                {"cap": True, "source": [0, 0, 0], "targets": [[0, 0, 1]], "step": 0.1})
    assert e.value.worker_traceback


def test_missing_env_is_clear(monkeypatch):
    monkeypatch.setenv("VSW_VMTK_PYTHON", "/nonexistent/python")
    with pytest.raises(BridgeError, match="setup_envs.sh"):
        run_job("version", {}, {})


@pytest.mark.vmtk
def test_degenerate_regular_mesh_is_rejected():
    from shapes import _line, _swept_tube
    regular = _swept_tube(_line([0, 0, -30], [0, 0, 30]), 2.0, jitter=False)  # degenerate in ~12 s
    with pytest.raises(BridgeError, match="degenerate"):
        run_job("prepare", {"surface": regular}, {"cap": True, "source": [0, 0, -30], "targets": [[0, 0, 30]], "step": 0.1})
