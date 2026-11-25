"""Workflow state for the desktop app. Plain Python (no Qt): every computation is a call into vsw."""
import enum
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from vsw.aneurysm import guess_aneurysm_point
from vsw.device import BraidedDevice
from vsw.pipeline import Deployment, _json, _versions, deploy_placement, write_outputs
from vsw.placement import OutOfDeviceRange, PlacementError, plan_placement
from vsw.vessel import find_open_ends, load_surface, prepare_vessel


class Step(enum.IntEnum):
    LOAD = 0
    ENDS = 1
    ANEURYSM = 2
    PLAN = 3
    DEPLOY = 4
    INSPECT = 5
    EXPORT = 6


class Session:
    def __init__(self):
        self.source_path: Path | None = None
        self.scale = 1.0
        self.surface = None
        self.ends = []
        self._clear_from(Step.ENDS)

    def _clear_from(self, step: Step) -> None:
        """Forget every result from `step` on, so nothing stale is shown or exported."""
        if step <= Step.ENDS:
            self.vessel = None
            self.inlet = None
        if step <= Step.ANEURYSM:
            self.aneurysm_point = None
        if step <= Step.PLAN:
            self.placement = None
            self.plan_error = None
        if step <= Step.DEPLOY:
            self.deployment: Deployment | None = None
        if step <= Step.EXPORT:
            self.last_run: Path | None = None

    def completed(self) -> Step | None:
        if self.surface is None:
            return None
        if self.vessel is None:
            return Step.LOAD
        if self.aneurysm_point is None:
            return Step.ENDS
        if self.placement is None:
            return Step.ANEURYSM
        if self.deployment is None:
            return Step.PLAN
        return Step.EXPORT if self.last_run is not None else Step.INSPECT

    def load(self, path: str | Path, scale: float = 1.0) -> None:
        surface = load_surface(path, scale=scale)   # raises before anything changes
        ends = find_open_ends(surface)
        # Runs on a worker thread while the window may read the session: publish the surface last, so
        # completed() never reports a load whose ends are not ready yet.
        self._clear_from(Step.ENDS)
        self.source_path, self.scale, self.ends = Path(path), scale, ends
        self.surface = surface

    def prepare(self, inlet: int | None = None, seeds=None) -> None:
        if self.surface is None:
            raise RuntimeError("load a vessel first")
        inlet_near = self.ends[inlet].centre if inlet is not None and self.ends else None
        vessel = prepare_vessel(self.surface, inlet_near=inlet_near, seeds=seeds)
        self._clear_from(Step.ENDS)
        self.vessel, self.inlet = vessel, inlet if inlet is not None else (0 if self.ends else None)

    def suggest_aneurysm(self) -> np.ndarray:
        if self.vessel is None:
            raise RuntimeError("find the centrelines first")
        return guess_aneurysm_point(self.vessel)

    def set_aneurysm(self, point: np.ndarray) -> None:
        if self.vessel is None:
            raise RuntimeError("find the centrelines first")
        self._clear_from(Step.ANEURYSM)
        self.aneurysm_point = np.asarray(point, float)
        self.plan()

    def plan(self, path_index: int | None = None, centre_s: float | None = None, diameter: float | None = None,
             length: float | None = None):
        if (diameter is None) != (length is None):
            raise ValueError("give both diameter and length, or neither")
        if self.aneurysm_point is None:
            raise RuntimeError("choose the aneurysm first")
        self._clear_from(Step.PLAN)
        device = BraidedDevice(float(diameter), float(length)) if diameter is not None else None
        try:
            self.placement = plan_placement(self.vessel, self.aneurysm_point, path_index=path_index, device=device,
                                            centre_s=centre_s)
        except (OutOfDeviceRange, PlacementError) as e:
            self.placement, self.plan_error = None, str(e)
        return self.placement

    def deploy(self) -> Deployment:
        if self.placement is None:
            raise RuntimeError("plan a stent that fits first")
        self._clear_from(Step.DEPLOY)
        self.deployment = deploy_placement(self.vessel, self.placement)
        return self.deployment

    def export(self, out_root: Path) -> Path:
        if self.deployment is None:
            raise RuntimeError("deploy first")
        case = self.source_path.stem if self.source_path else "vessel"
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        run_dir = Path(out_root) / case / run_id
        write_outputs(run_dir, self.vessel, self.deployment)
        dep = self.deployment
        metrics = {"case_id": case, "run_id": run_id, "surface": str(self.source_path),
                   "aneurysm_point": self.aneurysm_point, "category": "passed" if dep.passed else "failed",
                   "passed": dep.passed, "timings": dep.timings, "versions": _versions(), "source": "vsw-app"}
        metrics.update(dep.metrics())
        (run_dir / "metrics.json").write_text(json.dumps(metrics, default=_json, indent=2))
        self.last_run = run_dir
        return run_dir
