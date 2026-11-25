"""Automatic guess of a point on the aneurysm, and the points CSV used by the batch."""
import csv
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from scipy.spatial import cKDTree

from vsw.vessel import Vessel

MIN_EXCESS = 0.5  # how far (in local radii) the wall must bulge beyond the centreline radius


class NoAneurysmFound(ValueError):
    pass


def guess_aneurysm_point(vessel: Vessel) -> np.ndarray:
    """Surface point where the wall sticks out furthest beyond the local inscribed radius, relative to it.
    Ignores points near open ends; smoothed over 1-ring neighbours so single bumps do not win."""
    surf = vessel.surface
    pts = np.asarray(surf.points, float)
    cl = vessel.centrelines
    misr = np.asarray(cl["MaximumInscribedSphereRadius"], float)
    d, idx = cKDTree(np.asarray(cl.points)).query(pts)
    excess = (d - misr[idx]) / misr[idx]
    for e in vessel.ends:
        excess[np.linalg.norm(pts - e.centre, axis=1) < 2 * e.radius] = -np.inf
    f = surf.faces.reshape(-1, 4)[:, 1:]
    rows = np.r_[f[:, 0], f[:, 1], f[:, 2], f[:, 1], f[:, 2], f[:, 0]]
    cols = np.r_[f[:, 1], f[:, 2], f[:, 0], f[:, 0], f[:, 1], f[:, 2]]
    A = sp.coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(len(pts),) * 2).tocsr()
    A.data[:] = 1.0
    deg = np.asarray(A.sum(axis=1)).ravel() + 1.0
    finite = np.isfinite(excess)
    x = np.where(finite, excess, 0.0)
    for _ in range(2):
        x = (A @ x + x) / deg
    x[~finite] = -np.inf
    k = int(np.argmax(x))
    if not np.isfinite(x[k]) or x[k] < MIN_EXCESS:
        raise NoAneurysmFound(f"no wall region bulges more than {MIN_EXCESS} local radii beyond the centreline")
    return pts[k]


POINT_COLUMNS = ["case_id", "x", "y", "z", "source", "inlet_x", "inlet_y", "inlet_z"]


def read_points(path: Path) -> dict[str, tuple[np.ndarray, np.ndarray | None]]:
    out = {}
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            p = np.array([float(row["x"]), float(row["y"]), float(row["z"])])
            inlet = None
            if row.get("inlet_x") not in (None, ""):
                inlet = np.array([float(row["inlet_x"]), float(row["inlet_y"]), float(row["inlet_z"])])
            out[row["case_id"]] = (p, inlet)
    return out
