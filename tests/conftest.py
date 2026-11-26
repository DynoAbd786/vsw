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


# ---- VMTK result cache ---------------------------------------------------------------------------
# Every VMTK job starts the VMTK env's Python (about 4.6 s for a test vessel's centrelines), and many tests
# prepare the same deterministic shapes. Outside tests/test_bridge.py (which checks the real bridge), jobs
# are answered from .pytest_cache when the same job, params, input meshes and vsw_vmtk code were seen
# before. VSW_NO_VMTK_CACHE=1 turns it off; `pytest --cache-clear` empties it. Failures are never cached.
_VMTK_SRC = Path(__file__).resolve().parents[1] / "src" / "vsw_vmtk"


def _vmtk_cache_key(job, inputs, params) -> str:
    import hashlib
    import json

    import numpy as np
    import pyvista as pv
    h = hashlib.sha256()
    for f in sorted(_VMTK_SRC.glob("*.py")):
        h.update(f.read_bytes())
    h.update(job.encode())
    h.update(json.dumps(params, sort_keys=True,
                        default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)).encode())
    for name in sorted(inputs):
        m = pv.wrap(inputs[name])
        h.update(name.encode())
        h.update(np.ascontiguousarray(m.points, dtype=np.float64).tobytes())
        h.update(np.ascontiguousarray(m.faces, dtype=np.int64).tobytes())
    return h.hexdigest()


def _cached_run_job(real, root: Path):
    import json
    import shutil
    import tempfile

    import pyvista as pv

    def env_present() -> bool:  # a missing or broken VMTK env must still fail as it would without the cache
        from vsw.bridge import find_vmtk_python
        try:
            return Path(str(find_vmtk_python())).exists()
        except Exception:
            return False

    def run_job(job, inputs, params, timeout=300.0):
        if (job == "version" or "tests/test_bridge.py" in os.environ.get("PYTEST_CURRENT_TEST", "")
                or not env_present()):
            return real(job, inputs, params, timeout)
        d = root / _vmtk_cache_key(job, inputs, params)
        if (d / "info.json").exists():
            info = json.loads((d / "info.json").read_text())
            return {n: pv.read(d / f"{n}.vtp") for n in info.pop("_outputs")}, info
        outputs, info = real(job, inputs, params, timeout)
        tmp = Path(tempfile.mkdtemp(dir=root))      # write aside, then rename: safe with parallel workers
        for n, mesh in outputs.items():
            pv.wrap(mesh).save(tmp / f"{n}.vtp")
        (tmp / "info.json").write_text(json.dumps({**info, "_outputs": sorted(outputs)}))
        try:
            tmp.rename(d)
        except OSError:                              # another worker stored it first
            shutil.rmtree(tmp, ignore_errors=True)
        return outputs, info
    return run_job


def pytest_configure(config):
    if os.environ.get("VSW_NO_VMTK_CACHE") or config.cache is None:
        return
    import vsw.bridge
    import vsw.vessel
    root = Path(config.cache.mkdir("vsw-vmtk"))
    cached = _cached_run_job(vsw.bridge.run_job, root)
    vsw.bridge.run_job = cached
    vsw.vessel.run_job = cached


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


# ---- shared fixtures (helpers live in tests/helpers.py) -----------------------------------------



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



