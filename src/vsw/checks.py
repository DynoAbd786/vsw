"""Automatic pass/fail checks on a deployment, and metal coverage over the aneurysm opening."""
from dataclasses import dataclass

import numpy as np
import pyvista as pv
from scipy.spatial import cKDTree

from vsw.braid import Braid
from vsw.deploy import ANEURYSM_OPENING, WALL, ExpansionResult
from vsw.device import BraidedDevice
from vsw.export import mesh_report
from vsw.field import WallField


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool | None      # None: not applicable
    value: float
    limit: float
    detail: str = ""
    kind: str = "finding"    # "tool": vsw did something wrong; "finding": what happened in this anatomy


def _all_points(braid: Braid) -> np.ndarray:
    return np.concatenate(braid.wires)


def _labels_at(braid: Braid, labels: np.ndarray) -> np.ndarray:
    n_u, n_v = labels.shape
    uv = np.concatenate(braid.uv)
    ri = np.clip(np.rint(uv[:, 0]).astype(int), 0, n_u - 1)
    cj = np.rint((uv[:, 1] % (2 * np.pi)) / (2 * np.pi) * n_v).astype(int) % n_v
    return labels[ri, cj]


def check_no_penetration(braid: Braid, field: WallField, device: BraidedDevice, tol: float = 0.005) -> Check:
    d, _ = field.signed_distance(_dense_wires(braid, 0.002))   # between vertices too, every 2 µm
    value = float(d.max() + device.wire_radius)  # how far the wire surface pokes past the wall
    return Check("no_penetration", value <= tol, value, tol, "max along the wires (every 2 µm) of wall distance + wire radius", kind="tool")


def check_aneurysm_opening(labels: np.ndarray, has_aneurysm: bool = True) -> Check:
    if not has_aneurysm:
        return Check("aneurysm_opening", None, 0.0, 1.0, "no aneurysm point marked")
    n = int((labels == ANEURYSM_OPENING).sum())
    return Check("aneurysm_opening", n > 0, float(n), 1.0,
                 "" if n else "the stent crosses no opening at the aneurysm neck")


def check_end_squeeze(placement) -> Check:
    """How much the vessel squeezes the device at its narrower end, against the usual 30%."""
    from vsw.placement import MAX_COMPRESSION, _end_diameters
    d = min(_end_diameters(placement.path, placement.s_start, placement.s_end))
    squeeze = max(0.0, 1.0 - d / placement.device.diameter)
    return Check("end_squeeze", squeeze <= MAX_COMPRESSION, squeeze, MAX_COMPRESSION,
                 f"narrower end {d:.2f} mm in a {placement.device.diameter} mm device")


OPENING_BAND = 0.5  # mm around an opening where wires may lift off its rim without counting


def check_apposition(braid: Braid, field: WallField, device: BraidedDevice, labels: np.ndarray,
                     limit: float = 0.1, envelope_points: np.ndarray | None = None) -> Check:
    lab = _labels_at(braid, labels)
    on_wall = lab == WALL
    if envelope_points is not None and (labels != WALL).any():
        opening_pts = envelope_points[labels != WALL]
        near, _ = cKDTree(opening_pts).query(_all_points(braid), distance_upper_bound=OPENING_BAND)
        on_wall &= ~np.isfinite(near)
    if not on_wall.any():
        return Check("apposition", False, float("inf"), limit, "no wire touches the wall anywhere")
    d, _ = field.signed_distance(_all_points(braid)[on_wall])
    gap = -d - device.wire_radius
    value = float(gap.max())
    frac_open = 1.0 - on_wall.mean()
    return Check("apposition", value <= limit, value, limit,
                 f"max gap between wire surface and wall; {frac_open:.1%} of wire points lie over openings")


