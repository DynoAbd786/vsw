"""Lay braid wires onto the expanded envelope.

A braid's interlacing keeps the wires of each direction evenly spaced around the stent, so the braid is
laid ring by ring: at every cross-section the wires sit at equal distances around the circumference and
share one twist rate, set by that ring's size (helix angle from the conserved wire segment length). Every
wire therefore keeps the same design length. (Integrating each wire on its own made wires drift apart and
bunch on non-round vessels: spacing ratios of 2 to 400 on Aneurisk.)"""
from dataclasses import dataclass

import numpy as np

from vsw.device import BraidedDevice

MAX_SIN = 0.999  # keep the helix angle below 90° when a ring is wider than the rated size


class BraidError(RuntimeError):
    pass


@dataclass
class Braid:
    wires: list[np.ndarray]   # each (M,3): wire centre line
    uv: list[np.ndarray]      # each (M,2): (fractional row index, v in radians)
    direction: np.ndarray     # (n_wires,) ±1
    design_length: float
    u_start: float


def _ring_tables(points: np.ndarray):
    """Per row: cumulative arc length at each column (n_u, n_v+1) and perimeter (n_u,)."""
    closed = np.concatenate([points, points[:, :1]], axis=1)
    seg = np.linalg.norm(np.diff(closed, axis=1), axis=2)
    cum = np.concatenate([np.zeros((points.shape[0], 1)), np.cumsum(seg, axis=1)], axis=1)
    return cum, cum[:, -1]


def _place(points: np.ndarray, cum: np.ndarray, row: int, frac: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Points at fractions `frac` of the perimeter of `row`, and their fractional column index."""
    n_v = points.shape[1]
    s = (frac % 1.0) * cum[row, -1]
    col = np.interp(s, cum[row], np.arange(n_v + 1, dtype=float))
    c0 = np.minimum(np.floor(col).astype(int), n_v - 1)
    f = (col - c0)[:, None]
    p = (1 - f) * points[row, c0 % n_v] + f * points[row, (c0 + 1) % n_v]
    return p, col % n_v


def lay_braid(points: np.ndarray, u: np.ndarray, device: BraidedDevice, u_start: float, toward: int = 1,
              partial: bool = False) -> Braid:
    """Wires from the row at `u_start`, walking downstream (toward=+1) or upstream (toward=-1), each until its
    own 3D length reaches the design length (so in a bend or over a one-sided bulge the wire ends are
    slightly staggered, as in a real braid). The twist per ring is shared, which keeps the wires evenly
    spaced. Raises BraidError if the envelope ends first, unless `partial` (a replay frame: the rest of
    the wire is still in the catheter), when the wires stop there."""
    if toward not in (1, -1):
        raise ValueError("toward is +1 (downstream) or -1 (upstream)")
    n_u, n_v, _ = points.shape
    n = device.n_wires
    half = n // 2
    direction = np.where(np.arange(n) < half, 1, -1)
    material = (np.arange(n) % half) / half          # each wire's place in its direction's set
    cum, perimeter = _ring_tables(points)
    step = np.linalg.norm(np.diff(points, axis=0), axis=2).mean(axis=1)   # mean distance to the next ring
    sin0 = np.sin(np.radians(device.braid_angle_deg))
    total = device.wire_length
    i = int(round(float(np.interp(u_start, u, np.arange(n_u, dtype=float)))))
    phase = 0.0
    p_prev, c_prev = _place(points, cum, i, material + direction * phase)
    done = np.zeros(n)
    active = np.ones(n, bool)
    wires = [[p_prev[k]] for k in range(n)]
    uvs = [[(float(i), 2 * np.pi * c_prev[k] / n_v)] for k in range(n)]
    while active.any():
        j = i + toward
        if not 0 <= j < n_u:
            if partial:
                break
            raise BraidError(f"the braid ran off the end of the expanded surface after {done[active].min():.1f} of "
                             f"{total:.1f} mm of wire; the envelope is too short for this device here")
        r = 0.5 * (perimeter[i] + perimeter[j]) / (2 * np.pi)
        sin_a = min(MAX_SIN, sin0 * r / device.rated_envelope_radius)
        cos_a = np.sqrt(1 - sin_a ** 2)
        phase += (sin_a / cos_a) * step[min(i, j)] / (2 * np.pi * r)
        p_new, c_new = _place(points, cum, j, material + direction * phase)
        chord = np.linalg.norm(p_new - p_prev, axis=1)
        for k in np.nonzero(active)[0]:
            if done[k] + chord[k] >= total:                 # this wire ends between the two rings
                t = (total - done[k]) / max(chord[k], 1e-12)
                wires[k].append((1 - t) * p_prev[k] + t * p_new[k])
                dc = (c_new[k] - c_prev[k] + n_v / 2) % n_v - n_v / 2
                uvs[k].append((i + toward * t, 2 * np.pi * ((c_prev[k] + t * dc) % n_v) / n_v))
                done[k] = total
                active[k] = False
            else:
                wires[k].append(p_new[k])
                uvs[k].append((float(j), 2 * np.pi * c_new[k] / n_v))
                done[k] += chord[k]
        p_prev, c_prev = p_new, c_new
        i = j
    return Braid(wires=[np.asarray(w) for w in wires], uv=[np.asarray(x) for x in uvs], direction=direction,
                 design_length=total, u_start=float(u_start))
