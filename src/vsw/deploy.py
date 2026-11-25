"""GPU expansion of the stent envelope (surface through the wire centres) against the vessel wall."""
import time
from dataclasses import dataclass

import numpy as np
import warp as wp
from scipy import ndimage

from vsw.device import BraidedDevice
from vsw.field import MAX_DIST, WallField, wall_query
from vsw.placement import Placement

FREE, CONTACT, CAPPED = 0, 1, 2
WALL, ANEURYSM_OPENING, BRANCH_OPENING = 0, 1, 2

STEP = 0.005     # mm of outward push per step (a third of a wire diameter)
SMOOTH = 0.2     # fraction of the way to the neighbour average per step
CHECK_EVERY = 25


@dataclass
class Envelope:
    u: np.ndarray        # (n_u,) arc length along the path
    n_v: int
    centres: np.ndarray  # (n_u,3)
    tangents: np.ndarray  # (n_u,3)
    frames: np.ndarray   # (n_u,2,3) parallel-transported unit normals e1, e2
    points: np.ndarray   # (n_u,n_v,3)


@dataclass
class ExpansionResult:
    points: np.ndarray   # (n_u,n_v,3)
    state: np.ndarray    # (n_u,n_v) int8: FREE / CONTACT / CAPPED
    converged: bool
    steps: int
    seconds: float
    frames: np.ndarray   # (F,n_u,n_v,3) float32


def make_envelope(placement: Placement, du: float = 0.05, n_v: int = 96, margin: float = 0.2) -> Envelope:
    path = placement.path
    L = placement.s_end - placement.s_start
    u0 = max(0.0, placement.s_start - margin * L)
    # downstream, reach as far as a fully stretched wire could, so a braid that lengthens in a narrowing
    # vessel never runs off the surface (unless the vessel itself ends)
    u1 = min(path.length, max(placement.s_end + margin * L, placement.s_start + placement.device.wire_length))
    u = np.linspace(u0, u1, int(np.ceil((u1 - u0) / du)) + 1)
    centres = np.array([path.point_at(s) for s in u])
    tangents = np.array([path.tangent_at(s) for s in u])
    e1 = np.empty_like(centres)
    seed = np.array([1.0, 0, 0]) if abs(tangents[0][0]) < 0.9 else np.array([0, 1.0, 0])
    e1[0] = np.cross(tangents[0], seed)
    e1[0] /= np.linalg.norm(e1[0])
    for i in range(1, len(u)):
        w = e1[i - 1] - np.dot(e1[i - 1], tangents[i]) * tangents[i]
        e1[i] = w / np.linalg.norm(w)
    e2 = np.cross(tangents, e1)
    r0 = min(0.3, 0.5 * float(np.min([path.radius_at(s) for s in u])))
    th = 2 * np.pi * np.arange(n_v) / n_v
    pts = centres[:, None, :] + r0 * (np.cos(th)[None, :, None] * e1[:, None, :] + np.sin(th)[None, :, None] * e2[:, None, :])
    return Envelope(u=u, n_v=n_v, centres=centres, tangents=tangents, frames=np.stack([e1, e2], axis=1), points=pts)


@wp.kernel
def _step(x: wp.array(dtype=wp.vec3), x_new: wp.array(dtype=wp.vec3), centres: wp.array(dtype=wp.vec3),
          tangents: wp.array(dtype=wp.vec3), state: wp.array(dtype=wp.int32), moved: wp.array(dtype=float),
          mesh: wp.uint64, n_u: int, n_v: int, step: float, smooth: float, wire_r: float, r_cap: float):
    i = wp.tid()
    row = i / n_v
    col = i - row * n_v
    p = x[i]
    if state[i] != 0:
        x_new[i] = p
        moved[i] = 0.0
        return
    up = wp.min(row + 1, n_u - 1)
    dn = wp.max(row - 1, 0)
    lf = (col + n_v - 1) % n_v
    rt = (col + 1) % n_v
    avg = (x[row * n_v + lf] + x[row * n_v + rt] + x[up * n_v + col] + x[dn * n_v + col]) * 0.25
    c = centres[row]
    t = tangents[row]
    rel = p - c
    rad = rel - wp.dot(rel, t) * t
    radial = wp.normalize(rad)
    q = p + step * radial + smooth * (avg - p)
    # keep the point in its row's plane
    rel = q - c
    q = c + (rel - wp.dot(rel, t) * t)
    s = 0
    # rated-radius cap
    rq = wp.length(q - c)
    if rq >= r_cap:
        q = c + r_cap * wp.normalize(q - c)
        s = 2
    # wall: stay at least one wire radius inside. Re-check after each push: near a sharp ridge (an
    # aneurysm rim) the push away from one face can bring the point within a wire radius of another.
    for _k in range(4):
        w = wall_query(mesh, q, MAX_DIST)
        if w[3] <= -wire_r * 0.999:
            break
        cp = wp.vec3(w[0], w[1], w[2])
        dirn = q - cp
        if w[3] > 0.0:
            dirn = cp - q
        if wp.length(dirn) < 1.0e-9:
            dirn = c - cp
        q = cp + wire_r * wp.normalize(dirn)
        s = 1
    x_new[i] = q
    state[i] = s
    moved[i] = wp.length(q - p)


