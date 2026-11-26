"""Vessel tab: Load, Ends & centrelines, Aneurysm."""
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import (QComboBox, QAbstractItemView, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem)

from vsw.app.session import Action, Step
from vsw.app.tabs import Group, Tab

MESH_FILTER = "Surfaces (*.vtp *.stl *.obj *.vtk)"


class LoadGroup(Group):
    action = Action.OPEN

    def __init__(self, window):
        super().__init__("Load", window)
        form = QFormLayout()
        self.scale = QDoubleSpinBox()
        self.scale.setRange(0.001, 10000)
        self.scale.setDecimals(3)
        self.scale.setValue(1.0)
        self.scale.setToolTip("1000 if the file is in metres")
        form.addRow("Scale", self.scale)
        self.layout_.addLayout(form)
        self.open_button = QPushButton("Open… (Ctrl+O)")
        self.open_button.clicked.connect(self.choose_file)
        self.layout_.addWidget(self.open_button)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.layout_.addWidget(self.info)

    def set_scale(self, value: float) -> None:
        self.scale.setValue(value)

    def choose_file(self) -> None:
        start = str(self.window_.settings.value("last_open", ""))
        path, _ = QFileDialog.getOpenFileName(self, "Open vessel", start, MESH_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path) -> None:
        path, scale = Path(path), self.scale.value()

        def done(_):
            s = self.session
            self.window_.settings.setValue("last_open", str(path.parent))
            self.viewer.show_overlay(None)
            self.viewer.show_vessel(s.surface)
            self.viewer.show_ends(s.ends, None)
            self.info.setText(f"{path.name}: {s.surface.n_points} points, {len(s.ends)} open ends")

        self.window_.start_job(lambda: self.session.load(path, scale), done, label="Loading the vessel")


