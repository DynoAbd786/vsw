"""VMTK jobs. Runs only in the vsw-vmtk environment (VTK 9.2.6)."""
from importlib.metadata import version as _dist_version

import vtk


def read_vtp(path: str) -> vtk.vtkPolyData:
    r = vtk.vtkXMLPolyDataReader()
    r.SetFileName(path)
    r.Update()
    return r.GetOutput()


def write_vtp(poly: vtk.vtkPolyData, path: str) -> None:
    w = vtk.vtkXMLPolyDataWriter()
    w.SetFileName(path)
    w.SetInputData(poly)
    if not w.Write():
        raise IOError(f"could not write {path}")


def job_version(inputs: dict, params: dict) -> tuple[dict, dict]:
    return {}, {"vtk": vtk.vtkVersion.GetVTKVersion(), "vmtk": _dist_version("vmtk")}


def job_prepare(inputs: dict, params: dict) -> tuple[dict, dict]:
    """Cap (optional) and compute centrelines from point-list seeds."""
    from vmtk import vmtkscripts

    surface = inputs["surface"]
    if surface.GetNumberOfPoints() == 0 or surface.GetNumberOfPolys() == 0:
        raise ValueError("surface is empty")
    if not params.get("targets"):
        raise ValueError("no target seed points")
    capped = surface
    if params.get("cap", True):
        cap = vmtkscripts.vmtkSurfaceCapper()
        cap.Surface = surface
        cap.Method = "centerpoint"
        cap.Interactive = 0
        cap.Execute()
        capped = cap.Surface
    cl = vmtkscripts.vmtkCenterlines()
    cl.Surface = capped
    cl.SeedSelectorName = "pointlist"
    cl.SourcePoints = [float(x) for x in params["source"]]
    cl.TargetPoints = [float(x) for p in params["targets"] for x in p]
    cl.AppendEndPoints = 1
    cl.Resampling = 1
    cl.ResamplingStepLength = float(params.get("step", 0.1))
    cl.Execute()
    centrelines = cl.Centerlines
    if centrelines is None or centrelines.GetNumberOfCells() == 0:
        raise RuntimeError("VMTK produced no centrelines")
    _check_radii(capped, centrelines)
    return {"capped": capped, "centrelines": centrelines}, {"n_lines": centrelines.GetNumberOfCells()}


def _check_radii(surface: vtk.vtkPolyData, centrelines: vtk.vtkPolyData) -> None:
    """Reject impossible inscribed-sphere radii. Perfectly regular meshes (e.g. CAD tubes) make
    VMTK's Delaunay step degenerate and return radii like 1e150 mm."""
    b = surface.GetBounds()
    diag = ((b[1] - b[0]) ** 2 + (b[3] - b[2]) ** 2 + (b[5] - b[4]) ** 2) ** 0.5
    arr = centrelines.GetPointData().GetArray("MaximumInscribedSphereRadius")
    if arr is None:
        raise RuntimeError("centrelines have no MaximumInscribedSphereRadius")
    lo, hi = arr.GetRange()
    if not (lo > 0 and hi < diag):  # also catches NaN
        raise RuntimeError(f"degenerate centrelines: inscribed radius range {lo:.3g}..{hi:.3g} mm for a "
                           f"{diag:.1f} mm surface; the mesh may be too regular (try remeshing or adding "
                           f"tiny noise)")


JOBS = {"version": job_version, "prepare": job_prepare}
