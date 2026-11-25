"""Environment checks behind `vsw doctor`."""
import importlib

# Main-env pins from environment.yml (prefix match).
PINS = {"vtk": "9.7.2", "pyvista": "0.49", "warp": "1.19", "PySide6": "6.12", "manifold3d": "3.5"}


def _version(module: str) -> str:
    m = importlib.import_module(module)
    if module == "vtk":
        return m.vtkVersion.GetVTKVersion()
    if module == "manifold3d":
        from importlib.metadata import version
        return version("manifold3d")
    return m.__version__


def run_doctor() -> list[tuple[str, bool, str]]:
    """(check name, ok, detail) for each check. VMTK-env checks are named 'vmtk ...'."""
    out = []
    for module, want in PINS.items():
        try:
            got = _version(module)
            out.append((module, got.startswith(want), f"{got} (want {want})"))
        except Exception as e:
            out.append((module, False, f"import failed: {e}"))
    try:
        from vsw.gpu import default_device
        dev = default_device()
        out.append(("warp device", True, dev if dev != "cpu" else "cpu (no CUDA GPU found; slow)"))
    except Exception as e:
        out.append(("warp device", False, str(e)))
    try:
        from vsw.bridge import run_job
    except ImportError:
        out.append(("vmtk env", False, "bridge not built"))
    else:
        try:
            _, info = run_job("version", {}, {})
            out.append(("vmtk env", True, f"vtk {info['vtk']}, vmtk {info['vmtk']}"))
        except Exception as e:
            out.append(("vmtk env", False, str(e)))
    return out
