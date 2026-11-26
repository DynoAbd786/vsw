"""One vessel end to end: load, prepare, place, expand, braid, export, check. Never raises."""
import dataclasses
import functools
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
from vsw.checks import (check_aneurysm_opening, check_end_squeeze, opening_coverage, check_apposition, check_kinks, check_converged, check_no_penetration, check_outputs, check_spacing,
                        check_wire_lengths, metal_coverage)
from vsw.deploy import ANEURYSM_OPENING, BRANCH_OPENING, bridge_openings, classify_openings, expand, make_envelope
from vsw.device import BraidedDevice
from vsw.export import FluidError, fluid_solid, stent_mesh, write_combined, write_fluid
from vsw.field import WallField
from vsw.placement import _centred, default_path, neck_on_path, place, suggest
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
    category: str   # within_limits | with_findings | failed | could_not_deploy | error
    passed: bool
    metrics: dict


@functools.lru_cache(maxsize=1)
def _vmtk_env_version() -> dict:
    """The VMTK env's versions, asked once per process (each ask starts that env's Python)."""
    try:
        from vsw.bridge import run_job
        return run_job("version", {}, {})[1]
    except Exception as e:
        return {"error": str(e)}


def _versions() -> dict:
    import manifold3d  # noqa: F401
    import pyvista
    import vtk
    import warp
    from importlib.metadata import version
    out = {"vsw": __version__, "vtk": vtk.vtkVersion.GetVTKVersion(), "pyvista": pyvista.__version__,
           "warp": warp.__version__, "manifold3d": version("manifold3d")}
    out["vmtk_env"] = dict(_vmtk_env_version())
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


class CannotDeploy(ValueError):
    """The stent physically cannot be deployed here (it runs past an end of the path or the vessel)."""


@dataclass
class Deployment:
    """Everything one deployment produces, before anything is written to disk."""
    placement: object
    envelope: object
    expansion: object
    labels: np.ndarray
    braid: object
    stent: object
    fluid: object | None
    fluid_error: str | None
    checks: list
    coverage: float | None
    field: WallField
    timings: dict
    openings_covered: list = dataclasses.field(default_factory=list)

    @property
    def status(self) -> str:
        """failed: a tool check failed (vsw did something wrong); with_findings: an anatomy finding is over its
        usual limit or the plan has warnings; within_limits otherwise."""
        if any(c.kind == "tool" and c.passed is False for c in self.checks):
            return "failed"
        if any(c.passed is False for c in self.checks) or self.placement.warnings:
            return "with_findings"
        return "within_limits"

    @property
    def passed(self) -> bool:
        return self.status == "within_limits"

    def metrics(self) -> dict:
        p, res, labels = self.placement, self.expansion, self.labels
        out = {"device": asdict(p.device), "placement": placement_metrics(p),
               "openings": {"aneurysm_cells": int((labels == ANEURYSM_OPENING).sum()),
                            "branch_cells": int((labels == BRANCH_OPENING).sum())},
               "expansion": {"steps": res.steps, "converged": res.converged, "seconds": round(res.seconds, 3)},
               "checks": [asdict(c) for c in self.checks], "coverage": self.coverage,
               "warnings": [asdict(w) for w in p.warnings], "openings_covered": self.openings_covered,
               "status": self.status}
        if self.fluid is not None:
            out["fluid"] = {"dropped_pockets": int(self.fluid.field_data["dropped_pockets"][0]),
                            "dropped_pocket_volume": float(self.fluid.field_data["dropped_pocket_volume"][0])}
        return out


def placement_metrics(placement) -> dict:
    return {"path_index": placement.path_index, "s_start": placement.s_start, "s_end": placement.s_end,
            "neck_span": placement.neck_span, "aneurysm_point": placement.aneurysm_point,
            "warnings": [asdict(w) for w in placement.warnings], "blocked": placement.blocked}


def deploy_placement(vessel, placement) -> Deployment:
    """Expand, bridge, braid, build the meshes and run every check for one planned placement."""
    timings: dict[str, float] = {}
    t = time.time()

    def lap(name):
        nonlocal t
        now = time.time()
        timings[name] = round(now - t, 3)
        t = now

    if placement.blocked:
        raise CannotDeploy(placement.blocked)
    dev = placement.device
    env = make_envelope(placement)
    field = WallField(vessel.capped)
    margin = 0.2 * (placement.s_end - placement.s_start)   # the braid can lengthen past the planned start
    res = bridge_openings(expand(env, field, dev, release_span=(placement.s_start - margin, placement.s_end)),
                          env, field, dev)
    neck_rows = (None if placement.neck_span is None else
                 (env.u >= placement.neck_span[0]) & (env.u <= placement.neck_span[1]))
    labels = classify_openings(res, placement.aneurysm_point, neck_rows=neck_rows, field=field,
                               wire_radius=dev.wire_radius)
    lap("expand")
    try:
        braid = lay_braid(res.points, env.u, dev, placement.s_end, toward=-1)   # far end grips first
    except BraidError as e:
        if env.u[0] <= 1e-6:   # laid upstream from the far end: only the vessel start can stop it
            raise CannotDeploy(f"{e}; the vessel starts {placement.s_end:.1f} mm before the stent's far end, "
                               f"too close for this device to open fully") from e
        raise
    # Wires run between envelope grid points, so at a sharp aneurysm rim they can cut the wall; touching
    # exactly also cuts off fluid pockets in the solid.
    braid = finish_braid(braid, field, dev)
    lap("braid")
    stent = stent_mesh(braid, dev)
    fluid, fluid_error = None, None
    try:
        fluid = fluid_solid(vessel.capped, braid, dev, cap_end=vessel.cap_end, roles=vessel.roles)
    except FluidError as e:
        fluid_error = str(e)
    lap("export")
    checks = [check_no_penetration(braid, field, dev),
              check_apposition(braid, field, dev, labels, envelope_points=res.points),
              check_wire_lengths(braid, dev), check_spacing(braid), check_kinks(braid, dev), check_converged(res),
              check_outputs(stent, fluid, fluid_error),
              check_aneurysm_opening(labels, has_aneurysm=placement.aneurysm_point is not None),
              check_end_squeeze(placement)]
    coverage = metal_coverage(braid, res.points, labels, dev)
    openings = opening_coverage(braid, res.points, labels, dev)
    lap("checks")
    return Deployment(placement=placement, envelope=env, expansion=res, labels=labels, braid=braid, stent=stent,
                      fluid=fluid, fluid_error=fluid_error, checks=checks, coverage=coverage, field=field,
                      timings=timings, openings_covered=openings)


