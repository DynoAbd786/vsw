"""GPU expansion of the stent envelope (surface through the wire centres) against the vessel wall."""
import dataclasses
import time
from dataclasses import dataclass

import numpy as np
import warp as wp
from scipy import ndimage

from vsw.device import BraidedDevice
from vsw.field import MAX_DIST, WallField, wall_query
from vsw.placement import Placement

FREE, CONTACT, CAPPED, SHEATHED = 0, 1, 2, 3   # SHEATHED: still in the microcatheter
WALL, ANEURYSM_OPENING, BRANCH_OPENING = 0, 1, 2

STEP = 0.005     # mm of outward push per step (a third of a wire diameter)
SMOOTH = 0.2     # fraction of the way to the neighbour average per step
CHECK_EVERY = 25
CONE_DIAMETERS = 1.5   # a ring opens within about this many rated diameters of the microcatheter tip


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
    front: np.ndarray | None = None   # (F,) first released ring per frame (rings >= it have left the catheter)


def make_envelope(placement: Placement, du: float = 0.05, n_v: int = 96, margin: float = 0.2) -> Envelope:
    path = placement.path
    L = placement.s_end - placement.s_start
    # the braid is laid from the far end (s_end) back towards the catheter: upstream, reach as far as a fully
    # stretched wire could, so a braid that lengthens in a narrowing vessel never runs off the surface
    # (unless the vessel itself ends)
    u0 = max(0.0, min(placement.s_start - margin * L, placement.s_end - placement.device.wire_length))
    u1 = min(path.length, placement.s_end + margin * L)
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
def _release(state: wp.array(dtype=wp.int32), first: int):
    i = wp.tid()
    if i >= first and state[i] == 3:   # SHEATHED -> FREE once the ring has left the microcatheter
        state[i] = 0


def release_interval(envelope: Envelope, device: BraidedDevice) -> int:
    """Steps between releasing one ring and the next, so a ring opens within CONE_DIAMETERS rated diameters
    of the catheter tip: (steps to open freely) / (rings in that cone)."""
    r0 = float(np.linalg.norm(envelope.points[0, 0] - envelope.centres[0]))
    free_steps = max(device.rated_envelope_radius - r0, 0.0) / STEP
    du = float(np.mean(np.diff(envelope.u)))
    cone_rows = CONE_DIAMETERS * 2 * device.rated_envelope_radius / du
    return max(1, int(np.ceil(free_steps / cone_rows)))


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
           tol: float = 1e-5, frame_every: int = 25,
           release_span: tuple[float, float] | None = None) -> ExpansionResult:
    """Unsheathing: every ring starts in the microcatheter at the crimped radius; rings are released one at a
    time from the downstream (far) end, as the device is pushed out, and each released ring expands until
    it touches the wall or reaches the rated radius. Converged once all are out and nothing moves.

    `release_span` (u_lo, u_hi): only rings in it are released one by one. Rings downstream of it are
    released at the first step and rings upstream of it at once when the front reaches u_lo: outside the
    stent's span the envelope is only room for the braid to lengthen into, and releasing it ring by ring
    tripled the steps and frames."""
    t0 = time.time()
    dev = field.device
    n_u, n_v = len(envelope.u), envelope.n_v
    n = n_u * n_v
    x = wp.array(envelope.points.reshape(-1, 3).astype(np.float32), dtype=wp.vec3, device=dev)
    x_new = wp.zeros(n, dtype=wp.vec3, device=dev)
    c = wp.array(envelope.centres.astype(np.float32), dtype=wp.vec3, device=dev)
    t = wp.array(envelope.tangents.astype(np.float32), dtype=wp.vec3, device=dev)
    state = wp.full(n, SHEATHED, dtype=wp.int32, device=dev)
    moved = wp.zeros(n, dtype=float, device=dev)
    every = release_interval(envelope, device)
    if release_span is None:
        lo_row, hi_row = 0, n_u - 1
    else:
        lo_row = int(np.clip(np.searchsorted(envelope.u, release_span[0]), 0, n_u - 1))
        hi_row = int(np.clip(np.searchsorted(envelope.u, release_span[1]), lo_row, n_u - 1))
    frames, fronts = [envelope.points.astype(np.float32)], [n_u]
    converged, steps, front = False, 0, n_u
    for steps in range(1, max_steps + 1):
        if front > 0 and (steps - 1) % every == 0:
            front = hi_row if front == n_u else front - 1 if front > lo_row else 0
            wp.launch(_release, dim=n, inputs=[state, front * n_v], device=dev)
        wp.launch(_step, dim=n, inputs=[x, x_new, c, t, state, moved, field.mesh.id, n_u, n_v, STEP, SMOOTH,
                                        device.wire_radius, device.rated_envelope_radius], device=dev)
        x, x_new = x_new, x
        if steps % frame_every == 0:
            frames.append(x.numpy().reshape(n_u, n_v, 3))
            fronts.append(front)
        if steps % CHECK_EVERY == 0 and front == 0:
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
    fronts.append(front)
    return ExpansionResult(points=pts, state=state.numpy().reshape(n_u, n_v).astype(np.int8), converged=converged,
                           steps=steps, seconds=time.time() - t0, frames=np.stack(frames), front=np.array(fronts))