def check_wire_lengths(braid: Braid, device: BraidedDevice, rtol: float = 0.01) -> Check:
    lengths = np.array([np.linalg.norm(np.diff(w, axis=0), axis=1).sum() for w in braid.wires])
    value = float(np.max(np.abs(lengths / device.wire_length - 1.0)))
    return Check("wire_lengths", value <= rtol, value, rtol, f"design wire length {device.wire_length:.2f} mm", kind="tool")


def check_spacing(braid: Braid, n_samples: int = 50, limit: float = 1.5) -> Check:
    """At rows spread over the braid, the real 3D gaps between neighbouring same-direction wires."""
    lo = max(uv[:, 0].min() for uv in braid.uv)
    hi = min(uv[:, 0].max() for uv in braid.uv)
    worst = 1.0
    for r in np.linspace(lo, hi, n_samples + 2)[1:-1]:
        for sgn in (1, -1):
            vs, ps = [], []
            for w, uv, dirn in zip(braid.wires, braid.uv, braid.direction):
                if dirn != sgn:
                    continue
                k = int(np.argmin(np.abs(uv[:, 0] - r)))
                vs.append(uv[k, 1] % (2 * np.pi))
                ps.append(w[k])
            if len(vs) < 2:
                continue
            ps = np.asarray(ps)[np.argsort(vs)]
            gaps = np.linalg.norm(np.roll(ps, -1, axis=0) - ps, axis=1)
            worst = max(worst, float(gaps.max() / max(np.median(gaps), 1e-12)))
    return Check("spacing", worst <= limit, worst, limit, "largest / median 3D gap between same-direction wires")


def check_kinks(braid: Braid, device: BraidedDevice, step: float = 0.1) -> Check:
    """Largest bend between consecutive `step`-long pieces of any wire, against the bend the wire can take:
    step / minimum bend radius (from the device's wire radius and maximum strain)."""
    limit = float(np.degrees(step / device.min_bend_radius))
    worst = 0.0
    for w in braid.wires:
        seg = np.linalg.norm(np.diff(w, axis=0), axis=1)
        s = np.r_[0.0, np.cumsum(seg)]
        if s[-1] < 3 * step:
            continue
        q = np.stack([np.interp(np.arange(0, s[-1], step), s, w[:, k]) for k in range(3)], axis=1)
        t = np.diff(q, axis=0)
        t /= np.maximum(np.linalg.norm(t, axis=1), 1e-12)[:, None]
        ang = np.degrees(np.arccos(np.clip((t[:-1] * t[1:]).sum(1), -1.0, 1.0)))
        worst = max(worst, float(ang.max()) if len(ang) else 0.0)
    return Check("kinks", worst <= limit, worst, limit,
                 f"largest bend between {step} mm pieces of a wire (degrees); minimum bend radius "
                 f"{device.min_bend_radius:.3f} mm at {device.max_wire_strain:.0%} wire strain")


def check_converged(result: ExpansionResult, max_steps: int = 20000) -> Check:
    finite = bool(np.all(np.isfinite(result.points)))
    ok = result.converged and finite
    return Check("converged", ok, float(result.steps), float(max_steps),
                 "" if ok else ("NaN in expansion" if not finite else "expansion hit the step limit"), kind="tool")


def check_outputs(stent: pv.PolyData, fluid: pv.PolyData | None, fluid_error: str | None) -> Check:
    problems = []
    if stent.n_open_edges:
        problems.append(f"stent has {stent.n_open_edges} open edges")
    if fluid is None:
        problems.append(f"no fluid solid: {fluid_error}")
    else:
        rep = mesh_report(fluid)
        if rep["open_edges"]:
            problems.append(f"fluid has {rep['open_edges']} open edges")
        if not rep["manifold"]:
            problems.append("fluid is not manifold")
        if rep["bodies"] != 1:
            problems.append(f"fluid has {rep['bodies']} separate solids")
    return Check("outputs", not problems, float(len(problems)), 0.0, "; ".join(problems), kind="tool")