class EndsGroup(Group):
    action = Action.FIND_CENTRELINES
    ROLES = ("Inlet", "Outlet")

    def __init__(self, window):
        super().__init__("Ends && centrelines", window)
        hint = QLabel("Label each open end: an inlet is where blood comes in (several are allowed), an outlet where "
                      "it leaves. For CFD each end becomes a boundary patch.")
        hint.setWordWrap(True)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["end", "radius (mm)", "role"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setMaximumHeight(180)
        # outside the body that is disabled while Find centrelines is blocked: relabelling is how to unblock it
        self.layout().insertWidget(1, hint)
        self.layout().insertWidget(2, self.table)
        row = QHBoxLayout()
        self.pick_inlet = QPushButton("Pick inlet")
        self.pick_outlet = QPushButton("Pick outlet")
        self.pick_inlet.clicked.connect(lambda: self._pick(True))
        self.pick_outlet.clicked.connect(lambda: self._pick(False))
        row.addWidget(self.pick_inlet)
        row.addWidget(self.pick_outlet)
        self.layout_.addLayout(row)
        self.seed_label = QLabel("")
        self.layout_.addWidget(self.seed_label)
        self.go = QPushButton("Find centrelines")
        self.go.clicked.connect(self.find_centrelines)
        self.layout_.addWidget(self.go)
        self._shown_ends = None
        self.inlet_seeds, self.outlet_seeds = [], []

    def refresh(self) -> None:
        super().refresh()
        self.table.setEnabled(self.session.surface is not None and not self.window_.busy)

    def row_count(self) -> int:
        return self.table.rowCount()

    def role_box(self, end: int) -> QComboBox:
        return self.table.cellWidget(end, 2)

    def _role_changed(self, end: int, text: str) -> None:
        s = self.session
        if self.window_.busy or end >= len(s.end_roles):
            return
        had = s.vessel is not None
        s.set_end_role(end, text.lower())
        if had and s.vessel is None:
            self.viewer.show_aneurysm(None)
            self.viewer.show_plan(None)
            self.viewer.show_centrelines(None)
        self.viewer.show_ends(s.ends, s.end_roles.index("inlet") if "inlet" in s.end_roles else None)
        self.window_.refresh()

    def choose_inlet_near(self, point: np.ndarray) -> None:
        """Make the end nearest `point` the only inlet."""
        ends = self.session.ends
        k = int(np.argmin([np.linalg.norm(e.centre - point) for e in ends]))
        for j in range(len(ends)):
            self.role_box(j).setCurrentText("Inlet" if j == k else "Outlet")

    def update_view(self) -> None:
        s = self.session
        if s.ends is not self._shown_ends:
            self._shown_ends = s.ends
            self.table.setRowCount(len(s.ends))
            for i, e in enumerate(s.ends):
                self.table.setItem(i, 0, QTableWidgetItem(str(i)))
                self.table.setItem(i, 1, QTableWidgetItem(f"{e.radius:.2f}"))
                box = QComboBox()
                box.addItems(self.ROLES)
                box.currentTextChanged.connect(lambda text, k=i: self._role_changed(k, text))
                self.table.setCellWidget(i, 2, box)
            self.inlet_seeds, self.outlet_seeds = [], []
        for i, role in enumerate(s.end_roles):
            box = self.role_box(i)
            if box is not None and box.currentText().lower() != role:
                box.blockSignals(True)
                box.setCurrentText(role.capitalize())
                box.blockSignals(False)
        closed = s.surface is not None and not s.ends
        self.pick_inlet.setVisible(closed)
        self.pick_outlet.setVisible(closed)
        self.seed_label.setText(f"{len(self.inlet_seeds)} inlets, {len(self.outlet_seeds)} outlets" if closed else "")

    def _pick(self, inlet: bool):
        def got(point):
            if self.window_.busy:
                return
            if inlet:
                self.inlet_seeds.append(np.asarray(point))
            else:
                self.outlet_seeds.append(np.asarray(point))
            self.window_.cancel_pick()
            self.window_.refresh()
        self.window_.begin_pick(got, "Click the inlet" if inlet else "Click an outlet")

    def find_centrelines(self) -> None:
        s = self.session
        seeds = None
        if not s.ends:
            seeds = (list(self.inlet_seeds), list(self.outlet_seeds)) if self.inlet_seeds else None
        def done(_):
            from vsw.app.tabs.stent import show_plan_messages
            self.viewer.show_aneurysm(None)
            self.viewer.show_plan(s.placement)     # the default plan; also drops a replay or a drawn stent
            self.viewer.show_centrelines(s.vessel.centrelines)
            self.viewer.show_ends(s.ends, s.inlet)
            show_plan_messages(self.window_, s.placement)

        self.window_.start_job(lambda: s.prepare(seeds=seeds), done, label="Finding the centrelines")


class AneurysmGroup(Group):
    action = Action.PICK_ANEURYSM

    def __init__(self, window):
        super().__init__("Aneurysm", window)
        row = QHBoxLayout()
        self.click_button = QPushButton("Click the aneurysm")
        self.click_button.clicked.connect(self.start_pick)
        self.suggest_button = QPushButton("Suggest point")
        self.suggest_button.setToolTip("Guess a point on the aneurysm (the wall that bulges most)")
        self.suggest_button.clicked.connect(self.suggest)
        row.addWidget(self.click_button)
        row.addWidget(self.suggest_button)
        self.layout_.addLayout(row)
        self.suggest_stent_button = QPushButton("Suggest a stent")
        self.suggest_stent_button.setToolTip("Replace the plan with a best fit for this aneurysm, to adjust from")
        self.suggest_stent_button.clicked.connect(self.suggest_stent)
        self.layout_.addWidget(self.suggest_stent_button)
        self.point_label = QLabel("")
        self.layout_.addWidget(self.point_label)

    def start_pick(self) -> None:
        def got(point):
            self.window_.cancel_pick()
            self.pick(point)
        self.window_.begin_pick(got, "Click the aneurysm wall · Esc to cancel")

    def suggest(self) -> None:
        try:
            point = self.session.suggest_aneurysm()
        except Exception as e:
            self.window_.report_error(e)
            return
        self.pick(point)

    def pick(self, point: np.ndarray) -> None:
        if self.window_.busy:          # a click that arrives while a job runs must not change its inputs
            return
        # however the point was set (a click, Suggest point), no pick may stay armed: the next click in the
        # view, meant to rotate, would otherwise move the aneurysm point
        self.window_.cancel_pick()
        stent = getattr(self.window_, "stent_tab", None)
        if stent is not None:
            stent.reset_plan_controls()
        self.session.set_aneurysm(np.asarray(point, float))
        if stent is not None:
            stent.show_device(self.session.placement.device)   # the controls hold the suggestion
        self.viewer.show_aneurysm(self.session.aneurysm_point)
        self.viewer.show_plan(self.session.placement)
        from vsw.app.tabs.stent import show_plan_messages
        show_plan_messages(self.window_, self.session.placement)
        self.window_.refresh()
        if stent is not None:
            self.window_.tabs.setCurrentWidget(stent)

    def suggest_stent(self) -> None:
        if self.window_.busy or self.session.aneurysm_point is None:
            return
        stent = getattr(self.window_, "stent_tab", None)
        if stent is not None:
            stent.reset_plan_controls()
        self.session.suggest_stent()
        if stent is not None:
            stent.show_device(self.session.placement.device)
        self.viewer.show_plan(self.session.placement)
        from vsw.app.tabs.stent import show_plan_messages
        show_plan_messages(self.window_, self.session.placement)
        self.window_.refresh()

    def update_view(self) -> None:
        p = self.session.aneurysm_point
        self.point_label.setText("" if p is None else "point: " + ", ".join(f"{x:.2f}" for x in p))
        self.suggest_stent_button.setEnabled(p is not None)


class VesselTab(Tab):
    def __init__(self, window):
        self.load = LoadGroup(window)
        self.ends = EndsGroup(window)
        self.aneurysm = AneurysmGroup(window)
        super().__init__([self.load, self.ends, self.aneurysm])
