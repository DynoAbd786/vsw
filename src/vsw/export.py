"""Wire tubes, the combined vessel + stent file, and the sealed fluid solid (manifold3d)."""
from pathlib import Path

import manifold3d as m3d
import numpy as np
import pyvista as pv

from vsw.braid import Braid
from vsw.device import BraidedDevice


MIN_POCKET_VOLUME = 1e-4  # mm³ (a ~46 µm cube); smaller separate fluid pieces are dropped


class FluidError(RuntimeError):
    pass


def _tube_arrays(c: np.ndarray, r: float, n_sides: int) -> tuple[np.ndarray, np.ndarray]:
    """Closed tube around polyline c (M,3), parallel-transport frames, fan caps. Outward winding."""
    c = np.asarray(c, float)
    keep = np.r_[True, np.linalg.norm(np.diff(c, axis=0), axis=1) > 1e-6]   # repeated points give NaN tangents
    c = c[keep]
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


def _manifold(pts: np.ndarray, tris: np.ndarray, what: str, face_id: np.ndarray | None = None) -> m3d.Manifold:
    """`face_id` tags each triangle; manifold3d carries the tags through booleans (used for the CFD patches)."""
    fid = None if face_id is None else np.ascontiguousarray(face_id, np.uint32)
    for t in (tris, tris[:, ::-1]):
        m = m3d.Manifold(m3d.Mesh(vert_properties=np.ascontiguousarray(pts, np.float32),
                                  tri_verts=np.ascontiguousarray(t, np.uint32), face_id=fid))
        if m.status() == m3d.Error.NoError and m.volume() > 0:
            return m
    raise FluidError(f"{what} is not a closed manifold mesh (manifold3d status {m.status()})")


STENT_FACE = 0     # face id of every wire triangle; the vessel's carry VMTK's CellEntityIds (1 = wall)
WALL_FACE = 1


def fluid_solid(capped: pv.PolyData, braid: Braid, device: BraidedDevice, cap_end: dict[int, int] | None = None,
                roles: list[str] | None = None) -> pv.PolyData:
    """Vessel interior minus the union of the wires, labelled for CFD: cell data `patch_id` indexes
    field_data `patch_names`: wall, stent, and one `<role>_<end>` per cap (from `cap_end`, the capper's
    CellEntityIds -> open-end index, and the ends' `roles`). Caps not in `cap_end` count as wall."""
    tri = capped.triangulate().clean()
    faces = tri.faces.reshape(-1, 4)[:, 1:]
    # cell data runs over verts, lines, then polys: the labels of the triangles are the last len(faces)
    # (real meshes carry stray line cells; labelling them shifted every id: FaceIDWrongLength)
    ids = (np.asarray(tri.cell_data["CellEntityIds"])[tri.n_cells - len(faces):].astype(np.uint32)
           if "CellEntityIds" in tri.cell_data else np.full(len(faces), WALL_FACE, np.uint32))
    vessel = _manifold(np.asarray(tri.points), faces, "the capped vessel", ids)
    wires = [_manifold(*_tube_arrays(w, device.wire_radius, 8), f"wire {i}",
                       np.full(len(_tube_arrays(w, device.wire_radius, 8)[1]), STENT_FACE))
             for i, w in enumerate(braid.wires)]
    fluid = vessel - m3d.Manifold.batch_boolean(wires, m3d.OpType.Add)
    if fluid.status() != m3d.Error.NoError or fluid.is_empty():
        raise FluidError(f"the boolean subtraction failed (manifold3d status {fluid.status()})")
    # Wire crossings pressed against the wall trap micron-sized fluid pockets; as separate solids they
    # would break a flow mesh, so they are dropped and their total volume is recorded.
    # decompose() also returns inner cavities (negative volume); only small positive pieces are pockets.
    pockets = [m for m in fluid.decompose() if 0 < m.volume() < MIN_POCKET_VOLUME]
    dropped = float(sum(m.volume() for m in pockets))
    if pockets:
        fluid = fluid - m3d.Manifold.batch_boolean(pockets, m3d.OpType.Add)
    if fluid.is_empty():
        raise FluidError("the fluid solid has no piece larger than the pocket threshold")
    mo = fluid.to_mesh()
    out = pv.PolyData.from_regular_faces(np.asarray(mo.vert_properties)[:, :3].astype(float),
                                         np.asarray(mo.tri_verts))
    face = np.asarray(mo.face_id)
    caps = sorted(cap_end.items(), key=lambda kv: kv[1]) if cap_end and roles else []
    names = ["wall", "stent"] + [f"{roles[end]}_{end}" for _, end in caps]
    patch = np.zeros(len(face), np.int32)                      # anything unlabelled is wall
    patch[face == STENT_FACE] = 1
    for k, (cap_id, _) in enumerate(caps):
        patch[face == cap_id] = 2 + k
    out.cell_data["patch_id"] = patch
    out.field_data["patch_names"] = np.array(names)
    out.field_data["dropped_pocket_volume"] = np.array([dropped])
    out.field_data["dropped_pockets"] = np.array([len(pockets)])
    return out


