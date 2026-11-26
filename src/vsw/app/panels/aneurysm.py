import numpy as np
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

from vsw.app.panels import Panel
from vsw.app.session import Step


class AneurysmPanel(Panel):
    title = "3. Mark the aneurysm"
    help = ("Click a point on the aneurysm wall (its dome is best), or let vsw suggest one. The stent is then "
            "placed and sized automatically; adjust it in the next step.")

    def __init__(self, window):
        super().__init__(window)
        row = QHBoxLayout()
        self.click_button = QPushButton("Click the aneurysm")
        self.click_button.clicked.connect(self._start_pick)
        self.suggest_button = QPushButton("Suggest")
        self.suggest_button.clicked.connect(self.suggest)
        row.addWidget(self.click_button)
        row.addWidget(self.suggest_button)
        self.layout_.addLayout(row)
        self.point_label = QLabel("no point yet")
        self.layout_.addWidget(self.point_label)
        self.layout_.addStretch(1)

    def _start_pick(self):
        def got(point):
            self.viewer.disable_pick()
            self.pick(point)
        self.viewer.enable_surface_pick(got)

    def suggest(self) -> None:
        try:
            point = self.session.suggest_aneurysm()
        except Exception as e:
            self.window_.show_error(e)
            return
        self.pick(point)

    def pick(self, point: np.ndarray) -> None:
        if self.window_.busy:          # a click that arrives while a job runs must not change its inputs
            return
        self.window_.plan_panel.reset()
        self.session.set_aneurysm(np.asarray(point, float))
        self.viewer.show_aneurysm(self.session.aneurysm_point)
        self.viewer.show_plan(self.session.placement)
        self.window_.refresh()
        self.window_.go_to(Step.PLAN)

    def refresh(self) -> None:
        p = self.session.aneurysm_point
        self.point_label.setText("no point yet" if p is None else "point: " + ", ".join(f"{x:.2f}" for x in p))
        ready = self.session.vessel is not None and not self.window_.busy
        self.click_button.setEnabled(ready)
        self.suggest_button.setEnabled(ready)
