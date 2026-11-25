"""Vessel surfaces: loading, open ends, and centreline paths (via the VMTK bridge)."""
from dataclasses import dataclass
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
    inlet: int | None = None  # index into ends; None for a closed surface prepared from seeds


def _paths(centrelines: pv.PolyData) -> list[Path]:
    radius = np.asarray(centrelines["MaximumInscribedSphereRadius"])
    out = []
    for i in range(centrelines.n_cells):
        ids = np.asarray(centrelines.get_cell(i).point_ids)
        pts = np.asarray(centrelines.points[ids], float)
        s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        out.append(Path(points=pts, radius=radius[ids].astype(float), s=s))
    return out


def prepare_vessel(surface: pv.PolyData, inlet_near: np.ndarray | None = None,
                   seeds: tuple[np.ndarray, list[np.ndarray]] | None = None, step: float = 0.1) -> Vessel:
    """Find open ends, cap, and compute centrelines. Inlet = end nearest `inlet_near`, else the largest."""
    ends = find_open_ends(surface)
    inlet = None
    if seeds is not None:
        source, targets = np.asarray(seeds[0], float), [np.asarray(t, float) for t in seeds[1]]
        cap = bool(ends)
    elif not ends:
        raise NoOpenEndsError("the surface has no open ends, so the inlet and outlets cannot be found; "
                              "give them with --inlet-point X,Y,Z and --outlet-point X,Y,Z (or seeds=...)")
    else:
        if inlet_near is not None:
            inlet = int(np.argmin([np.linalg.norm(e.centre - inlet_near) for e in ends]))
        else:
            inlet = 0
        source = ends[inlet].centre
        targets = [e.centre for k, e in enumerate(ends) if k != inlet]
        cap = True
    out, _ = run_job("prepare", {"surface": surface},
                     {"cap": cap, "source": source.tolist(), "targets": [t.tolist() for t in targets], "step": step})
    return Vessel(surface=surface, capped=out["capped"], ends=ends, centrelines=out["centrelines"],
                  paths=_paths(out["centrelines"]), inlet=inlet)