def mesh_report(mesh: pv.PolyData) -> dict:
    """`bodies` counts closed pieces enclosing positive volume, so an inner cavity surface (inward
    facing, negative volume) is part of its solid, not a second body. `volume` is the net volume."""
    tri = mesh.triangulate()
    conn = tri.connectivity(extraction_mode="all")
    f = conn.faces.reshape(-1, 4)[:, 1:]
    p = np.asarray(conn.points, float)
    six_v = np.einsum("ij,ij->i", p[f[:, 0]], np.cross(p[f[:, 1]], p[f[:, 2]]))
    shells = np.bincount(np.asarray(conn.cell_data["RegionId"]), weights=six_v) / 6.0
    return {"open_edges": int(mesh.n_open_edges), "manifold": bool(mesh.is_manifold),
            "bodies": int((shells > 0).sum()), "volume": float(shells.sum())}


NO_ENDS_WARNING = "the surface has no open ends; CFD needs open inlets and outlets"


def write_fluid(run_dir: Path, fluid: pv.PolyData, ends) -> dict:
    """The labelled fluid solid for CFD: fluid.stl (multi-solid ASCII, one solid per patch, as OpenFOAM's
    snappyHexMesh reads it), fluid/<patch>.stl, and fluid_patches.json with each patch's triangles and area
    and, for caps, centre, outward normal and radius. Returns what it wrote to the JSON."""
    import json
    run_dir = Path(run_dir)
    (run_dir / "fluid").mkdir(parents=True, exist_ok=True)
    names = [str(n) for n in fluid.field_data["patch_names"]]
    pid = np.asarray(fluid.cell_data["patch_id"])
    pts = np.asarray(fluid.points)
    tris = fluid.faces.reshape(-1, 4)[:, 1:]
    cross = np.cross(pts[tris[:, 1]] - pts[tris[:, 0]], pts[tris[:, 2]] - pts[tris[:, 0]])
    area = 0.5 * np.linalg.norm(cross, axis=1)
    unit = cross / np.maximum(np.linalg.norm(cross, axis=1), 1e-30)[:, None]
    info: dict = {}
    with open(run_dir / "fluid.stl", "w") as fh:
        for k, name in enumerate(names):
            sel = np.nonzero(pid == k)[0]
            entry = {"triangles": int(len(sel)), "area": float(area[sel].sum())}
            if name.split("_")[0] in ("inlet", "outlet") and len(sel):
                c = (pts[tris[sel]].mean(axis=1) * area[sel, None]).sum(0) / area[sel].sum()
                n = (cross[sel]).sum(0)
                end = int(name.split("_")[1])
                entry.update(centre=c.tolist(), normal=(n / np.linalg.norm(n)).tolist(),
                             radius=float(ends[end].radius) if end < len(ends) else None)
            info[name] = entry
            fh.write(f"solid {name}\n")
            for t, nrm in zip(tris[sel], unit[sel]):
                fh.write(f" facet normal {nrm[0]:.6e} {nrm[1]:.6e} {nrm[2]:.6e}\n  outer loop\n")
                for v in pts[t]:
                    fh.write(f"   vertex {v[0]:.6e} {v[1]:.6e} {v[2]:.6e}\n")
                fh.write("  endloop\n endfacet\n")
            fh.write(f"endsolid {name}\n")
            if len(sel):
                fluid.extract_cells(sel).extract_surface(algorithm="dataset_surface").save(run_dir / "fluid" / f"{name}.stl")
    if not any(n.split("_")[0] in ("inlet", "outlet") for n in names):
        info["warning"] = NO_ENDS_WARNING
    (run_dir / "fluid_patches.json").write_text(json.dumps(info, indent=2))
    return info