def expand(envelope: Envelope, field: WallField, device: BraidedDevice, max_steps: int = 20000,
           tol: float = 1e-5, frame_every: int = 50) -> ExpansionResult:
    t0 = time.time()
    dev = field.device
    n_u, n_v = len(envelope.u), envelope.n_v
    n = n_u * n_v
    x = wp.array(envelope.points.reshape(-1, 3).astype(np.float32), dtype=wp.vec3, device=dev)
    x_new = wp.zeros(n, dtype=wp.vec3, device=dev)
    c = wp.array(envelope.centres.astype(np.float32), dtype=wp.vec3, device=dev)
    t = wp.array(envelope.tangents.astype(np.float32), dtype=wp.vec3, device=dev)
    state = wp.zeros(n, dtype=wp.int32, device=dev)
    moved = wp.zeros(n, dtype=float, device=dev)
    frames = [envelope.points.astype(np.float32)]
    converged, steps = False, 0
    for steps in range(1, max_steps + 1):
        wp.launch(_step, dim=n, inputs=[x, x_new, c, t, state, moved, field.mesh.id, n_u, n_v, STEP, SMOOTH,
                                        device.wire_radius, device.rated_envelope_radius], device=dev)
        x, x_new = x_new, x
        if steps % frame_every == 0:
            frames.append(x.numpy().reshape(n_u, n_v, 3))
        if steps % CHECK_EVERY == 0:
            m = moved.numpy()
            if not np.all(np.isfinite(m)):
                break
            if m.max() < tol:
                converged = True
                break
    pts = x.numpy().reshape(n_u, n_v, 3).astype(float)
    if not np.all(np.isfinite(pts)):
        converged = False
    frames.append(pts.astype(np.float32))
    return ExpansionResult(points=pts, state=state.numpy().reshape(n_u, n_v).astype(np.int8), converged=converged,
                           steps=steps, seconds=time.time() - t0, frames=np.stack(frames))


FLOATING_RING = 0.9  # a ring this fully capped is floating in a too-wide vessel, not crossing an opening


REACH = 0.1  # mm: a capped point whose wall is this close counts as touching it (the apposition limit)


def classify_openings(result: ExpansionResult, aneurysm_point: np.ndarray,
                      neck_rows: np.ndarray | None = None, field: WallField | None = None,
                      wire_radius: float = 0.0) -> np.ndarray:
    """WALL everywhere except CAPPED patches: the one nearest the aneurysm point among those overlapping
    `neck_rows` (all rows when None) is ANEURYSM_OPENING, the others BRANCH_OPENING. Rings that are almost
    entirely capped are floating in a vessel wider than the device and stay WALL, so apposition fails
    there. 4-neighbour components, wrapping around the stent."""
    capped = result.state == CAPPED
    if field is not None and capped.any():
        # stopped by the rated radius but within reach of the wall: that is contact, not an opening
        d, _ = field.signed_distance(result.points[capped])
        idx = np.argwhere(capped)
        touching = (-d - wire_radius) <= REACH
        capped[idx[touching, 0], idx[touching, 1]] = False
    floating = capped.mean(axis=1) >= FLOATING_RING
    if neck_rows is not None:
        floating &= ~neck_rows   # under a wide or fusiform neck whole rings are legitimately open
    capped[floating] = False
    lab, n = ndimage.label(capped)
    if n == 0:
        return np.full(capped.shape, WALL, np.int8)
    # merge components across the seam between the last and first column
    parent = list(range(n + 1))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in zip(lab[:, -1], lab[:, 0]):
        if a and b:
            parent[find(a)] = find(b)
    roots = np.array([find(k) for k in range(n + 1)])
    lab = roots[lab]
    ids = [k for k in np.unique(lab) if k]
    if neck_rows is not None:
        ids_neck = [k for k in ids if (lab[neck_rows] == k).any()]
    else:
        ids_neck = ids
    out = np.full(capped.shape, WALL, np.int8)
    out[capped] = BRANCH_OPENING
    if ids_neck:
        dist = {k: np.min(np.linalg.norm(result.points[lab == k] - aneurysm_point, axis=1)) for k in ids_neck}
        out[lab == min(dist, key=dist.get)] = ANEURYSM_OPENING
    return out
