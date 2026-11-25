from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QSlider

from vsw.app.panels import Panel
from vsw.app.session import Step
from vsw.device import RATED_DIAMETERS, RATED_LENGTHS

TICKS_PER_MM = 10


class PlanPanel(Panel):
    title = "4. Plan the stent"
    help = "Slide the stent along the vessel and choose its size, or leave both on automatic."

    def __init__(self, window):
        super().__init__(window)
        form = QFormLayout()
        self.path_box = QComboBox()
        self.slider = QSlider(Qt.Horizontal)
        self.diameter_box = QComboBox()
        self.length_box = QComboBox()
        self.diameter_box.addItem("Auto", None)
        for d in RATED_DIAMETERS:
            self.diameter_box.addItem(f"{d:.2f} mm", d)
        self.length_box.addItem("Auto", None)
        for L in RATED_LENGTHS:
            self.length_box.addItem(f"{L} mm", float(L))
        form.addRow("Path", self.path_box)
        form.addRow("Position", self.slider)
        form.addRow("Diameter", self.diameter_box)
        form.addRow("Length", self.length_box)
        self.layout_.addLayout(form)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.error = QLabel("")
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #b00020")
        self.layout_.addWidget(self.summary)
        self.layout_.addWidget(self.error)
        self.layout_.addStretch(1)
        self._syncing = False
        self._centre: float | None = None
        self._device: tuple[float | None, float | None] = (None, None)
        self.slider.sliderReleased.connect(lambda: self.set_centre(self.slider.value() / TICKS_PER_MM))
        self.slider.valueChanged.connect(self._slider_moved)
        self.diameter_box.activated.connect(self._boxes_changed)
        self.length_box.activated.connect(self._boxes_changed)
        self.path_box.activated.connect(lambda _: self._replan())

    # --- programmatic hooks (the controls call these) ---
    def set_centre(self, s: float) -> None:
        self._centre = float(s)
        self._replan()

    def set_device(self, diameter: float | None, length: float | None) -> None:
        self._device = (diameter, length)
        self._replan()

    def error_text(self) -> str:
        return self.session.plan_error or ""

    # --- internals ---
    def _slider_moved(self, value):
        if not self._syncing and not self.slider.isSliderDown():   # keyboard / wheel
            self.set_centre(value / TICKS_PER_MM)

    def _boxes_changed(self, _=None):
        d, L = self.diameter_box.currentData(), self.length_box.currentData()
        if (d is None) != (L is None):     # pick both sizes before leaving automatic sizing
            return
        self.set_device(d, L)

    def _replan(self) -> None:
        s = self.session
        if s.aneurysm_point is None:
            return
        d, L = self._device
        path = self.path_box.currentIndex() if self.path_box.count() else None
        s.plan(path_index=path, centre_s=self._centre, diameter=d, length=L)
        self.viewer.show_plan(s.placement)
        self.window_.refresh()

    def refresh(self) -> None:
        s = self.session
        self._syncing = True
        try:
            if s.vessel is not None and self.path_box.count() != len(s.vessel.paths):
                self.path_box.clear()
                for i, p in enumerate(s.vessel.paths):
                    self.path_box.addItem(f"path {i} ({p.length:.0f} mm)")
            p = s.placement
            if p is not None:
                self.path_box.setCurrentIndex(p.path_index)
                self.slider.setRange(0, int(p.path.length * TICKS_PER_MM))
                self.slider.setValue(int(round((p.s_start + p.s_end) / 2 * TICKS_PER_MM)))
                dev = p.device
                self.summary.setText(
                    f"Device {dev.diameter:.2f} × {dev.length:.0f} mm (rated); deployed {p.s_end - p.s_start:.1f} mm "
                    f"long, from {p.s_start:.1f} to {p.s_end:.1f} mm along the path. Neck {p.neck_span[0]:.1f}–"
                    f"{p.neck_span[1]:.1f} mm.")
            else:
                self.summary.setText("")
            self.error.setText(self.error_text())
            enabled = s.aneurysm_point is not None and not self.window_.busy
            for w in (self.path_box, self.slider, self.diameter_box, self.length_box):
                w.setEnabled(enabled)
        finally:
            self._syncing = False

    def reset(self) -> None:
        """New aneurysm point: back to automatic position and size."""
        self._centre, self._device = None, (None, None)
        self.diameter_box.setCurrentIndex(0)
        self.length_box.setCurrentIndex(0)
