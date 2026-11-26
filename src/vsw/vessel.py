"""Vessel surfaces: loading, open ends, and centreline paths (via the VMTK bridge)."""
from dataclasses import dataclass, field
from pathlib import Path as FilePath

import numpy as np
import pyvista as pv
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from vsw.bridge import run_job


class UnitsError(ValueError):
    pass


class NoOpenEndsError(ValueError):
    pass


def load_surface(path: str | FilePath, scale: float = 1.0) -> pv.PolyData:
    """Read any surface PyVista or meshio reads, in millimetres, triangulated and cleaned."""
    path = FilePath(path)
    try:
        mesh = pv.read(path)
    except Exception:
        import meshio
        mesh = pv.from_meshio(meshio.read(path))
    if not isinstance(mesh, pv.PolyData):
        mesh = mesh.extract_surface()
    mesh = mesh.copy()
    mesh.points = mesh.points * float(scale)
    mesh = mesh.triangulate().clean()
    if mesh.n_cells == 0:
        raise ValueError(f"{path} has no surface triangles")
    if mesh.length < 1.0:
        raise UnitsError(f"{path} is only {mesh.length:.3g} across; it looks like it is in metres, "
                         f"not millimetres. Use --scale 1000 (or scale=1000).")
    return mesh


@dataclass(frozen=True)
class OpenEnd:
    centre: np.ndarray
    radius: float


def find_open_ends(surface: pv.PolyData) -> list[OpenEnd]:
    """Boundary loops of the surface, largest first. Grouped by graph components on the edge lines
    (PyVista connectivity() grouped boundary points wrongly in testing)."""
    e = surface.extract_feature_edges(boundary_edges=True, feature_edges=False, manifold_edges=False,
                                      non_manifold_edges=False)
    if e.n_points == 0:
        return []
    ln = e.lines.reshape(-1, 3)[:, 1:]
    g = coo_matrix((np.ones(len(ln)), (ln[:, 0], ln[:, 1])), shape=(e.n_points,) * 2)
    n, lab = connected_components(g, directed=False)
    ends = []
    for k in range(n):
        p = e.points[lab == k]
        c = p.mean(axis=0)
        ends.append(OpenEnd(centre=c, radius=float(np.linalg.norm(p - c, axis=1).mean())))
    return sorted(ends, key=lambda o: -o.radius)


@dataclass(frozen=True)
class Path:
    """One centreline path from the inlet to an outlet."""
    points: np.ndarray   # (N,3)
    radius: np.ndarray   # (N,) maximum inscribed sphere radius
    s: np.ndarray        # (N,) arc length from the inlet

    @property
    def length(self) -> float:
        return float(self.s[-1])

    def point_at(self, s: float) -> np.ndarray:
        return np.array([np.interp(s, self.s, self.points[:, k]) for k in range(3)])

    def tangent_at(self, s: float) -> np.ndarray:
        h = 0.5  # VMTK centrelines wiggle by a few µm; a 1 mm chord keeps the tangent steady
        a, b = self.point_at(max(s - h, 0.0)), self.point_at(min(s + h, self.length))
        t = b - a
        return t / np.linalg.norm(t)

    def radius_at(self, s: float) -> float:
        return float(np.interp(s, self.s, self.radius))

    def project(self, p: np.ndarray) -> tuple[float, float]:
        """(arc length of the nearest point on the path, distance to it)."""
        a, b = self.points[:-1], self.points[1:]
        ab = b - a
        L2 = np.maximum((ab * ab).sum(1), 1e-12)
        t = np.clip(((p - a) * ab).sum(1) / L2, 0.0, 1.0)
        q = a + t[:, None] * ab
        d = np.linalg.norm(p - q, axis=1)
        i = int(np.argmin(d))
        return float(self.s[i] + t[i] * np.sqrt(L2[i])), float(d[i])


@dataclass
class Vessel:
    surface: pv.PolyData
    capped: pv.PolyData
    ends: list[OpenEnd]
    centrelines: pv.PolyData
    paths: list[Path]
    inlet: int | None = None  # the first inlet's index into ends; None for a closed surface prepared from seeds
    roles: list[str] = field(default_factory=list)      # per open end: "inlet" | "outlet" (empty for seeds)
    path_inlet: list[int] = field(default_factory=list)  # per path: its inlet (end index, or seed index)
    path_outlet: list[int] = field(default_factory=list)  # per path: its outlet (end index, or seed index)
    cap_end: dict[int, int] = field(default_factory=dict)  # capped CellEntityIds cap id -> end index