def _dense_wires(braid: Braid, step: float = 0.005) -> np.ndarray:
    out = []
    for w in braid.wires:
        seg = np.linalg.norm(np.diff(w, axis=0), axis=1)
        k = max(1, int(np.ceil(seg.max() / step)))
        t = np.linspace(0, 1, k, endpoint=False)
        out.append((w[:-1, None, :] + t[None, :, None] * (w[1:] - w[:-1])[:, None, :]).reshape(-1, 3))
        out.append(w[-1:])
    return np.concatenate(out)


MIN_OPENING_AREA = 0.2   # mm²: smaller open patches (a cell or two, often at the stent ends) are not reported


def _coverage(braid: Braid, points: np.ndarray, cells: np.ndarray, device: BraidedDevice, sample: float = 0.01,
              with_area: bool = False):
    """Fraction of the expanded-envelope surface over `cells` (a (n_u, n_v) mask) covered by wire (and, with
    `with_area`, that surface's area in mm²)."""
    n_u, n_v, _ = points.shape
    ii, jj = np.nonzero(cells[:-1])
    if len(ii) == 0:
        return (None, 0.0) if with_area else None
    p00 = points[ii, jj]
    du = points[ii + 1, jj] - p00
    dv = points[ii, (jj + 1) % n_v] - p00
    ku = max(1, int(np.ceil(np.linalg.norm(du, axis=1).max() / sample)))
    kv = max(1, int(np.ceil(np.linalg.norm(dv, axis=1).max() / sample)))
    a = (np.arange(ku) + 0.5) / ku
    b = (np.arange(kv) + 0.5) / kv
    A, B = np.meshgrid(a, b, indexing="ij")
    samples = p00[:, None, :] + A.ravel()[None, :, None] * du[:, None, :] + B.ravel()[None, :, None] * dv[:, None, :]
    weight = np.repeat(np.linalg.norm(np.cross(du, dv), axis=1) / (ku * kv), ku * kv)
    d, _ = cKDTree(_dense_wires(braid)).query(samples.reshape(-1, 3), distance_upper_bound=device.wire_radius)
    covered = d < device.wire_radius
    fraction = float((weight * covered).sum() / weight.sum())
    return (fraction, float(weight.sum())) if with_area else fraction


def metal_coverage(braid: Braid, points: np.ndarray, labels: np.ndarray, device: BraidedDevice,
                   sample: float = 0.01) -> float | None:
    """Fraction of the aneurysm-opening surface (of the expanded envelope) covered by wire."""
    return _coverage(braid, points, labels == ANEURYSM_OPENING, device, sample)


def opening_coverage(braid: Braid, points: np.ndarray, labels: np.ndarray, device: BraidedDevice) -> list[dict]:
    """Every opening the stent crosses (connected opening cells, wrapping around the stent), upstream first:
    its label (aneurysm or branch), area (mm²) and the fraction of it covered by wire. Patches smaller than
    MIN_OPENING_AREA are left out."""
    from scipy.ndimage import label as connected
    lab, n = connected(labels != WALL)
    n_v = labels.shape[1]
    parent = list(range(n + 1))

    def find(k):
        while parent[k] != k:
            k = parent[k]
        return k
    for a, b in zip(lab[:, -1], lab[:, 0]):       # join pieces across the seam
        if a and b:
            parent[find(a)] = find(b)
    roots = np.array([find(k) for k in range(n + 1)])
    lab = roots[lab]
    out = []
    for k in sorted((k for k in np.unique(lab) if k), key=lambda k: np.nonzero(lab == k)[0].mean()):
        cells = lab == k
        name = "aneurysm" if (labels[cells] == ANEURYSM_OPENING).any() else "branch"
        fraction, area = _coverage(braid, points, cells, device, with_area=True)
        if area < MIN_OPENING_AREA:
            continue
        out.append({"label": name, "index": len(out), "area": area, "coverage": fraction})
    return out
