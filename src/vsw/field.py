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


class WallField:
    """Wall of a closed (capped) vessel surface, queried for many points at once."""

    def __init__(self, capped: pv.PolyData, device: str | None = None):
        self.device = device or default_device()
        tri = capped.triangulate()
        self._points = wp.array(np.asarray(tri.points, np.float32), dtype=wp.vec3, device=self.device)
        self._indices = wp.array(tri.faces.reshape(-1, 4)[:, 1:].ravel().astype(np.int32), dtype=int,
                                 device=self.device)
        self.mesh = wp.Mesh(points=self._points, indices=self._indices)

    def signed_distance(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        pts = np.asarray(points, np.float32).reshape(-1, 3)
        n = len(pts)
        p = wp.array(pts, dtype=wp.vec3, device=self.device)
        d = wp.zeros(n, dtype=float, device=self.device)
        c = wp.zeros(n, dtype=wp.vec3, device=self.device)
        if n:
            wp.launch(_signed_distance_kernel, dim=n, inputs=[self.mesh.id, p, d, c], device=self.device)
        return d.numpy().astype(float), c.numpy().astype(float)
