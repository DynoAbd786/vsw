"""Workflow state for the desktop app. Plain Python (no Qt): every computation is a call into vsw."""
import enum
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from vsw.aneurysm import guess_aneurysm_point
from vsw.device import BraidedDevice
from vsw.pipeline import Deployment, _json, _versions, deploy_placement, write_outputs
from vsw.placement import _centred, default_path, neck_on_path, place, suggest
from vsw.vessel import default_roles, find_open_ends, load_surface, prepare_vessel

SNAP_WARN = 1.0               # mm: an aneurysm point further than this from the wall is reported when snapped
DEFAULT_FAR_END_OFFSET = 5.0   # mm past the chosen path's midpoint for the plan made before any aneurysm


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
    Action.PLAN: "Next: move the stent until it can be deployed",
    Action.DEPLOY: "Next: deploy the stent (Ctrl+D), or mark the aneurysm for a suggestion",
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
        self.end_roles: list[str] = []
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
        if self.placement is None or self.placement.blocked:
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
            if self.ends and ("inlet" not in self.end_roles or "outlet" not in self.end_roles):
                return "Label at least one inlet and one outlet"
            return None
        if self.vessel is None:
            return "Find the centrelines first"
        if action in (Action.PICK_ANEURYSM, Action.PLAN):
            return None
        if self.placement is None:
            return "Place the stent first"
        if self.placement.blocked:
            return self.placement.blocked[0].upper() + self.placement.blocked[1:]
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
        if self.placement is None:
            return Step.ENDS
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
        self.end_roles = default_roles(ends) if ends else []
        self.surface = surface
        self._emit(f"Loaded {Path(path).name} ({surface.n_points} points, {len(ends)} open ends)")

    def set_end_role(self, end: int, role: str) -> None:
        """Label open end `end` as an inlet or an outlet (CFD boundary and centreline seed)."""
        if role not in ("inlet", "outlet"):
            raise ValueError("an end is an inlet or an outlet")
        if self.end_roles[end] == role:
            return
        self._clear_from(Step.ENDS, "the end labels changed")
        self.end_roles = [role if k == end else r for k, r in enumerate(self.end_roles)]
        self._emit(f"End {end} is now an {role}")

    def prepare(self, inlet: int | None = None, seeds=None) -> None:
        """Centrelines from every inlet to every outlet (`end_roles`); `inlet` makes that end the only inlet.
        Then a default plan, so a stent can be deployed without marking an aneurysm."""
        if self.surface is None:
            raise RuntimeError("load a vessel first")
        if inlet is not None and self.ends:
            self.end_roles = ["inlet" if k == inlet else "outlet" for k in range(len(self.ends))]
        vessel = prepare_vessel(self.surface, roles=self.end_roles if self.ends and seeds is None else None,
                                seeds=seeds)
        self._clear_from(Step.ENDS, "the centrelines changed")
        self.vessel, self.inlet = vessel, vessel.inlet
        self._emit(f"Found the centrelines ({len(vessel.paths)} paths)")
        self.default_plan()

    def default_plan(self) -> None:
        """The default path, far end a little past its midpoint, Auto device."""
        i = default_path(self.vessel)
        path = self.vessel.paths[i]
        self.plan(path_index=i, far_end_s=min(path.length / 2 + DEFAULT_FAR_END_OFFSET, path.length))

    def suggest_aneurysm(self) -> np.ndarray:
        if self.vessel is None:
            raise RuntimeError("find the centrelines first")
        return guess_aneurysm_point(self.vessel)

    def set_aneurysm(self, point: np.ndarray) -> None:
        if self.vessel is None:
            raise RuntimeError("find the centrelines first")
        self._clear_from(Step.ANEURYSM, "the aneurysm point changed")
        point = np.asarray(point, float)
        surf = self.vessel.surface
        on_wall = np.asarray(surf.find_closest_cell(point, return_closest_point=True)[1], float)   # on a facet
        off = float(np.linalg.norm(on_wall - point))
        if off > SNAP_WARN:   # a pick should land on the wall; say so if it did not, so it can be traced
            self._emit(f"The aneurysm point was {off:.1f} mm off the vessel; moved onto the nearest wall")
        self.aneurysm_point = on_wall
        self._emit("Aneurysm point set at " + ", ".join(f"{x:.2f}" for x in self.aneurysm_point))
        self.suggest_stent()

    def suggest_stent(self):
        """Replace the plan with the best fit for the marked aneurysm, for the user to adjust."""
        if self.aneurysm_point is None:
            raise RuntimeError("mark the aneurysm first")
        return self._commit(suggest(self.vessel, self.aneurysm_point))

    def preview_plan(self, path_index: int | None = None, far_end_s: float | None = None,
                     diameter: float | None = None, length: float | None = None, centre_s: float | None = None):
        """The Placement for these choices, changing nothing and saying nothing: for live feedback while a
        control is being dragged; plan() commits. The far end is clamped to the path (switching to a shorter
        path keeps a plan). Without a far end: `centre_s` centres the stent there, else it is suggested for
        the aneurysm (or the default far end on that path)."""
        if (diameter is None) != (length is None):
            raise ValueError("give both diameter and length, or neither")
        if self.vessel is None:
            raise RuntimeError("find the centrelines first")
        device = BraidedDevice(float(diameter), float(length)) if diameter is not None else None
        i = path_index if path_index is not None else (self.placement.path_index if self.placement else
                                                        default_path(self.vessel))
        path = self.vessel.paths[i]
        neck = (self.placement.neck_span if self.placement is not None and self.placement.path_index == i
                else neck_on_path(self.vessel, i, self.aneurysm_point))
        if far_end_s is not None:
            return place(self.vessel, i, min(float(far_end_s), path.length), device, self.aneurysm_point, neck)
        if centre_s is not None:
            return _centred(self.vessel, i, float(centre_s), neck, self.aneurysm_point, device)
        if self.aneurysm_point is not None:
            p = suggest(self.vessel, self.aneurysm_point, i)
            return p if device is None else place(self.vessel, i, p.s_end, device, self.aneurysm_point, p.neck_span)
        return place(self.vessel, i, min(path.length / 2 + DEFAULT_FAR_END_OFFSET, path.length), device)

    def plan(self, path_index: int | None = None, far_end_s: float | None = None, diameter: float | None = None,
             length: float | None = None, centre_s: float | None = None):
        return self._commit(self.preview_plan(path_index, far_end_s, diameter, length, centre_s))

    def _commit(self, placement):
        self._clear_from(Step.DEPLOY, "the plan changed")
        self.placement, self.plan_error = placement, placement.blocked
        p = placement
        if p.blocked:
            self._emit(f"Cannot deploy: {p.blocked}")
        else:
            self._emit(f"Planned a {p.device.diameter:.2f} × {p.device.length:.0f} mm device from {p.s_start:.1f} "
                       f"to {p.s_end:.1f} mm ({p.s_end - p.s_start:.1f} mm deployed)")
        for w in p.warnings:
            self._emit(f"Warning: {w.message}")
        return p

    def deploy(self) -> Deployment:
        if self.placement is None or self.placement.blocked:
            raise RuntimeError("place a stent that can be deployed first")
        self._clear_from(Step.DEPLOY)
        self.deployment = deploy_placement(self.vessel, self.placement)
        failing = [c.name for c in self.deployment.checks if c.passed is False]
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
                   "aneurysm_point": self.aneurysm_point, "category": dep.status,
                   "passed": dep.passed, "timings": dep.timings, "versions": _versions(), "source": "vsw-app"}
        metrics.update(dep.metrics())
        (run_dir / "metrics.json").write_text(json.dumps(metrics, default=_json, indent=2))
        self.last_run = run_dir
        self._emit(f"Exported to {run_dir}")
        return run_dir
