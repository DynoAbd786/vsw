"""One vessel end to end: load, prepare, place, expand, braid, export, check. Never raises."""
import json
import subprocess
import time
import traceback
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from vsw import __version__
from vsw.braid import BraidError, lay_braid
from vsw.checks import (check_aneurysm_opening, check_apposition, check_kinks, check_converged, check_no_penetration, check_outputs, check_spacing,
                        check_wire_lengths, metal_coverage)
from vsw.deploy import ANEURYSM_OPENING, BRANCH_OPENING, bridge_openings, classify_openings, expand, make_envelope
from vsw.device import BraidedDevice
from vsw.export import FluidError, fluid_solid, stent_mesh, write_combined
from vsw.field import WallField
from vsw.placement import OutOfDeviceRange, plan_placement
from vsw.vessel import load_surface, prepare_vessel


WALL_CLEARANCE = 0.001  # mm between wire surface and wall
REFINE_ROUNDS = 12


def finish_braid(braid, field: WallField, device: BraidedDevice):
    """Keep the whole wire, not just its vertices, a wire radius plus WALL_CLEARANCE inside the wall.
    Vertices are pushed inside; then any segment whose midpoint comes too close gets that midpoint
    inserted and pushed, repeatedly, so straight segments cannot cut a sharp rim."""
    clear = device.wire_radius + WALL_CLEARANCE
    wires, uvs = [], []
    for w, uv in zip(braid.wires, braid.uv):
        w = field.push_inside(w, clear)
        uv = uv.copy()
        ts = np.arange(1, 8) / 8.0
        for _ in range(REFINE_ROUNDS):
            a, b = w[:-1], w[1:]
            samples = a[:, None, :] + ts[None, :, None] * (b - a)[:, None, :]          # 7 points per segment
            d, _ = field.signed_distance(samples.reshape(-1, 3))
            d = d.reshape(len(a), len(ts))
            worst = d.argmax(axis=1)
            bad = np.nonzero(d[np.arange(len(a)), worst] > -clear + 0.0005)[0]
            if len(bad) == 0:
                break
            t = ts[worst[bad]]
            new_pts = field.push_inside(samples[bad, worst[bad]], clear)
            dv = (uv[bad + 1, 1] - uv[bad, 1] + np.pi) % (2 * np.pi) - np.pi
            new_uv = np.c_[uv[bad, 0] + t * (uv[bad + 1, 0] - uv[bad, 0]), uv[bad, 1] + t * dv]
            w = np.insert(w, bad + 1, new_pts, axis=0)
            uv = np.insert(uv, bad + 1, new_uv, axis=0)
        wires.append(w)
        uvs.append(uv)
    return replace(braid, wires=wires, uv=uvs)


@dataclass
class RunResult:
    case_id: str
    run_dir: Path | None
    category: str   # passed | failed | out_of_device_range | error
    passed: bool
    metrics: dict


def _versions() -> dict:
    import manifold3d  # noqa: F401
    import pyvista
    import vtk
    import warp
    from importlib.metadata import version
    out = {"vsw": __version__, "vtk": vtk.vtkVersion.GetVTKVersion(), "pyvista": pyvista.__version__,
           "warp": warp.__version__, "manifold3d": version("manifold3d")}
    try:
        from vsw.bridge import run_job
        out["vmtk_env"] = run_job("version", {}, {})[1]
    except Exception as e:
        out["vmtk_env"] = {"error": str(e)}
    try:
        repo = Path(__file__).resolve().parents[2]
        out["git_commit"] = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True,
                                           text=True, timeout=10).stdout.strip() or None
    except Exception:
        out["git_commit"] = None
    return out


def _json(obj):
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (np.floating, np.integer)):
        return obj.item()
    raise TypeError(type(obj))


