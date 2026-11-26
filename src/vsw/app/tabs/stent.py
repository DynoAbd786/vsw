"""Stent tab: Device, Placement, Deploy."""
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSlider,
                               QStyle, QToolButton)

from vsw.app.replay import SPEEDS, ReplayPlayer, catheter_tip
from vsw.app.session import Action
from vsw.app.tabs import Group, Tab
from vsw.device import RATED_DIAMETERS, RATED_LENGTHS, BraidedDevice
from vsw.pipeline import replay_braids

TICKS_PER_MM = 10
LIVE_MS = 15   # coalesce slider moves: at most one live preview per this many ms (a re-plan takes ~40 ms)


def device_line(dev: BraidedDevice) -> str:
    return (f"{dev.n_wires} wires × {dev.wire_diameter * 1000:.0f} µm, braid angle {dev.braid_angle_deg:.0f}°, "
            f"max wire strain {dev.max_wire_strain:.0%}")


def show_plan_messages(window, placement) -> None:
    """The banner says why a plan cannot deploy, or what is outside the device's usual limits."""
    if placement is not None and placement.blocked:
        window.banner.show_message(placement.blocked, "warning")
    elif placement is not None and placement.warnings:
        window.banner.show_message("; ".join(w.message for w in placement.warnings), "warning")
    else:
        window.banner.clear()


class DeviceGroup(Group):
    action = Action.PLAN

    def __init__(self, window, tab):
        super().__init__("Device", window)
        self.tab = tab
        form = QFormLayout()
        self.diameter_box = QComboBox()
        self.length_box = QComboBox()
        self.diameter_box.addItem("Auto", None)
        for d in RATED_DIAMETERS:
            self.diameter_box.addItem(f"{d:.2f} mm", d)
        self.length_box.addItem("Auto", None)
        for L in RATED_LENGTHS:
            self.length_box.addItem(f"{L} mm", float(L))
        form.addRow("Diameter", self.diameter_box)
        form.addRow("Length", self.length_box)
        self.layout_.addLayout(form)
        self.params_label = QLabel(device_line(BraidedDevice(4.0, 10.0)))
        self.params_label.setWordWrap(True)
        self.layout_.addWidget(self.params_label)
        self.diameter_box.activated.connect(self._boxes_changed)
        self.length_box.activated.connect(self._boxes_changed)

    def set_device(self, diameter: float | None, length: float | None) -> None:
        self.diameter_box.setCurrentIndex(max(0, self.diameter_box.findData(diameter)))
        self.length_box.setCurrentIndex(max(0, self.length_box.findData(length)))
        self.tab.device_choice = (diameter, length)
        self.tab.replan()

    def _boxes_changed(self, _=None):
        d, L = self.diameter_box.currentData(), self.length_box.currentData()
        if (d is None) != (L is None):
            self.reason_label.setText("Choose both a diameter and a length, or set both to Auto")
            self.reason_label.setVisible(True)
            return
        self.set_device(d, L)

    def update_view(self) -> None:
        p = self.session.placement
        if p is not None:
            self.params_label.setText(device_line(p.device) + f"; chosen {p.device.diameter:.2f} × "
                                                              f"{p.device.length:.0f} mm")


