"""The real 3D view: a pyvistaqt QtInteractor. It only draws; every number comes from the session."""
from pathlib import Path

import vsw.app  # noqa: F401  (chooses the Qt binding before pyvistaqt is imported)
import numpy as np
import pyvista as pv

VESSEL, STENT, OPENING = "#cfe0e3", "#e39a2d", "#d64545"
CLICK_PX = 3   # a left press and release this close together is a click (sets the rotation centre), not a drag


class Viewer:
    def __init__(self, parent=None):
        from pyvistaqt import QtInteractor
        self._qi = QtInteractor(parent)
        self._dark = False
        self._qi.set_background("white")
        self._actors: dict[str, object] = {}
        self._visible: dict[str, bool] = {}
        self._vessel = None
        # The original app's control: click a point on the vessel and the view rotates about it.
        self._picking = False
        self._press = None
        self._press_picking = False
        self._qi.iren.add_observer("LeftButtonPressEvent", self._on_press)
        self._qi.iren.add_observer("LeftButtonReleaseEvent", self._on_release)

    def _on_press(self, *_):
        self._press = self._qi.iren.get_event_position()
        self._press_picking = self._picking   # the pick fires on this press and may disarm itself there

    def _on_release(self, *_):
        x, y = self._qi.iren.get_event_position()
        press, self._press = self._press, None
        if self._press_picking:
            self._press_picking = False
            return
        if press is not None and max(abs(x - press[0]), abs(y - press[1])) <= CLICK_PX:
            self._click_at(x, y)

    def _click_at(self, x: int, y: int) -> None:
        """A click (not a drag) on the vessel makes that point the centre of rotation; while a pick is armed
        the click belongs to the pick."""
        if self._picking:
            return
        import vtk
        picker = vtk.vtkCellPicker()
        picker.SetTolerance(0.0005)
        if picker.Pick(x, y, 0, self._qi.renderer):
            self.focus_on(np.array(picker.GetPickPosition()))

    def focus_on(self, point) -> None:
        """Slide the camera so `point` is the centre of view and of rotation, keeping direction and zoom."""
        point = np.asarray(point, float)
        cam = self._qi.camera
        shift = point - np.array(cam.GetFocalPoint())
        cam.SetPosition(*(np.array(cam.GetPosition()) + shift))
        cam.SetFocalPoint(*point)
        size = float(np.linalg.norm(np.ptp(np.asarray(self._vessel.points), axis=0))) if self._vessel is not None else 30.0
        self._put("focus", self._qi.add_mesh(pv.Sphere(radius=max(size / 800, 0.025), center=point), color="yellow",
                                             pickable=False))
        self._qi.renderer.ResetCameraClippingRange()
        self._qi.render()

    def widget(self):
        return self._qi

    def layers(self) -> set[str]:
        return set(self._actors)

    def _put(self, name: str, actor) -> None:
        self._drop(name)
        self._actors[name] = actor
        self._apply_visibility(name)

    def _apply_visibility(self, name: str) -> None:
        """Layers the user hid stay hidden when they are redrawn with new results."""
        if name == "stent" or name == "gaps":
            if "stent" in self._actors:
                self._actors["stent"].SetVisibility(self.layer_visible("stent"))
                self._actors["stent"].mapper.scalar_visibility = self.layer_visible("gaps")
            return
        if name in self._actors:
            self._actors[name].SetVisibility(self.layer_visible(name))
        if name == "ends" and "ends-points" in self._qi.actors:
            self._qi.actors["ends-points"].SetVisibility(self.layer_visible("ends"))

    def layer_visible(self, name: str) -> bool:
        return self._visible.get(name, True)

    def set_opacity(self, name: str, value: float) -> None:
        if name in self._actors:
            self._actors[name].prop.opacity = float(value)
            self._qi.render()

    def frame(self, name: str) -> None:
        actor = self._actors.get(name) or self._actors.get("vessel")
        if actor is not None:
            self._qi.reset_camera(bounds=actor.GetBounds())
            self._qi.render()

    def _drop(self, *names: str) -> None:
        for name in names:
            if name in self._actors:
                self._qi.remove_actor(self._actors.pop(name), render=False)
            if name == "ends":   # add_point_labels also adds a "<name>-points" actor of its own
                self._qi.remove_actor("ends-points", render=False)

    def show_vessel(self, surface) -> None:
        self._drop("ends", "centrelines", "aneurysm", "plan", "replay", "catheter", "stent", "focus")
        self._vessel = surface
        self._put("vessel", self._qi.add_mesh(surface, color=VESSEL, opacity=0.35, smooth_shading=True,
                                              pickable=True))
        self._qi.reset_camera()

    def show_ends(self, ends, inlet) -> None:
        if not ends:
            self._drop("ends")
            return
        pts = np.array([e.centre for e in ends])
        labels = [("inlet " if i == inlet else "") + f"{i}: r {e.radius:.2f} mm" for i, e in enumerate(ends)]
        self._put("ends", self._qi.add_point_labels(pts, labels, point_size=8, font_size=11, name="ends",
                                                    point_color="tab:green", shape_opacity=0.3))
        self._qi.render()

    def show_centrelines(self, centrelines) -> None:
        if centrelines is None:
            self._drop("centrelines")
            self._qi.render()
            return
        self._put("centrelines", self._qi.add_mesh(centrelines, color="black", line_width=2, pickable=False))
        self._qi.render()

    def show_aneurysm(self, point) -> None:
        if point is None:
            self._drop("aneurysm")
        else:
            self._put("aneurysm", self._qi.add_mesh(pv.Sphere(radius=0.35, center=point), color="magenta",
                                                    pickable=False))
        self._qi.render()

    def show_plan(self, placement) -> None:
        self._drop("plan", "replay", "catheter", "stent")
        if placement is not None:
            from vsw.placement import opened_profile
            _, pts, r = opened_profile(placement, n=240)   # the size it will open to, not the rated cylinder
            line = pv.lines_from_points(pts)
            line["r"] = r
            tube = line.tube(scalars="r", absolute=True, n_sides=48, capping=False)
            colour = "tab:red" if placement.blocked else "tab:blue"     # red: it cannot be deployed there
            self._put("plan", self._qi.add_mesh(tube, color=colour, opacity=0.3, pickable=False))
        self._qi.render()

    def show_replay_frame(self, wires, catheter) -> None:
        """One replay frame: the wires as lines (fast to redraw) and the microcatheter up to its tip."""
        self._drop("plan", "stent")
        lines = pv.merge([pv.lines_from_points(np.asarray(w)) for w in wires if len(w) > 1]) if wires else None
        if lines is not None and lines.n_points:
            if "replay" in self._actors:
                self._actors["replay"].mapper.dataset.copy_from(lines)
            else:
                self._put("replay", self._qi.add_mesh(lines, color=STENT, line_width=2, pickable=False))
        if catheter is not None and len(catheter) > 1:
            from vsw.app.replay import CATHETER_OUTER_R
            tube = pv.lines_from_points(np.asarray(catheter)).tube(radius=CATHETER_OUTER_R, n_sides=24, capping=True)
            if "catheter" in self._actors:
                self._actors["catheter"].mapper.dataset.copy_from(tube)
            else:
                self._put("catheter", self._qi.add_mesh(tube, color="#8a8f99", opacity=0.55, pickable=False))
        else:
            self._drop("catheter")
        self._qi.render()

    def show_result(self, dep) -> None:
        self._drop("plan", "replay", "catheter")
        cached = getattr(self, "_result_cache", None)
        if cached is not None and cached[0] is dep.stent and cached[1] is self._vessel:
            stent = cached[2]   # the replay's last frame redraws this on every loop: colour it once
        else:
            stent = dep.stent.copy()
            if self._vessel is not None:
                stent = stent.compute_implicit_distance(self._vessel)
                stent["gap to wall (mm)"] = np.abs(stent["implicit_distance"])
            self._result_cache = (dep.stent, self._vessel, stent)
        self._put("stent", self._qi.add_mesh(stent, scalars="gap to wall (mm)" if self._vessel is not None else None,
                                             clim=[0, 0.5], cmap="turbo", color=STENT, smooth_shading=True,
                                             pickable=False, scalar_bar_args={"title": "wire gap to wall (mm)"}))
        self._qi.render()

    def set_layer_visible(self, name: str, visible: bool) -> None:
        self._visible[name] = bool(visible)
        self._apply_visibility(name)
        self._qi.render()

    def pause(self, paused: bool) -> None:
        """Stop all drawing while a worker thread uses VTK (VTK is not thread-safe: drawing during a deploy
        deadlocked the app). Resuming redraws once."""
        self._qi.suppress_rendering = bool(paused)
        self._qi.setUpdatesEnabled(not paused)   # Qt paint events would call VTK's Render directly
        self._qi.setEnabled(not paused)          # no mouse interaction (which also renders)
        if not paused:
            self._qi.render()

    def set_dark(self, dark: bool) -> None:
        self._dark = bool(dark)
        self._qi.set_background("#1b1d21" if dark else "white")
        if "overlay" in self._actors:
            self._actors["overlay"].prop.color = "#d8dbe0" if dark else "#333333"
        self._qi.render()

    def show_overlay(self, text: str | None) -> None:
        self._drop("overlay")
        if text:
            self._put("overlay", self._qi.add_text(text, position="upper_edge", font_size=12, name="overlay",
                                                   color="#d8dbe0" if self._dark else "#333333"))
        self._qi.render()

    def enable_surface_pick(self, callback) -> None:
        self._picking = True
        self._qi.enable_surface_point_picking(callback=lambda p: callback(np.asarray(p, float)), show_point=False,
                                              show_message=False, left_clicking=True)

    def disable_pick(self) -> None:
        self._picking = False
        self._qi.disable_picking()

    def screenshot(self, path: Path) -> None:
        self._qi.screenshot(str(path))

    def close(self) -> None:
        self._qi.close()
