"""Main-env side of the VMTK bridge: one child process per job, request/response folders."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pyvista as pv

VMTK_ENV = "vsw-vmtk"
SETUP_HINT = "run `bash scripts/setup_envs.sh` to create the vsw-vmtk environment"


class BridgeError(RuntimeError):
    def __init__(self, job: str, message: str, worker_traceback: str | None = None):
        super().__init__(f"VMTK job {job!r} failed: {message}")
        self.job = job
        self.message = message
        self.worker_traceback = worker_traceback


def find_vmtk_python() -> Path:
    """VSW_VMTK_PYTHON, else <conda base>/envs/vsw-vmtk/bin/python."""
    override = os.environ.get("VSW_VMTK_PYTHON")
    if override:
        p = Path(override)
        if not p.is_file():
            raise BridgeError("locate", f"VSW_VMTK_PYTHON={override} does not exist; {SETUP_HINT}")
        return p
    bases = []
    prefix = Path(sys.prefix)
    bases.append(prefix.parent.parent if prefix.parent.name == "envs" else prefix)
    if os.environ.get("CONDA_EXE"):
        bases.append(Path(os.environ["CONDA_EXE"]).parent.parent)
    for base in bases:
        p = base / "envs" / VMTK_ENV / "bin" / "python"
        if p.is_file():
            return p
    raise BridgeError("locate", f"no {VMTK_ENV} environment found under {[str(b) for b in bases]}; {SETUP_HINT}")


def run_job(job: str, inputs: dict[str, pv.PolyData], params: dict,
            timeout: float = 300.0) -> tuple[dict[str, pv.PolyData], dict]:
    """Run one VMTK job in the VMTK env. Returns (outputs, info); raises BridgeError."""
    py = find_vmtk_python()
    with tempfile.TemporaryDirectory(prefix="vsw-vmtk-") as d:
        files = {}
        for name, mesh in inputs.items():
            fn = f"in_{name}.vtp"
            pv.wrap(mesh).save(os.path.join(d, fn))
            files[name] = fn
        with open(os.path.join(d, "request.json"), "w") as f:
            json.dump({"job": job, "params": params, "inputs": files}, f)
        try:
            proc = subprocess.run([str(py), "-I", "-m", "vsw_vmtk", d], capture_output=True, text=True,
                                  timeout=timeout)
        except subprocess.TimeoutExpired:
            raise BridgeError(job, f"timed out after {timeout:.0f} s")
        except OSError as e:
            raise BridgeError(job, f"could not start {py}: {e}; {SETUP_HINT}")
        resp_path = os.path.join(d, "response.json")
        if not os.path.exists(resp_path):
            raise BridgeError(job, f"worker exited with code {proc.returncode} without a response; "
                                   f"stderr: {proc.stderr[-2000:]}")
        with open(resp_path) as f:
            resp = json.load(f)
        if not resp["ok"]:
            raise BridgeError(job, resp["error"], resp.get("traceback"))
        outputs = {name: pv.read(os.path.join(d, fn)) for name, fn in resp["outputs"].items()}
        return outputs, resp["info"]
