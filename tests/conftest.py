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
