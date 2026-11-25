"""Wire tubes, the combined vessel + stent file, and the sealed fluid solid (manifold3d)."""
from pathlib import Path

import manifold3d as m3d
import numpy as np
import pyvista as pv

from vsw.braid import Braid
from vsw.device import BraidedDevice


class FluidError(RuntimeError):
    pass


def _tube_arrays(c: np.ndarray, r: float, n_sides: int) -> tuple[np.ndarray, np.ndarray]:
    """Closed tube around polyline c (M,3), parallel-transport frames, fan caps. Outward winding."""
    c = np.asarray(c, float)
    t = np.gradient(c, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    seed = np.array([0, 0, 1.0]) if abs(t[0][2]) < 0.9 else np.array([1.0, 0, 0])
    u = np.empty_like(c)
    u[0] = np.cross(t[0], seed)
    u[0] /= np.linalg.norm(u[0])
    for i in range(1, len(c)):
        w = u[i - 1] - np.dot(u[i - 1], t[i]) * t[i]
        u[i] = w / np.linalg.norm(w)
    v = np.cross(t, u)
    a = 2 * np.pi * np.arange(n_sides) / n_sides
    ring = c[:, None, :] + r * (np.cos(a)[None, :, None] * u[:, None, :] + np.sin(a)[None, :, None] * v[:, None, :])
    n, k = len(c), n_sides
    i, j = np.meshgrid(np.arange(n - 1), np.arange(k), indexing="ij")
    a0 = i * k + j; a1 = i * k + (j + 1) % k; b0 = a0 + k; b1 = a1 + k
    side = np.r_[np.c_[a0.ravel(), a1.ravel(), b0.ravel()], np.c_[a1.ravel(), b1.ravel(), b0.ravel()]]
    pts = np.r_[ring.reshape(-1, 3), c[0][None], c[-1][None]]
    s0, s1 = len(pts) - 2, len(pts) - 1
    cap0 = np.c_[np.full(k, s0), (np.arange(k) + 1) % k, np.arange(k)]
    cap1 = np.c_[np.full(k, s1), (n - 1) * k + np.arange(k), (n - 1) * k + (np.arange(k) + 1) % k]
    tris = np.r_[side, cap0, cap1]
    # make the winding outward (positive signed volume)
    p0, p1, p2 = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    if np.einsum("ij,ij->i", p0, np.cross(p1, p2)).sum() < 0:
        tris = tris[:, ::-1]
    return pts, tris


def wire_tube(centreline: np.ndarray, radius: float, n_sides: int = 8) -> pv.PolyData:
    pts, tris = _tube_arrays(centreline, radius, n_sides)
    return pv.PolyData.from_regular_faces(pts, tris)


def stent_mesh(braid: Braid, device: BraidedDevice) -> pv.PolyData:
    return pv.merge([wire_tube(w, device.wire_radius) for w in braid.wires], merge_points=False)


def write_combined(path: Path, vessel_surface: pv.PolyData, stent: pv.PolyData) -> None:
    mb = pv.MultiBlock()
    mb["vessel"] = vessel_surface
    mb["stent"] = stent
    mb.save(str(path))


def _manifold(pts: np.ndarray, tris: np.ndarray, what: str) -> m3d.Manifold:
    for t in (tris, tris[:, ::-1]):
        m = m3d.Manifold(m3d.Mesh(vert_properties=np.ascontiguousarray(pts, np.float32),
                                  tri_verts=np.ascontiguousarray(t, np.uint32)))
        if m.status() == m3d.Error.NoError and m.volume() > 0:
            return m
    raise FluidError(f"{what} is not a closed manifold mesh (manifold3d status {m.status()})")


def fluid_solid(capped: pv.PolyData, braid: Braid, device: BraidedDevice) -> pv.PolyData:
    """Vessel interior minus the union of the wires."""
    tri = capped.triangulate().clean()
    vessel = _manifold(np.asarray(tri.points), tri.faces.reshape(-1, 4)[:, 1:], "the capped vessel")
    wires = [_manifold(*_tube_arrays(w, device.wire_radius, 8), f"wire {i}") for i, w in enumerate(braid.wires)]
    fluid = vessel - m3d.Manifold.batch_boolean(wires, m3d.OpType.Add)
    if fluid.status() != m3d.Error.NoError or fluid.is_empty():
        raise FluidError(f"the boolean subtraction failed (manifold3d status {fluid.status()})")
    mo = fluid.to_mesh()
    return pv.PolyData.from_regular_faces(np.asarray(mo.vert_properties)[:, :3].astype(float),
                                          np.asarray(mo.tri_verts))


def _signed_volume(surface: pv.PolyData) -> float:
    tri = surface.triangulate()
    f = tri.faces.reshape(-1, 4)[:, 1:]
    p = np.asarray(tri.points, float)
    return float(np.einsum("ij,ij->i", p[f[:, 0]], np.cross(p[f[:, 1]], p[f[:, 2]])).sum() / 6.0)


def mesh_report(mesh: pv.PolyData) -> dict:
    """`bodies` counts closed pieces enclosing positive volume, so an inner cavity surface (inward
    facing, negative volume) is part of its solid, not a second body. `volume` is the net volume."""
    shells = [_signed_volume(b.extract_surface(algorithm="dataset_surface")) for b in mesh.split_bodies()]
    return {"open_edges": int(mesh.n_open_edges), "manifold": bool(mesh.is_manifold),
            "bodies": int(sum(v > 0 for v in shells)), "volume": float(sum(shells))}