def replay_braids(dep: Deployment) -> list[list[np.ndarray]]:
    """The braid on every recorded expansion frame, laid like the final one (from the far end upstream), for
    the replay. Wire that runs past the envelope's upstream end is still in the catheter and is left out.
    About 15 ms a frame; the app computes this off the GUI thread."""
    u, dev, anchor = dep.envelope.u, dep.placement.device, dep.placement.s_end
    return [lay_braid(f.astype(float), u, dev, anchor, toward=-1, partial=True).wires for f in dep.expansion.frames]


def write_outputs(run_dir: Path, vessel, dep: Deployment) -> None:
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    vessel.centrelines.save(run_dir / "centreline.vtp")
    (run_dir / "placement.json").write_text(json.dumps(placement_metrics(dep.placement), default=_json, indent=2))
    (run_dir / "frames").mkdir(exist_ok=True)
    np.savez_compressed(run_dir / "frames" / "envelope.npz", frames=dep.expansion.frames, state=dep.expansion.state)
    write_combined(run_dir / "combined.vtm", vessel.surface, dep.stent)
    if dep.fluid is not None:
        write_fluid(run_dir, dep.fluid, vessel.ends)


def deploy_case(surface_path: Path, aneurysm_point: np.ndarray, out_root: Path, case_id: str | None = None,
                inlet_near: np.ndarray | None = None, path_index: int | None = None,
                device: BraidedDevice | None = None, scale: float = 1.0, seeds=None,
                centre_s: float | None = None, far_end: float | None = None, from_inlet: int | None = None,
                to_outlet: int | None = None) -> RunResult:
    """One vessel end to end. With `far_end` the stent is placed there (on `path_index`, else the default
    path); otherwise it is suggested from `aneurysm_point` (moved to `centre_s` or given `device` if set).
    Never raises: category is within_limits, with_findings, failed, could_not_deploy or error."""
    surface_path, out_root = Path(surface_path), Path(out_root)
    case_id = case_id or surface_path.stem
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = out_root / case_id / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    aneurysm_point = None if aneurysm_point is None else np.asarray(aneurysm_point, float)
    timings: dict[str, float] = {}
    metrics: dict = {"case_id": case_id, "run_id": run_id, "surface": str(surface_path),
                     "aneurysm_point": aneurysm_point}
    t_all = t = time.time()
    try:
        vessel = prepare_vessel(load_surface(surface_path, scale=scale), inlet_near=inlet_near, seeds=seeds)
        vessel.centrelines.save(run_dir / "centreline.vtp")
        timings["prepare"] = round(time.time() - t, 3)
        t = time.time()
        if from_inlet is not None:
            pairs = list(zip(vessel.path_inlet, vessel.path_outlet))
            if (from_inlet, to_outlet) not in pairs:
                raise CannotDeploy(f"no path from inlet {from_inlet} to outlet {to_outlet} "
                                   f"(paths: {', '.join(f'{i}->{o}' for i, o in pairs)})")
            path_index = pairs.index((from_inlet, to_outlet))
        if far_end is not None:
            i = default_path(vessel) if path_index is None else path_index
            placement = place(vessel, i, far_end, device, aneurysm_point, neck_on_path(vessel, i, aneurysm_point))
        elif aneurysm_point is not None:
            placement = suggest(vessel, aneurysm_point, path_index)
            if device is not None or centre_s is not None:
                centre = (placement.s_start + placement.s_end) / 2 if centre_s is None else centre_s
                placement = _centred(vessel, placement.path_index, centre, placement.neck_span, aneurysm_point,
                                     device)
        else:
            raise CannotDeploy("no aneurysm point to suggest from and no far end to place at")
        where = ({"path_inlet": vessel.path_inlet[placement.path_index],
                  "path_outlet": vessel.path_outlet[placement.path_index]} if vessel.path_inlet else {})
        if placement.blocked:
            metrics["placement"] = {**placement_metrics(placement), **where}
            raise CannotDeploy(placement.blocked)
        metrics["device"] = asdict(placement.device)
        metrics["placement"] = placement_metrics(placement)
        timings["place"] = round(time.time() - t, 3)
        dep = deploy_placement(vessel, placement)
        t = time.time()
        write_outputs(run_dir, vessel, dep)
        timings.update(dep.timings)
        timings["export"] = round(dep.timings.get("export", 0.0) + time.time() - t, 3)
        metrics.update(dep.metrics())
        metrics["placement"].update(where)
        category = dep.status
        passed = category == "within_limits"
    except CannotDeploy as e:
        category, passed = "could_not_deploy", False
        metrics["could_not_deploy"] = str(e)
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
