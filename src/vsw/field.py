"""Signed distance to the vessel wall on the GPU. Inside/outside uses winding numbers: Warp's
normal-based sign got 86–107 of 9,601 points wrong next to VMTK's end caps."""
import numpy as np
import pyvista as pv
import warp as wp

from vsw.gpu import default_device

MAX_DIST = 1.0e6


@wp.func
def wall_query(mesh: wp.uint64, p: wp.vec3, max_dist: float) -> wp.vec4:
    """xyz = closest wall point, w = signed distance (negative inside)."""
    q = wp.mesh_query_point_sign_winding_number(mesh, p, max_dist)
    if not q.result:
        return wp.vec4(p[0], p[1], p[2], max_dist)
    cp = wp.mesh_eval_position(mesh, q.face, q.u, q.v)
    return wp.vec4(cp[0], cp[1], cp[2], q.sign * wp.length(p - cp))


@wp.kernel
def _signed_distance_kernel(mesh: wp.uint64, pts: wp.array(dtype=wp.vec3), d: wp.array(dtype=float),
                            closest: wp.array(dtype=wp.vec3)):
    i = wp.tid()
    r = wall_query(mesh, pts[i], MAX_DIST)
    d[i] = r[3]
    closest[i] = wp.vec3(r[0], r[1], r[2])


@wp.kernel
def _push_inside_kernel(mesh: wp.uint64, pts: wp.array(dtype=wp.vec3), clearance: float):
    i = wp.tid()
    q = pts[i]
    for _k in range(12):  # re-check: near a sharp ridge one push can land within reach of another face
        w = wall_query(mesh, q, MAX_DIST)
        if w[3] <= -clearance:
            break
        cp = wp.vec3(w[0], w[1], w[2])
        dirn = q - cp
        if w[3] > 0.0:
            dirn = cp - q
        if wp.length(dirn) < 1.0e-9:
            break
        q = cp + (clearance * 1.0001) * wp.normalize(dirn)
    pts[i] = q


class WallField:
    """Wall of a closed (capped) vessel surface, queried for many points at once."""

    def __init__(self, capped: pv.PolyData, device: str | None = None):
        self.device = device or default_device()
        tri = capped.triangulate()
        self._points = wp.array(np.asarray(tri.points, np.float32), dtype=wp.vec3, device=self.device)
        self._indices = wp.array(tri.faces.reshape(-1, 4)[:, 1:].ravel().astype(np.int32), dtype=int,
                                 device=self.device)
        self.mesh = wp.Mesh(points=self._points, indices=self._indices, support_winding_number=True)

    def push_inside(self, points: np.ndarray, clearance: float) -> np.ndarray:
        """Move any point closer than `clearance` to the wall (or outside it) to `clearance` inside."""
        pts = np.asarray(points, np.float32).reshape(-1, 3)
        if len(pts) == 0:
            return pts.astype(float)
        p = wp.array(pts, dtype=wp.vec3, device=self.device)
        wp.launch(_push_inside_kernel, dim=len(pts), inputs=[self.mesh.id, p, float(clearance)], device=self.device)
        return p.numpy().astype(float)

    def signed_distance(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        pts = np.asarray(points, np.float32).reshape(-1, 3)
        n = len(pts)
        p = wp.array(pts, dtype=wp.vec3, device=self.device)
        d = wp.zeros(n, dtype=float, device=self.device)
        c = wp.zeros(n, dtype=wp.vec3, device=self.device)
        if n:
            wp.launch(_signed_distance_kernel, dim=n, inputs=[self.mesh.id, p, d, c], device=self.device)
        return d.numpy().astype(float), c.numpy().astype(float)
