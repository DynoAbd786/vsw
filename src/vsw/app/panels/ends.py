import numpy as np
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem)

from vsw.app.panels import Panel
from vsw.app.session import Step


class EndsPanel(Panel):
    title = "2. Open ends and centrelines"
    help = ("Select the inlet (where blood comes in; the largest opening by default), then find the "
            "centrelines. A surface with no open ends needs an inlet and outlets picked on the vessel.")

    def __init__(self, window):
        super().__init__(window)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["end", "radius (mm)"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.itemSelectionChanged.connect(self._show_inlet)
        self.layout_.addWidget(self.table)
        seeds = QHBoxLayout()
        self.pick_inlet = QPushButton("Pick inlet")
        self.pick_outlet = QPushButton("Pick outlet")
        self.pick_inlet.clicked.connect(lambda: self._pick(True))
        self.pick_outlet.clicked.connect(lambda: self._pick(False))
        seeds.addWidget(self.pick_inlet)
        seeds.addWidget(self.pick_outlet)
        self.layout_.addLayout(seeds)
        self.seed_label = QLabel("")
        self.layout_.addWidget(self.seed_label)
        self.go = QPushButton("Find centrelines")
        self.go.clicked.connect(self.find_centrelines)
        self.layout_.addWidget(self.go)
        self.layout_.addStretch(1)
        self._shown_ends = None
        self.inlet_seed, self.outlet_seeds = None, []

    def row_count(self) -> int:
        return self.table.rowCount()

    def refresh(self) -> None:
        s = self.session
        if s.ends is not self._shown_ends:
            self._shown_ends = s.ends
            self.table.setRowCount(len(s.ends))
            for i, e in enumerate(s.ends):
                self.table.setItem(i, 0, QTableWidgetItem(str(i)))
                self.table.setItem(i, 1, QTableWidgetItem(f"{e.radius:.2f}"))
            if s.ends:
                self.table.selectRow(0)
            self.inlet_seed, self.outlet_seeds = None, []
        closed = s.surface is not None and not s.ends
        self.pick_inlet.setVisible(closed)
        self.pick_outlet.setVisible(closed)
        self.seed_label.setText(f"inlet {'set' if self.inlet_seed is not None else 'not set'}, "
                                f"{len(self.outlet_seeds)} outlets" if closed else "")
        self.go.setEnabled(not self.window_.busy and s.surface is not None)

    def selected_inlet(self) -> int | None:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def choose_inlet_near(self, point: np.ndarray) -> None:
        ends = self.session.ends
        self.table.selectRow(int(np.argmin([np.linalg.norm(e.centre - point) for e in ends])))

    def _show_inlet(self):
        self.viewer.show_ends(self.session.ends, self.selected_inlet())

    def _pick(self, inlet: bool):
        def got(point):
            if self.window_.busy:
                return
            if inlet:
                self.inlet_seed = np.asarray(point)
            else:
                self.outlet_seeds.append(np.asarray(point))
            self.viewer.disable_pick()
            self.refresh()
        self.viewer.enable_surface_pick(got)

    def find_centrelines(self) -> None:
        s = self.session
        seeds = None
        if not s.ends:
            seeds = (self.inlet_seed, self.outlet_seeds) if self.inlet_seed is not None else None
        inlet = self.selected_inlet()

        def done(_):
            self.viewer.show_aneurysm(None)
            self.viewer.show_plan(None)     # also drops a replay or a drawn stent
            self.viewer.show_centrelines(s.vessel.centrelines)
            self.viewer.show_ends(s.ends, s.inlet)
            self.window_.go_to(Step.ANEURYSM)

        self.window_.start_job(lambda: s.prepare(inlet=inlet, seeds=seeds), done)
