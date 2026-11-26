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


class Action(enum.Enum):
    OPEN = "open"
    FIND_CENTRELINES = "find_centrelines"
    PICK_ANEURYSM = "pick_aneurysm"
    PLAN = "plan"
    DEPLOY = "deploy"
    EXPORT = "export"
    DONE = "done"


HINTS = {
    Action.OPEN: "Next: open a vessel (Ctrl+O)",
    Action.FIND_CENTRELINES: "Next: check the inlet, then find the centrelines",
    Action.PICK_ANEURYSM: "Next: click the aneurysm (or Suggest)",
    Action.PLAN: "Next: move or resize the stent until a device fits",
    Action.DEPLOY: "Next: deploy the stent (Ctrl+D)",
    Action.EXPORT: "Next: check the results, then export (Ctrl+E)",
    Action.DONE: "Done: results exported",
}


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class Session:
    def __init__(self):
        self._listeners = []
        self.source_path: Path | None = None
        self.scale = 1.0
        self.surface = None
        self.ends = []
        self._clear_from(Step.ENDS)

    # --- guidance -------------------------------------------------------------------------------------
    def add_listener(self, fn) -> None:
        """fn(message) is called after every change. It may be called from a worker thread."""
        self._listeners.append(fn)

    def _emit(self, message: str) -> None:
        for fn in list(self._listeners):
            fn(message)

    def next_action(self) -> Action:
        if self.surface is None:
            return Action.OPEN
        if self.vessel is None:
            return Action.FIND_CENTRELINES
        if self.aneurysm_point is None:
            return Action.PICK_ANEURYSM
        if self.placement is None:
            return Action.PLAN
        if self.deployment is None:
            return Action.DEPLOY
        return Action.DONE if self.last_run is not None else Action.EXPORT

    def blocked_reason(self, action: Action) -> str | None:
        if action in (Action.OPEN, Action.DONE):
            return None
        if self.surface is None:
            return "Load a vessel first"
        if action == Action.FIND_CENTRELINES:
            return None
        if self.vessel is None:
            return "Find the centrelines first"
        if action == Action.PICK_ANEURYSM:
            return None
        if self.aneurysm_point is None:
            return "Mark the aneurysm first"
        if action == Action.PLAN:
            return None
        if self.placement is None:
            return f"No device fits this plan: {self.plan_error}"
        if action == Action.DEPLOY:
            return None
        return "Deploy first" if self.deployment is None else None

    def _cleared_names(self, step: Step) -> list[str]:
        have = []
        if step <= Step.ENDS and getattr(self, "vessel", None) is not None:
            have.append("centrelines")
        if step <= Step.ANEURYSM and getattr(self, "aneurysm_point", None) is not None:
            have.append("aneurysm point")
        if step <= Step.PLAN and getattr(self, "placement", None) is not None:
            have.append("plan")
        if step <= Step.DEPLOY and getattr(self, "deployment", None) is not None:
            have.append("deployment")
        return have

    def _clear_from(self, step: Step, reason: str | None = None) -> None:
        """Forget every result from `step` on, so nothing stale is shown or exported."""
        if reason:
            names = self._cleared_names(step)
            if names:
                self._emit(f"Cleared the {_join(names)} because {reason}")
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

    def invalidate(self, step: Step, reason: str) -> None:
        """Forget results from `step` on because an input the window holds changed (e.g. the inlet)."""
        self._clear_from(step, reason)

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
        self._clear_from(Step.ENDS, "a new vessel was loaded")
        self.source_path, self.scale, self.ends = Path(path), scale, ends
        self.surface = surface
        self._emit(f"Loaded {Path(path).name} ({surface.n_points} points, {len(ends)} open ends)")

    def prepare(self, inlet: int | None = None, seeds=None) -> None:
        if self.surface is None:
            raise RuntimeError("load a vessel first")
        inlet_near = self.ends[inlet].centre if inlet is not None and self.ends else None
        vessel = prepare_vessel(self.surface, inlet_near=inlet_near, seeds=seeds)
        self._clear_from(Step.ENDS, "the centrelines changed")
        self.vessel, self.inlet = vessel, inlet if inlet is not None else (0 if self.ends else None)
        self._emit(f"Found the centrelines ({len(vessel.paths)} paths)")

    def suggest_aneurysm(self) -> np.ndarray:
        if self.vessel is None:
            raise RuntimeError("find the centrelines first")
        return guess_aneurysm_point(self.vessel)

    def set_aneurysm(self, point: np.ndarray) -> None:
        if self.vessel is None:
            raise RuntimeError("find the centrelines first")
        self._clear_from(Step.ANEURYSM, "the aneurysm point changed")
        self.aneurysm_point = np.asarray(point, float)
        self._emit("Aneurysm point set at " + ", ".join(f"{x:.2f}" for x in self.aneurysm_point))
        self.plan()

    def preview_plan(self, path_index: int | None = None, centre_s: float | None = None,
                     diameter: float | None = None, length: float | None = None):
        """(placement, None) or (None, reason) for these choices, changing nothing and saying nothing: for live
        feedback while a control is being dragged. plan() commits."""
        if (diameter is None) != (length is None):
            raise ValueError("give both diameter and length, or neither")
        if self.aneurysm_point is None:
            raise RuntimeError("choose the aneurysm first")
        device = BraidedDevice(float(diameter), float(length)) if diameter is not None else None
        try:
            return plan_placement(self.vessel, self.aneurysm_point, path_index=path_index, device=device,
                                  centre_s=centre_s), None
        except (OutOfDeviceRange, PlacementError) as e:
            return None, str(e)

    def plan(self, path_index: int | None = None, centre_s: float | None = None, diameter: float | None = None,
             length: float | None = None):
        placement, error = self.preview_plan(path_index, centre_s, diameter, length)
        self._clear_from(Step.DEPLOY, "the plan changed")
        self.placement, self.plan_error = placement, error
        if error is not None:
            self._emit(f"No device fits: {error}")
        else:
            p = self.placement
            self._emit(f"Planned a {p.device.diameter:.2f} × {p.device.length:.0f} mm device, "
                       f"{p.s_end - p.s_start:.1f} mm long when deployed")
        return self.placement

    def deploy(self) -> Deployment:
        if self.placement is None:
            raise RuntimeError("plan a stent that fits first")
        self._clear_from(Step.DEPLOY)
        self.deployment = deploy_placement(self.vessel, self.placement)
        failing = [c.name for c in self.deployment.checks if not c.passed]
        self._emit("Deployed: all checks pass" if not failing else "Deployed: failing checks: " + ", ".join(failing))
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
        self._emit(f"Exported to {run_dir}")
        return run_dir
