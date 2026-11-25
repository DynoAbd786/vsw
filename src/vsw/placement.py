"""Automatic stent placement across the aneurysm opening along one centreline path."""
from dataclasses import dataclass

import numpy as np
import vtk

from vsw.device import RATED_DIAMETERS, RATED_LENGTHS, BraidedDevice
from vsw.vessel import Path, Vessel

MAX_POINT_DISTANCE = 10.0   # mm from the nearest path
NECK_SEARCH = 15.0          # mm each side of the aneurysm's position along the path
NECK_RATIO = 1.5            # ray hit distance / local radius above which the wall is "open"


class PlacementError(ValueError):
    pass


class OutOfDeviceRange(ValueError):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason  # "diameter" | "length" | "vessel end"


@dataclass(frozen=True)
class Placement:
    path_index: int
    path: Path
    s_start: float
    s_end: float
    neck_span: tuple[float, float]
    device: BraidedDevice
    aneurysm_point: np.ndarray


def choose_path(vessel: Vessel, aneurysm_point: np.ndarray, path_index: int | None = None) -> int:
    if path_index is not None:
        if not 0 <= path_index < len(vessel.paths):
            raise PlacementError(f"path {path_index} does not exist (vessel has {len(vessel.paths)} paths)")
        return path_index
    proj = [p.project(aneurysm_point) for p in vessel.paths]
    dists = np.array([d for _, d in proj])
    best = float(dists.min())
    if best > MAX_POINT_DISTANCE:
        raise PlacementError(f"the aneurysm point is {best:.1f} mm from the nearest centreline "
                             f"(limit {MAX_POINT_DISTANCE:.0f} mm); is it on this vessel?")
    near = [i for i in range(len(proj)) if dists[i] <= best + 0.05]

    def downstream_radius(i):
        s, _ = proj[i]
        p = vessel.paths[i]
        return float(np.median(p.radius[p.s >= s])) if np.any(p.s >= s) else 0.0

    return max(near, key=downstream_radius)


def estimate_neck_span(vessel: Vessel, path: Path, aneurysm_point: np.ndarray) -> tuple[float, float]:
    """Arc-length span along `path` where a ray towards the aneurysm leaves the vessel far away."""
    s_a, _ = path.project(aneurysm_point)
    t = path.tangent_at(s_a)
    d = aneurysm_point - path.point_at(s_a)
    d = d - np.dot(d, t) * t
    if np.linalg.norm(d) < 1e-6:
        raise PlacementError("the aneurysm point lies on the centreline; click on the aneurysm wall")
    d /= np.linalg.norm(d)
    tree = vtk.vtkOBBTree()
    tree.SetDataSet(vessel.surface)
    tree.BuildLocator()
    ss = np.arange(max(0.0, s_a - NECK_SEARCH), min(path.length, s_a + NECK_SEARCH) + 1e-9, 0.1)
    opening = np.zeros(len(ss), bool)
    hits = vtk.vtkPoints()
    for k, s in enumerate(ss):
        tk = path.tangent_at(s)
        dk = d - np.dot(d, tk) * tk
        dk /= np.linalg.norm(dk)
        o = path.point_at(s)
        hits.Reset()
        tree.IntersectWithLine(o, o + 60.0 * dk, hits, None)
        h = min((np.linalg.norm(np.array(hits.GetPoint(j)) - o) for j in range(hits.GetNumberOfPoints())),
                default=np.inf)
        opening[k] = h > NECK_RATIO * path.radius_at(s)
    ia = int(np.argmin(np.abs(ss - s_a)))
    if not opening[ia]:
        raise PlacementError("no aneurysm opening found beside the path at the aneurysm point")
    lo = ia
    while lo > 0 and opening[lo - 1]:
        lo -= 1
    hi = ia
    while hi < len(ss) - 1 and opening[hi + 1]:
        hi += 1
    return float(ss[lo]), float(ss[hi])


def _radii(path: Path, a: float, b: float) -> np.ndarray:
    m = (path.s >= a) & (path.s <= b)
    return path.radius[m] if m.any() else np.array([path.radius_at(np.clip((a + b) / 2, 0, path.length))])


def plan_placement(vessel: Vessel, aneurysm_point: np.ndarray, path_index: int | None = None,
                   landing: float = 3.0, device: BraidedDevice | None = None,
                   centre_s: float | None = None) -> Placement:
    aneurysm_point = np.asarray(aneurysm_point, float)
    i = choose_path(vessel, aneurysm_point, path_index)
    path = vessel.paths[i]
    s0, s1 = estimate_neck_span(vessel, path, aneurysm_point)
    r_env_vessel = float(np.median(_radii(path, s0 - landing, s1 + landing)))
    if device is None:
        d_land = 2 * float(max(_radii(path, s0 - landing, s0).max(), _radii(path, s1, s1 + landing).max()))
        fits = [d for d in RATED_DIAMETERS if d >= d_land - 1e-9]
        if not fits or d_land < RATED_DIAMETERS[0] - 0.25:
            raise OutOfDeviceRange("diameter", f"parent vessel is {d_land:.2f} mm wide at the landing zones; "
                                               f"rated sizes are {RATED_DIAMETERS[0]}–{RATED_DIAMETERS[-1]} mm")
        need = (s1 - s0) + 2 * landing
        device = None
        for L in RATED_LENGTHS:
            cand = BraidedDevice(fits[0], float(L))
            if cand.deployed_length(r_env_vessel - cand.wire_radius) >= need:
                device = cand
                break
        if device is None:
            raise OutOfDeviceRange("length", f"opening plus landing zones need {need:.1f} mm; "
                                             f"longest rated device is {RATED_LENGTHS[-1]} mm")
    deployed = device.deployed_length(r_env_vessel - device.wire_radius)
    centre = (s0 + s1) / 2 if centre_s is None else float(centre_s)
    s_start, s_end = centre - deployed / 2, centre + deployed / 2
    if s_start < 0 or s_end > path.length:
        raise OutOfDeviceRange("vessel end", f"the stent would run from {s_start:.1f} to {s_end:.1f} mm along a "
                                             f"{path.length:.1f} mm path; the aneurysm is too close to a vessel end")
    return Placement(path_index=i, path=path, s_start=s_start, s_end=s_end, neck_span=(s0, s1), device=device,
                     aneurysm_point=aneurysm_point)