class PlacementGroup(Group):
    """Where the stent goes: the path (from which inlet the catheter comes, to which outlet) and where its far
    end lands. The near end follows from the braid and is shown live."""
    action = Action.PLAN

    def __init__(self, window, tab):
        super().__init__("Placement", window)
        self.tab = tab
        form = QFormLayout()
        self.inlet_box = QComboBox()
        self.outlet_box = QComboBox()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setToolTip("Where the stent's far (downstream) end lands, mm along the path")
        form.addRow("From inlet", self.inlet_box)
        form.addRow("To outlet", self.outlet_box)
        form.addRow("Far end", self.slider)
        self.layout_.addLayout(form)
        self.set_far_end_button = QPushButton("Set far end")
        self.set_far_end_button.setToolTip("Click the vessel where the far end should land")
        self.set_far_end_button.clicked.connect(self.start_pick)
        self.layout_.addWidget(self.set_far_end_button)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.layout_.addWidget(self.summary)
        self._syncing = False
        self._paths_of = None
        self._live = QTimer(self)
        self._live.setSingleShot(True)
        self._live.setInterval(LIVE_MS)
        self._live.timeout.connect(self._preview_now)
        self.slider.sliderReleased.connect(lambda: self.set_far_end(self.slider.value() / TICKS_PER_MM))
        self.slider.valueChanged.connect(self._slider_moved)
        self.slider.sliderPressed.connect(lambda: self.tab.deploy.player.pause())   # the replay would fight the preview
        self.inlet_box.activated.connect(self._inlet_changed)
        self.outlet_box.activated.connect(lambda _: self._path_changed())

    def set_far_end(self, s: float) -> None:
        self._live.stop()          # a preview queued before the release must not draw over the committed plan
        self.tab.far_end = float(s)
        self.tab.replan()

    def start_pick(self) -> None:
        def got(point):
            self.window_.cancel_pick()
            if self.window_.busy or self.session.vessel is None:
                return
            i = self.path_index()
            self.set_far_end(self.session.vessel.paths[i].project(np.asarray(point, float))[0])
        self.window_.begin_pick(got, "Click where the far end should land · Esc to cancel")

    def error_text(self) -> str:
        return self.session.plan_error or ""

    @staticmethod
    def describe(p) -> str:
        return (f"From {max(p.s_start, 0):.1f} to {p.s_end:.1f} mm along the path ({p.s_end - p.s_start:.1f} mm "
                f"deployed)" + (f"; opening {p.neck_span[0]:.1f}–{p.neck_span[1]:.1f} mm." if p.neck_span else "."))

    def _slider_moved(self, value):
        if self._syncing:
            return
        if self.slider.isSliderDown():
            if not self._live.isActive():
                self._live.start()
        else:
            self.set_far_end(value / TICKS_PER_MM)

    def _preview_now(self) -> None:
        """While dragging: re-plan at the slider's position and draw it, without committing or logging."""
        if self.session.vessel is None or self.window_.busy:
            return
        d, L = self.tab.device_choice
        p = self.session.preview_plan(path_index=self.path_index(), far_end_s=self.slider.value() / TICKS_PER_MM,
                                      diameter=d, length=L)
        self.viewer.show_plan(p)
        self.summary.setText(p.blocked or self.describe(p))

    def _fill_outlets(self, inlet) -> None:
        v = self.session.vessel
        current = self.outlet_box.currentData()
        self.outlet_box.clear()
        for k, (i, o) in enumerate(zip(v.path_inlet, v.path_outlet)):
            if i == inlet:
                self.outlet_box.addItem(f"end {o} ({v.paths[k].length:.0f} mm)", o)
        if current is not None and self.outlet_box.findData(current) >= 0:
            self.outlet_box.setCurrentIndex(self.outlet_box.findData(current))

    def _inlet_changed(self, _) -> None:
        self._fill_outlets(self.inlet_box.currentData())
        self._path_changed()

    def _path_changed(self) -> None:
        self.tab.replan()          # the far end is kept (clamped to the new path)

    def path_index(self) -> int | None:
        v = self.session.vessel
        if v is None:
            return None
        pair = (self.inlet_box.currentData(), self.outlet_box.currentData())
        pairs = list(zip(v.path_inlet, v.path_outlet))
        return pairs.index(pair) if pair in pairs else (self.session.placement.path_index
                                                         if self.session.placement else None)

    def update_view(self) -> None:
        s = self.session
        self._syncing = True
        try:
            v = s.vessel
            if self._paths_of is not v:          # new centrelines or a new vessel: the old far end means nothing
                self.tab.reset_plan_controls()
            if v is not None and self._paths_of is not v:
                self._paths_of = v
                self.inlet_box.clear()
                for i in dict.fromkeys(v.path_inlet):
                    self.inlet_box.addItem(f"end {i}", i)
            if v is None:
                self._paths_of = None
            p = s.placement
            if p is not None and v is not None:
                i, o = v.path_inlet[p.path_index], v.path_outlet[p.path_index]
                self.inlet_box.setCurrentIndex(max(self.inlet_box.findData(i), 0))
                self._fill_outlets(i)
                self.outlet_box.setCurrentIndex(max(self.outlet_box.findData(o), 0))
                self.slider.setRange(0, int(p.path.length * TICKS_PER_MM))
                self.slider.setValue(int(round(p.s_end * TICKS_PER_MM)))
                self.summary.setText(p.blocked or self.describe(p))
            else:
                self.summary.setText(self.error_text())
        finally:
            self._syncing = False


