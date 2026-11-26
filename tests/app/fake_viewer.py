"""Stands in for the 3D viewer in widget tests: records calls, draws nothing."""
from PySide6.QtWidgets import QWidget


class FakeViewer:
    def __init__(self):
        self.calls: list[tuple] = []
        self._widget = None
        self.pick_callback = None

    def widget(self):
        if self._widget is None:
            self._widget = QWidget()
        return self._widget

    def _rec(self, name, *args):
        self.calls.append((name, args))

    def show_vessel(self, surface): self._rec("show_vessel", surface)
    def show_ends(self, ends, inlet): self._rec("show_ends", ends, inlet)
    def show_centrelines(self, centrelines): self._rec("show_centrelines", centrelines)
    def show_aneurysm(self, point): self._rec("show_aneurysm", point)
    def show_plan(self, placement): self._rec("show_plan", placement)
    def play_expansion(self, frames, interval_ms=30, on_finished=None):
        """Like the real replay, finishes later: call finish_replay() to end it."""
        self._rec("play_expansion", frames)
        self._on_finished = on_finished

    def finish_replay(self):
        cb, self._on_finished = getattr(self, "_on_finished", None), None
        if cb is not None:
            cb()
    def show_result(self, dep): self._rec("show_result", dep)
    def set_layer_visible(self, name, visible):
        self._visible = getattr(self, "_visible", {})
        self._visible[name] = bool(visible)
        self._rec("set_layer_visible", name, visible)

    def layer_visible(self, name):
        return getattr(self, "_visible", {}).get(name, True)

    def set_opacity(self, name, value): self._rec("set_opacity", name, round(value, 3))
    def frame(self, name): self._rec("frame", name)
    def screenshot(self, path): self._rec("screenshot", path)

    def enable_surface_pick(self, callback):
        self.pick_callback = callback
        self._rec("enable_surface_pick")

    def disable_pick(self):
        self.pick_callback = None
        self._rec("disable_pick")

    def show_overlay(self, text): self._rec("show_overlay", text)
    def set_dark(self, dark): self._rec("set_dark", dark)
    def pause(self, paused): self._rec("pause", paused)
    def close(self): self._rec("close")