def _paths(centrelines: pv.PolyData) -> list[Path]:
    radius = np.asarray(centrelines["MaximumInscribedSphereRadius"])
    out = []
    for i in range(centrelines.n_cells):
        ids = np.asarray(centrelines.get_cell(i).point_ids)
        pts = np.asarray(centrelines.points[ids], float)
        s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        out.append(Path(points=pts, radius=radius[ids].astype(float), s=s))
    return out


def default_roles(ends: list[OpenEnd], inlet_near: np.ndarray | None = None) -> list[str]:
    """The end nearest each `inlet_near` point (one point or several) is an inlet, else the largest end is
    the one inlet; every other end is an outlet."""
    if inlet_near is None:
        inlets = {0}
    else:
        pts = np.atleast_2d(np.asarray(inlet_near, float))
        inlets = {int(np.argmin([np.linalg.norm(e.centre - p) for e in ends])) for p in pts}
    return ["inlet" if k in inlets else "outlet" for k in range(len(ends))]


def _cap_ends(capped: pv.PolyData, ends: list[OpenEnd]) -> dict[int, int]:
    if "CellEntityIds" not in capped.cell_data or not ends:
        return {}
    ids = np.asarray(capped.cell_data["CellEntityIds"])
    centres = np.asarray(capped.cell_centers().points)
    out = {}
    for cap in np.unique(ids):
        if cap == 1:          # the wall
            continue
        c = centres[ids == cap].mean(axis=0)
        out[int(cap)] = int(np.argmin([np.linalg.norm(e.centre - c) for e in ends]))
    return out


def prepare_vessel(surface: pv.PolyData, roles: list[str] | None = None, inlet_near: np.ndarray | None = None,
                   seeds: tuple | None = None, step: float = 0.1) -> Vessel:
    """Find open ends, cap, and compute centrelines from every inlet to every outlet.

    `roles` labels each open end (indexed like find_open_ends) "inlet" or "outlet"; by default the end
    nearest `inlet_near` (else the largest) is the one inlet. `seeds` = (sources, targets) points for a
    surface with no open ends; a single source point is accepted as before."""
    ends = find_open_ends(surface)
    if seeds is not None:
        src = np.asarray(seeds[0], float)
        sources = [src] if src.ndim == 1 else [np.asarray(x, float) for x in seeds[0]]
        targets = [np.asarray(t, float) for t in seeds[1]]
        cap, roles, inlet_ids, outlet_ids = bool(ends), [], list(range(len(sources))), list(range(len(targets)))
    elif not ends:
        raise NoOpenEndsError("the surface has no open ends, so the inlet and outlets cannot be found; "
                              "give them with --inlet-point X,Y,Z and --outlet-point X,Y,Z (or seeds=...)")
    else:
        roles = list(roles) if roles is not None else default_roles(ends, inlet_near)
        if len(roles) != len(ends):
            raise ValueError(f"{len(roles)} roles given for {len(ends)} open ends")
        inlet_ids = [k for k, r in enumerate(roles) if r == "inlet"]
        outlet_ids = [k for k, r in enumerate(roles) if r == "outlet"]
        if not inlet_ids or not outlet_ids:
            raise ValueError("label at least one inlet and one outlet")
        sources, targets, cap = [ends[k].centre for k in inlet_ids], [ends[k].centre for k in outlet_ids], True
    out, _ = run_job("prepare", {"surface": surface},
                     {"cap": cap, "sources": [x.tolist() for x in sources], "targets": [t.tolist() for t in targets],
                      "step": step})
    centrelines = out["centrelines"]
    paths = _paths(centrelines)
    src_index = (np.asarray(centrelines.cell_data["SourceIndex"]) if "SourceIndex" in centrelines.cell_data
                 else np.zeros(len(paths), int))
    path_inlet = [inlet_ids[int(k)] for k in src_index]
    path_outlet = [outlet_ids[int(np.argmin([np.linalg.norm(p.points[-1] - t) for t in targets]))] for p in paths]
    return Vessel(surface=surface, capped=out["capped"], ends=ends, centrelines=centrelines, paths=paths,
                  inlet=(inlet_ids[0] if roles else None), roles=roles, path_inlet=path_inlet,
                  path_outlet=path_outlet, cap_end=_cap_ends(out["capped"], ends) if roles else {})
