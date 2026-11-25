import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))  # tests/shapes.py and helpers

DEFAULT_DATA = "/home/mk/code/jobs/internships/FVD sim/3D-Aneurysm-Segmentation/data"
_vmtk_state = {}


def _vmtk_reason():
    """None when the VMTK env answers, else why not."""
    if "reason" not in _vmtk_state:
        try:
            from vsw.bridge import run_job
            run_job("version", {}, {})
            _vmtk_state["reason"] = None
        except Exception as e:  # ImportError before Task 2, BridgeError after
            _vmtk_state["reason"] = f"VMTK env unavailable: {e}"
    return _vmtk_state["reason"]


def pytest_runtest_setup(item):
    if item.get_closest_marker("vmtk"):
        reason = _vmtk_reason()
        if reason:
            pytest.skip(reason)


@pytest.fixture(scope="session")
def data_dir():
    d = Path(os.environ.get("VSW_DATA", DEFAULT_DATA))
    if not (d / "models").is_dir():
        pytest.skip(f"Aneurisk data not found at {d} (set VSW_DATA)")
    return d


# ---- shared helpers for later tasks -------------------------------------------------------------

def fixed_placement(vessel, device, s_start, s_end, path_index=None, aneurysm_point=(0.0, 0.0, 0.0)):
    """Placement built directly (no sizing). Default path: the one whose last point has the largest z."""
    import numpy as np
    from vsw.placement import Placement
    if path_index is None:
        path_index = int(np.argmax([p.points[-1][2] for p in vessel.paths]))
    return Placement(path_index=path_index, path=vessel.paths[path_index], s_start=float(s_start),
                     s_end=float(s_end), neck_span=(float(s_start), float(s_end)), device=device,
                     aneurysm_point=np.asarray(aneurysm_point, float))


def _prepared(make, inlet):
    import numpy as np
    from vsw.vessel import prepare_vessel
    return prepare_vessel(make(), inlet_near=np.asarray(inlet, float))


@pytest.fixture(scope="session")
def straight_vessel():
    from shapes import straight_tube
    return _prepared(straight_tube, (0, 0, -30))


@pytest.fixture(scope="session")
def bent_vessel():
    from shapes import bent_tube
    return _prepared(bent_tube, (0, 0, -10))


@pytest.fixture(scope="session")
def side_vessel():
    from shapes import side_aneurysm
    return _prepared(side_aneurysm, (0, 0, -18))


@pytest.fixture(scope="session")
def sab_vessel():
    from shapes import side_aneurysm_with_branch
    return _prepared(side_aneurysm_with_branch, (0, 0, -18))


def cylinder_points(radius, length, du=0.05, n_v=96):
    """Analytic envelope: rows along z from 0 to `length`. Returns (points (n_u,n_v,3), u (n_u,))."""
    import numpy as np
    u = np.linspace(0.0, length, int(round(length / du)) + 1)
    th = 2 * np.pi * np.arange(n_v) / n_v
    pts = np.stack(np.broadcast_arrays(radius * np.cos(th)[None, :], radius * np.sin(th)[None, :], u[:, None]), axis=-1)
    return pts.astype(float), u


def shift_z(braid, dz):
    """Copy of a Braid moved along z."""
    import dataclasses
    import numpy as np
    return dataclasses.replace(braid, wires=[w + np.array([0.0, 0.0, dz]) for w in braid.wires])