FLOATING_RING = 0.9  # a ring this fully capped is floating in a too-wide vessel, not crossing an opening


REACH = 0.1  # mm: a capped point whose wall is this close counts as touching it (the apposition limit)


SMOOTH_PASSES = 3
RIM_CELLS = 3  # ~0.15 mm along the stent, ~0.35 mm around it


def bridge_openings(result: ExpansionResult, envelope: Envelope, field: WallField,
                    device: BraidedDevice) -> ExpansionResult:
    """Span openings with a smooth surface instead of the rated-radius balloon.

    Expanding every point on its own leaves the stent at its rated radius over an opening and pulled in to
    the wall right next to it: a ledge at the rim that the braid then crumples over. A real braided tube is
    stiff and spans the neck smoothly. Here the radius of every point not in wall contact is solved as a
    harmonic surface from the wall-contact points around it (never beyond the rated radius), the whole
    surface is lightly smoothed, and points are pushed back inside the wall."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    P = result.points
    n_u, n_v, _ = P.shape
    C = envelope.centres[:, None, :]
    T = envelope.tangents[:, None, :]
    q = P - C
    q = q - (q * T).sum(-1, keepdims=True) * T
    r = np.linalg.norm(q, axis=-1)
    dirs = q / np.maximum(r, 1e-12)[..., None]
    # every point not in wall contact is re-solved (over the opening and the rim just under its edge);
    # the contact points hold the surface
    # ...and the contact points within RIM_CELLS of it, so the surface does not follow a sharp rim ridge
    opening = result.state != CONTACT
    if opening.any():
        grown = np.pad(opening, ((0, 0), (RIM_CELLS, RIM_CELLS)), mode="wrap")
        grown = ndimage.binary_dilation(grown, iterations=RIM_CELLS)[:, RIM_CELLS:-RIM_CELLS]
        opening = grown
    if opening.any() and not opening.all():
        idx = -np.ones((n_u, n_v), int)
        cells = np.argwhere(opening)
        idx[opening] = np.arange(len(cells))
        rows, cols, vals = [], [], []
        rhs = np.zeros(len(cells))
        for k, (i, j) in enumerate(cells):
            nbrs = [(i, (j - 1) % n_v), (i, (j + 1) % n_v)] + [(ii, j) for ii in (i - 1, i + 1) if 0 <= ii < n_u]
            rows.append(k); cols.append(k); vals.append(float(len(nbrs)))
            for ii, jj in nbrs:
                if opening[ii, jj]:
                    rows.append(k); cols.append(idx[ii, jj]); vals.append(-1.0)
                else:
                    rhs[k] += r[ii, jj]
        A = coo_matrix((vals, (rows, cols)), shape=(len(cells),) * 2).tocsr()
        r = r.copy()
        r[opening] = np.minimum(spsolve(A, rhs), device.rated_envelope_radius)
    for _ in range(SMOOTH_PASSES):  # remove the roughness copied from the wall's facets
        avg = (np.roll(r, 1, 1) + np.roll(r, -1, 1) + np.r_[r[:1], r[:-1]] + np.r_[r[1:], r[-1:]]) / 4
        r = 0.5 * r + 0.5 * avg
    new = C + r[..., None] * dirs
    new = field.push_inside(new.reshape(-1, 3), device.wire_radius).reshape(n_u, n_v, 3)
    frames = np.concatenate([result.frames, new[None].astype(np.float32)])
    front = None if result.front is None else np.r_[result.front, 0]
    return dataclasses.replace(result, points=new, frames=frames, front=front)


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
    if ids_neck and aneurysm_point is not None:      # without an aneurysm point every opening is a branch
        dist = {k: np.min(np.linalg.norm(result.points[lab == k] - aneurysm_point, axis=1)) for k in ids_neck}
        out[lab == min(dist, key=dist.get)] = ANEURYSM_OPENING
    return out