def deploy_case(surface_path: Path, aneurysm_point: np.ndarray, out_root: Path, case_id: str | None = None,
                inlet_near: np.ndarray | None = None, path_index: int | None = None,
                device: BraidedDevice | None = None, scale: float = 1.0, seeds=None,
                centre_s: float | None = None) -> RunResult:
    surface_path, out_root = Path(surface_path), Path(out_root)
    case_id = case_id or surface_path.stem
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = out_root / case_id / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    aneurysm_point = np.asarray(aneurysm_point, float)
    timings: dict[str, float] = {}
    metrics: dict = {"case_id": case_id, "run_id": run_id, "surface": str(surface_path),
                     "aneurysm_point": aneurysm_point}
    t_all = t = time.time()

    def lap(name):
        nonlocal t
        now = time.time()
        timings[name] = round(now - t, 3)
        t = now

    try:
        vessel = prepare_vessel(load_surface(surface_path, scale=scale), inlet_near=inlet_near, seeds=seeds)
        vessel.centrelines.save(run_dir / "centreline.vtp")
        lap("prepare")
        placement = plan_placement(vessel, aneurysm_point, path_index=path_index, device=device, centre_s=centre_s)
        dev = placement.device
        metrics["device"] = asdict(dev)
        metrics["placement"] = {"path_index": placement.path_index, "s_start": placement.s_start,
                                "s_end": placement.s_end, "neck_span": placement.neck_span,
                                "aneurysm_point": aneurysm_point}
        (run_dir / "placement.json").write_text(json.dumps(metrics["placement"], default=_json, indent=2))
        lap("place")
        env = make_envelope(placement)
        field = WallField(vessel.capped)
        res = bridge_openings(expand(env, field, dev), env, field, dev)
        neck_rows = (env.u >= placement.neck_span[0]) & (env.u <= placement.neck_span[1])
        labels = classify_openings(res, aneurysm_point, neck_rows=neck_rows, field=field, wire_radius=dev.wire_radius)
        (run_dir / "frames").mkdir(exist_ok=True)
        np.savez_compressed(run_dir / "frames" / "envelope.npz", frames=res.frames, state=res.state)
        metrics["openings"] = {"aneurysm_cells": int((labels == ANEURYSM_OPENING).sum()),
                               "branch_cells": int((labels == BRANCH_OPENING).sum())}
        metrics["expansion"] = {"steps": res.steps, "converged": res.converged, "seconds": round(res.seconds, 3)}
        lap("expand")
        try:
            braid = lay_braid(res.points, env.u, dev, placement.s_start)
        except BraidError as e:
            if env.u[-1] >= placement.path.length - 1e-6:   # the vessel ends before the braid does
                raise OutOfDeviceRange("vessel end", f"{e}; the vessel ends {placement.path.length - placement.s_start:.1f} mm "
                                                     f"past the stent start") from e
            raise
        # Wires run between envelope grid points, so at a sharp aneurysm rim they can cut the wall; touching
        # exactly also cuts off fluid pockets in the solid.
        braid = finish_braid(braid, field, dev)
        lap("braid")
        stent = stent_mesh(braid, dev)
        write_combined(run_dir / "combined.vtm", vessel.surface, stent)
        fluid, fluid_error = None, None
        try:
            fluid = fluid_solid(vessel.capped, braid, dev)
            metrics["fluid"] = {"dropped_pockets": int(fluid.field_data["dropped_pockets"][0]),
                                "dropped_pocket_volume": float(fluid.field_data["dropped_pocket_volume"][0])}
            fluid.save(run_dir / "fluid.stl")
        except FluidError as e:
            fluid_error = str(e)
        lap("export")
        checks = [check_no_penetration(braid, field, dev), check_apposition(braid, field, dev, labels, envelope_points=res.points),
                  check_wire_lengths(braid, dev), check_spacing(braid), check_kinks(braid, dev), check_converged(res),
                  check_outputs(stent, fluid, fluid_error), check_aneurysm_opening(labels)]
        metrics["checks"] = [asdict(c) for c in checks]
        metrics["coverage"] = metal_coverage(braid, res.points, labels, dev)
        lap("checks")
        passed = all(c.passed for c in checks)
        category = "passed" if passed else "failed"
    except OutOfDeviceRange as e:
        category, passed = "out_of_device_range", False
        metrics["out_of_range"] = {"reason": e.reason, "message": str(e)}
    except Exception as e:
        category, passed = "error", False
        metrics["error"] = f"{type(e).__name__}: {e}"
        metrics["traceback"] = traceback.format_exc()
        if getattr(e, "worker_traceback", None):
            metrics["worker_traceback"] = e.worker_traceback
    timings["total"] = round(time.time() - t_all, 3)
    metrics.update({"category": category, "passed": passed, "timings": timings, "versions": _versions()})
    (run_dir / "metrics.json").write_text(json.dumps(metrics, default=_json, indent=2))
    return RunResult(case_id=case_id, run_dir=run_dir, category=category, passed=passed, metrics=metrics)