class DeployGroup(Group):
    action = Action.DEPLOY

    def __init__(self, window):
        super().__init__("Deploy", window)
        self.deploy_button = QPushButton("Deploy (Ctrl+D)")
        self.deploy_button.clicked.connect(self.deploy)
        self.layout_.addWidget(self.deploy_button)

        self.player = ReplayPlayer(self.viewer, self)
        self.player.changed.connect(self._player_changed)
        style = self.style()
        buttons = QHBoxLayout()

        def tool(icon, tip, slot):
            b = QToolButton()
            b.setIcon(style.standardIcon(icon))
            b.setToolTip(tip)
            b.clicked.connect(slot)
            buttons.addWidget(b)
            return b

        self.first_button = tool(QStyle.SP_MediaSkipBackward, "First frame: everything in the catheter",
                                 lambda: self.player.step(-self.player.n))
        self.back_button = tool(QStyle.SP_MediaSeekBackward, "One frame back", lambda: self.player.step(-1))
        self.play_button = tool(QStyle.SP_MediaPlay, "Play / pause the deployment", self.player.toggle)
        self.forward_button = tool(QStyle.SP_MediaSeekForward, "One frame forward", lambda: self.player.step(1))
        self.last_button = tool(QStyle.SP_MediaSkipForward, "Last frame: the deployed stent",
                                lambda: self.player.step(self.player.n))
        self.speed_box = QComboBox()
        for sp in SPEEDS:
            self.speed_box.addItem(f"{sp:g}×", sp)
        self.speed_box.setCurrentIndex(SPEEDS.index(1.0))
        self.speed_box.setToolTip("Replay speed")
        self.speed_box.activated.connect(lambda _: self.player.set_speed(self.speed_box.currentData()))
        buttons.addWidget(self.speed_box)
        self.loop_box = QCheckBox("Loop")
        self.loop_box.toggled.connect(self.player.set_loop)
        buttons.addWidget(self.loop_box)
        buttons.addStretch(1)
        self.layout_.addLayout(buttons)
        self.timeline = QSlider(Qt.Horizontal)
        self.timeline.setToolTip("Drag to scrub through the deployment")
        self.timeline.valueChanged.connect(self._timeline_moved)
        self.layout_.addWidget(self.timeline)
        self.frame_label = QLabel("")
        self.layout_.addWidget(self.frame_label)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.layout_.addWidget(self.status)
        self._syncing = False
        self._to_results = False   # after a deploy, go to Results once the replay reaches the deployed stent
        self._player_changed()

    def deploy(self) -> None:
        session = self.session
        self.player.clear()      # don't hold the old deployment's frames while the new one is computed

        def job():
            dep = session.deploy()
            return dep, replay_braids(dep)      # numpy only: safe on the worker thread

        def done(result):
            dep, wires = result
            self._to_results = True
            self.player.load(dep, wires, is_current=lambda d: session.deployment is d)

        self.window_.start_job(job, done, label="Deploying the stent")

    def _timeline_moved(self, value: int) -> None:
        if not self._syncing:
            self.player.seek(value)

    def _player_changed(self) -> None:
        p = self.player
        self._syncing = True
        try:
            self.timeline.setRange(0, max(p.n - 1, 0))
            self.timeline.setValue(p.index)
        finally:
            self._syncing = False
        self.play_button.setIcon(self.style().standardIcon(QStyle.SP_MediaPause if p.playing else QStyle.SP_MediaPlay))
        for w in (self.first_button, self.back_button, self.play_button, self.forward_button, self.last_button,
                  self.timeline, self.speed_box, self.loop_box):
            w.setEnabled(p.n > 0)
        if p.n == 0:
            self.frame_label.setText("Deploy to watch the stent leave the catheter")
        elif p.index == p.n - 1:
            self.frame_label.setText(f"Frame {p.n} / {p.n}: deployed")
        else:
            self.frame_label.setText(f"Frame {p.index + 1} / {p.n}: catheter tip at "
                                     f"{catheter_tip(p.dep, p.index):.1f} mm")
        if self._to_results and p.n and p.index == p.n - 1:
            self._to_results = False
            results = getattr(self.window_, "results_tab", None)
            if results is not None:
                self.window_.tabs.setCurrentWidget(results)

    def update_view(self) -> None:
        dep = self.session.deployment
        if self.player.dep is not None and (self.player.dep is not dep or self.window_.busy):
            if self.player.dep is not dep:
                self.player.clear()        # the plan, point or vessel changed: that replay is gone
            else:
                self.player.pause()        # a job is starting: no drawing while it uses VTK
        self.status.setText("" if dep is None else
                            "All checks within limits." if dep.passed else
                            "Outside limits: " + ", ".join(c.name for c in dep.checks if c.passed is False))


class StentTab(Tab):
    def __init__(self, window):
        self.window_ = window
        self.far_end: float | None = None
        self.device_choice: tuple[float | None, float | None] = (None, None)
        self.device = DeviceGroup(window, self)
        self.placement = PlacementGroup(window, self)
        self.deploy = DeployGroup(window)
        super().__init__([self.device, self.placement, self.deploy])

    def replan(self) -> None:
        s, w = self.window_.session, self.window_
        if s.vessel is None or w.busy:
            return
        d, L = self.device_choice
        far = self.far_end if self.far_end is not None else (s.placement.s_end if s.placement else None)
        s.plan(path_index=self.placement.path_index(), far_end_s=far, diameter=d, length=L)
        w.viewer.show_plan(s.placement)
        show_plan_messages(w, s.placement)
        w.refresh()

    def reset_plan_controls(self) -> None:
        """A new aneurysm point, new centrelines or a new vessel: back to automatic position and size."""
        self.far_end, self.device_choice = None, (None, None)
        self.device.diameter_box.setCurrentIndex(0)
        self.device.length_box.setCurrentIndex(0)

    def show_device(self, device) -> None:
        """Hold `device` in the controls (after a suggestion), so nudging the stent keeps its size."""
        self.device_choice = (device.diameter, device.length)
        self.device.diameter_box.setCurrentIndex(max(self.device.diameter_box.findData(device.diameter), 0))
        self.device.length_box.setCurrentIndex(max(self.device.length_box.findData(device.length), 0))
