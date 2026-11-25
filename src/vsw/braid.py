"""Lay braid wires onto the expanded envelope with conserved wire length."""
from dataclasses import dataclass

import numpy as np

from vsw.device import BraidedDevice

RECORD_EVERY = 10  # keep every 10th integration point (0.05 mm apart at ds = 0.005)


class BraidError(RuntimeError):
    pass


@dataclass
class Braid:
    wires: list[np.ndarray]   # each (M,3): wire centre line
    uv: list[np.ndarray]      # each (M,2): (fractional row index, v in radians)
    direction: np.ndarray     # (n_wires,) ±1
    design_length: float
    u_start: float


def _sample(points: np.ndarray, ri: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinear interpolation of the (n_u,n_v,3) grid at fractional rows `ri` and angles `v` (periodic)."""
    n_u, n_v, _ = points.shape
    ri = np.clip(ri, 0.0, n_u - 1.0)
    r0 = np.minimum(np.floor(ri).astype(int), n_u - 2)
    fr = (ri - r0)[:, None]
    cv = (v % (2 * np.pi)) / (2 * np.pi) * n_v
    c0 = np.floor(cv).astype(int) % n_v
    c1 = (c0 + 1) % n_v
    fc = (cv - np.floor(cv))[:, None]
    p00, p01 = points[r0, c0], points[r0, c1]
    p10, p11 = points[r0 + 1, c0], points[r0 + 1, c1]
    return (1 - fr) * ((1 - fc) * p00 + fc * p01) + fr * ((1 - fc) * p10 + fc * p11)


def lay_braid(points: np.ndarray, u: np.ndarray, device: BraidedDevice, u_start: float,
              ds: float = 0.005) -> Braid:
    """Integrate every wire across the surface in 3D steps of `ds`, at the local helix angle for the local
    envelope radius, until each has its full design length. Raises BraidError if a wire runs off the end."""
    n_u, n_v, _ = points.shape
    n = device.n_wires
    half = n // 2
    direction = np.where(np.arange(n) < half, 1, -1)
    ri = np.full(n, np.interp(u_start, u, np.arange(n_u, dtype=float)))
    v = 2 * np.pi * (np.arange(n) % half) / half
    hv = 2 * np.pi / n_v
    total = device.wire_length
    n_steps = int(np.ceil(total / ds))
    rec_p, rec_uv = [_sample(points, ri, v)], [np.c_[ri, v]]
    done = 0.0
    sin0 = np.sin(np.radians(device.braid_angle_deg))
    for k in range(n_steps):
        step = min(ds, total - done)
        e_r = _sample(points, ri + 0.5, v) - _sample(points, ri - 0.5, v)
        e_r /= np.where((ri + 0.5 <= n_u - 1) & (ri - 0.5 >= 0), 1.0, 0.5)[:, None]
        e_v = (_sample(points, ri, v + hv) - _sample(points, ri, v - hv)) / (2 * hv)
        len_r = np.linalg.norm(e_r, axis=1)
        r_local = np.linalg.norm(e_v, axis=1)
        sin_a = np.minimum(1.0, sin0 * r_local / device.rated_envelope_radius)
        cos_a = np.sqrt(1.0 - sin_a ** 2)
        ri = ri + cos_a * step / np.maximum(len_r, 1e-12)
        v = v + direction * sin_a * step / np.maximum(r_local, 1e-12)
        done += step
        if np.any(ri > n_u - 1):
            raise BraidError(f"the braid ran off the end of the expanded surface after {done:.1f} of "
                             f"{total:.1f} mm of wire; the envelope is too short for this device here")
        if (k + 1) % RECORD_EVERY == 0 or k == n_steps - 1:
            rec_p.append(_sample(points, ri, v))
            rec_uv.append(np.c_[ri, v])
    P = np.stack(rec_p, axis=1)   # (n, M, 3)
    UV = np.stack(rec_uv, axis=1)
    return Braid(wires=[P[i] for i in range(n)], uv=[UV[i] for i in range(n)], direction=direction,
                 design_length=total, u_start=float(u_start))
