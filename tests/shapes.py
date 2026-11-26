"""Synthetic vessel surfaces with known answers. All open-ended, triangulated, millimetres, z = vessel axis.
Edges about 0.2 mm, points jittered by 0.01 mm (see _jitter)."""
import numpy as np
import pyvista as pv
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def count_boundary_loops(surface: pv.PolyData) -> int:
    e = surface.extract_feature_edges(boundary_edges=True, feature_edges=False, manifold_edges=False,
                                      non_manifold_edges=False)
    if e.n_points == 0:
        return 0
    ln = e.lines.reshape(-1, 3)[:, 1:]
    g = coo_matrix((np.ones(len(ln)), (ln[:, 0], ln[:, 1])), shape=(e.n_points,) * 2)
    return connected_components(g, directed=False)[0]


def _jitter(s: pv.PolyData, sigma: float = 0.01) -> pv.PolyData:
    """Deterministic 0.01 mm noise. Perfectly regular meshes make VMTK's Delaunay step degenerate
    (263 s and a 1e150 mm radius on a regular tube); real scans are never this regular."""
    s = s.copy()
    s.points = s.points + np.random.default_rng(0).normal(0.0, sigma, s.points.shape)
    return s


def _swept_tube(centre: np.ndarray, r: float, n_around: int = 64, jitter: bool = True) -> pv.PolyData:
    """Open tube of radius r around polyline `centre` (N,3), parallel-transport frames, jittered."""
    t = np.gradient(centre, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    seed = np.array([1.0, 0, 0]) if abs(t[0][0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.empty_like(centre)
    u[0] = np.cross(t[0], seed); u[0] /= np.linalg.norm(u[0])
    for i in range(1, len(centre)):
        w = u[i - 1] - np.dot(u[i - 1], t[i]) * t[i]
        u[i] = w / np.linalg.norm(w)
    v = np.cross(t, u)
    a = 2 * np.pi * np.arange(n_around) / n_around
    pts = centre[:, None, :] + r * (np.cos(a)[None, :, None] * u[:, None, :] + np.sin(a)[None, :, None] * v[:, None, :])
    n = len(centre)
    i, j = np.meshgrid(np.arange(n - 1), np.arange(n_around), indexing="ij")
    a0 = i * n_around + j; a1 = i * n_around + (j + 1) % n_around; b0 = a0 + n_around; b1 = a1 + n_around
    tris = np.r_[np.c_[a0.ravel(), a1.ravel(), b0.ravel()], np.c_[a1.ravel(), b1.ravel(), b0.ravel()]]
    s = pv.PolyData.from_regular_faces(pts.reshape(-1, 3), tris).clean()
    return _jitter(s) if jitter else s


def _line(p0, p1, step=0.2):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    n = int(np.ceil(np.linalg.norm(p1 - p0) / step)) + 1
    return p0 + np.linspace(0, 1, n)[:, None] * (p1 - p0)


def straight_tube(r: float = 2.0, length: float = 60.0) -> pv.PolyData:
    return _swept_tube(_line([0, 0, -length / 2], [0, 0, length / 2]), r)


def wide_tube(r: float = 3.0, length: float = 60.0) -> pv.PolyData:
    return straight_tube(r, length)


def bent_tube(r: float = 1.8, bend_radius: float = 15.0, angle_deg: float = 90.0, straight: float = 10.0) -> pv.PolyData:
    a = _line([0, 0, -straight], [0, 0, 0])
    phi = np.linspace(0, np.radians(angle_deg), int(np.ceil(bend_radius * np.radians(angle_deg) / 0.2)) + 1)
    arc = np.c_[bend_radius - bend_radius * np.cos(phi), np.zeros_like(phi), bend_radius * np.sin(phi)]
    end_t = np.array([np.sin(phi[-1]), 0, np.cos(phi[-1])])
    b = _line(arc[-1], arc[-1] + straight * end_t)
    return _swept_tube(np.r_[a[:-1], arc, b[1:]], r)


def _implicit(sdf, lo, hi, clips, spacing=0.15) -> pv.PolyData:
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    dims = np.ceil((hi - lo) / spacing).astype(int) + 1
    grid = pv.ImageData(dimensions=dims, spacing=(spacing,) * 3, origin=lo)
    grid["sdf"] = sdf(grid.points)
    s = grid.contour([0.0], scalars="sdf")
    for normal, origin in clips:  # keep the side opposite `normal`
        s = s.clip(normal=normal, origin=origin, invert=True)
    return _jitter(s.triangulate().clean())


def _tube_sdf(p, r):
    return np.hypot(p[:, 0], p[:, 1]) - r


def _sphere_sdf(p, c, r):
    return np.linalg.norm(p - np.asarray(c), axis=1) - r


def _branch_sdf(p, z0, r):  # branch along +x at height z0
    return np.maximum(np.hypot(p[:, 1], p[:, 2] - z0) - r, -p[:, 0])


def side_aneurysm(r: float = 2.0, sac_r: float = 3.0, sac_offset: float = 4.0, sac_z: float = 0.0,
                  length: float = 36.0) -> pv.PolyData:
    """Tube with a spherical side-wall sac on +y. Dome = (0, sac_offset+sac_r, sac_z)."""
    c = (0, sac_offset, sac_z)
    h = length / 2
    return _implicit(lambda p: np.minimum(_tube_sdf(p, r), _sphere_sdf(p, c, sac_r)),
                     (-max(r, sac_r) - 0.5, -r - 0.5, -h - 0.5), (max(r, sac_r) + 0.5, sac_offset + sac_r + 0.5, h + 0.5),
                     [((0, 0, 1), (0, 0, h)), ((0, 0, -1), (0, 0, -h))])


def side_branch(r: float = 2.0, branch_r: float = 0.8, branch_len: float = 10.0, length: float = 36.0) -> pv.PolyData:
    h, xe = length / 2, r + branch_len
    return _implicit(lambda p: np.minimum(_tube_sdf(p, r), _branch_sdf(p, 0.0, branch_r)),
                     (-r - 0.5, -r - 0.5, -h - 0.5), (xe + 0.5, r + 0.5, h + 0.5),
                     [((0, 0, 1), (0, 0, h)), ((0, 0, -1), (0, 0, -h)), ((1, 0, 0), (xe, 0, 0))])


def side_aneurysm_with_branch() -> pv.PolyData:
    """side_aneurysm() plus a r=0.8, 10 mm branch on +x at z=-4."""
    r, h, xe = 2.0, 18.0, 12.0
    return _implicit(lambda p: np.minimum.reduce([_tube_sdf(p, r), _sphere_sdf(p, (0, 4.0, 0), 3.0),
                                                  _branch_sdf(p, -4.0, 0.8)]),
                     (-3.5, -r - 0.5, -h - 0.5), (xe + 0.5, 7.5, h + 0.5),
                     [((0, 0, 1), (0, 0, h)), ((0, 0, -1), (0, 0, -h)), ((1, 0, 0), (xe, 0, 0))])


def side_aneurysm_with_near_branch() -> pv.PolyData:
    """side_aneurysm() plus a thin r=0.5 branch leaving the tube at z=5 towards +y, ending at y=9. Its
    centreline passes closer to the dome (0,7,0) than the parent vessel's does (real Aneurisk failure)."""
    r, h = 2.0, 18.0
    branch = lambda p: np.maximum(np.hypot(p[:, 0], p[:, 2] - 5.0) - 0.5, -p[:, 1])
    return _implicit(lambda p: np.minimum.reduce([_tube_sdf(p, r), _sphere_sdf(p, (0, 4.0, 0), 3.0), branch(p)]),
                     (-3.5, -r - 0.5, -h - 0.5), (3.5, 9.5, h + 0.5),
                     [((0, 0, 1), (0, 0, h)), ((0, 0, -1), (0, 0, -h)), ((0, 1, 0), (0, 9.0, 0))])


def _profile_tube_sdf(p, radius_of_z):
    return np.hypot(p[:, 0], p[:, 1]) - radius_of_z(p[:, 2])


def side_aneurysm_with_short_twig() -> pv.PolyData:
    """Aneurisk 0001's layout: side_aneurysm() on a long parent that narrows gradually from r=2 at z=8 to
    r=0.8 at z=40, plus a short r=0.5 twig leaving at z=6 towards +x and ending at x=4. Over everything
    downstream the twig's path is mostly wide parent (a high median radius); the parent's is mostly taper."""
    rz = lambda z: np.interp(z, [8.0, 40.0], [2.0, 0.8])
    return _implicit(lambda p: np.minimum.reduce([_profile_tube_sdf(p, rz), _sphere_sdf(p, (0, 4.0, 0), 3.0),
                                                  _branch_sdf(p, 6.0, 0.5)]),
                     (-3.5, -2.5, -18.5), (4.5, 7.5, 40.5),
                     [((0, 0, 1), (0, 0, 40.0)), ((0, 0, -1), (0, 0, -18.0)), ((1, 0, 0), (4.0, 0, 0))])


def side_aneurysm_tapered(r: float = 2.0, r_narrow: float = 0.9) -> pv.PolyData:
    """side_aneurysm() whose vessel narrows from r to r_narrow between z=5.0 and z=5.6: no single device
    fits both ends."""
    rz = lambda z: np.interp(z, [5.0, 5.6], [r, r_narrow])
    h = 18.0
    return _implicit(lambda p: np.minimum(_profile_tube_sdf(p, rz), _sphere_sdf(p, (0, 4.0, 0), 3.0)),
                     (-3.5, -r - 0.5, -h - 0.5), (3.5, 7.5, h + 0.5),
                     [((0, 0, 1), (0, 0, h)), ((0, 0, -1), (0, 0, -h))])


def fusiform() -> pv.PolyData:
    """Tube r=2 with a fusiform bulge (sphere r=3.5 on the axis at z=0): whole rings open under the neck."""
    h = 18.0
    return _implicit(lambda p: np.minimum(_tube_sdf(p, 2.0), _sphere_sdf(p, (0, 0, 0), 3.5)),
                     (-4.0, -4.0, -h - 0.5), (4.0, 4.0, h + 0.5),
                     [((0, 0, 1), (0, 0, h)), ((0, 0, -1), (0, 0, -h))])


def h_vessel() -> pv.PolyData:
    """Two parallel tubes (r=1.5, at x=-6 and x=+6, along z in [-15, 15]) joined by a r=1.2 bridge along x
    at z=0: four open ends, for several inlets (the two at z=-15 in the tests)."""
    def sdf(p):
        left = np.hypot(p[:, 0] + 6, p[:, 1]) - 1.5
        right = np.hypot(p[:, 0] - 6, p[:, 1]) - 1.5
        bridge = np.maximum(np.hypot(p[:, 1], p[:, 2]) - 1.2, np.abs(p[:, 0]) - 6)
        return np.minimum.reduce([left, right, bridge])
    return _implicit(sdf, (-8.0, -2.0, -15.5), (8.0, 2.0, 15.5),
                     [((0, 0, 1), (0, 0, 15.0)), ((0, 0, -1), (0, 0, -15.0))])
