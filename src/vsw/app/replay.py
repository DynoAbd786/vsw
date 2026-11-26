"""The expansion replay: the braid on every recorded frame of the unsheathing, with player controls.

The frames are the calculation itself (vsw.deploy.expand releases rings far end first), so the replay shows
what produced the stent. The microcatheter is drawn from the inlet along the stented path up to the
release front; it is not simulated (the crimped stent already fits inside it). The last frame is the
deployed stent mesh."""
import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

BASE_MS = 80                 # frame interval at 1x (the original 0.5x pace, which reads better)
SPEEDS = (0.5, 1.0, 2.0, 4.0)
CATHETER_OUTER_R = 0.475     # mm: 0.95 mm outer diameter (0.027" inner), the usual catheter for a Pipeline


def catheter_tip(dep, i: int) -> float:
    """Arc length of the catheter tip in frame i: the first released ring (the far end before any is out)."""
    u = dep.envelope.u
    return float(u[min(int(dep.expansion.front[i]), len(u) - 1)])


def catheter_line(path, tip_s: float) -> np.ndarray:
    """Centreline points from the inlet up to the catheter tip."""
    s = np.r_[path.s[path.s < tip_s], tip_s]
    return np.array([path.point_at(x) for x in s])


class ReplayPlayer(QObject):
    changed = Signal()   # frame, play state or loaded deployment changed (for the controls)

    def __init__(self, viewer, parent=None):
        super().__init__(parent)
        self.viewer = viewer
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.dep, self.wires, self.index = None, [], 0
        self.speed, self.loop = 1.0, False
        self._is_current = lambda dep: True

    @property
    def n(self) -> int:
        return len(self.wires) if self.dep is not None else 0

    @property
    def playing(self) -> bool:
        return self._timer.isActive()

    def interval_ms(self) -> int:
        return int(round(BASE_MS / self.speed))

    def load(self, dep, wires, is_current, autoplay: bool = True) -> None:
        """`wires`: one list of wire polylines per expansion frame. `is_current(dep)` says whether the session
        still has this deployment; a stale one is never drawn."""
        self._timer.stop()
        self.dep, self.wires, self.index, self._is_current = dep, list(wires), 0, is_current
        self._show()
        if autoplay:
            self.play()

    def clear(self) -> None:
        self._timer.stop()
        self.dep, self.wires, self.index = None, [], 0
        self.changed.emit()

    def set_speed(self, speed: float) -> None:
        self.speed = float(speed)
        if self.playing:
            self._timer.setInterval(self.interval_ms())
        self.changed.emit()

    def set_loop(self, loop: bool) -> None:
        self.loop = bool(loop)
        self.changed.emit()

    def play(self) -> None:
        if self.n == 0:
            return
        if self.index >= self.n - 1:
            self.seek(0)
            if self.dep is None:
                return
        self._timer.start(self.interval_ms())
        self.changed.emit()

    def pause(self) -> None:
        self._timer.stop()
        self.changed.emit()

    def toggle(self) -> None:
        self.pause() if self.playing else self.play()

    def step(self, delta: int) -> None:
        self._timer.stop()
        self.seek(self.index + delta)

    def seek(self, i: int) -> None:
        if self.n == 0:
            return
        self.index = int(np.clip(i, 0, self.n - 1))
        self._show()

    def _tick(self) -> None:
        nxt = self.index + 1
        if nxt > self.n - 1:
            if not self.loop:
                self.pause()
                return
            nxt = 0
        self.seek(nxt)
        if self.dep is not None and self.index == self.n - 1 and not self.loop:
            self.pause()

    def _show(self) -> None:
        if self.dep is None:
            return
        if not self._is_current(self.dep):    # the plan or vessel changed since: never draw the old stent
            self.clear()
            return
        if self.index == self.n - 1:
            self.viewer.show_result(self.dep)
        else:
            path = self.dep.placement.path
            self.viewer.show_replay_frame(self.wires[self.index],
                                          catheter_line(path, catheter_tip(self.dep, self.index)))
        self.changed.emit()
