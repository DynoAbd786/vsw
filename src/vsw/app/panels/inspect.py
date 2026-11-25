from PySide6.QtWidgets import QCheckBox, QHeaderView, QLabel, QTableWidget, QTableWidgetItem

from vsw.app.panels import Panel

LAYERS = (("vessel", "Vessel"), ("stent", "Stent"), ("centrelines", "Centrelines"), ("gaps", "Colour by gap to wall"))


class InspectPanel(Panel):
    title = "6. Inspect"
    help = "Every automatic check, the metal coverage over the aneurysm opening, and what to show."

    def __init__(self, window):
        super().__init__(window)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["check", "result", "value", "limit"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(260)
        self.layout_.addWidget(self.table)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.layout_.addWidget(self.summary)
        self.boxes = {}
        for name, label in LAYERS:
            box = QCheckBox(label)
            box.setChecked(True)
            box.toggled.connect(lambda on, n=name: self.set_layer(n, on))
            self.boxes[name] = box
            self.layout_.addWidget(box)
        self.layout_.addStretch(1)

    def set_layer(self, name: str, visible: bool) -> None:
        if self.boxes[name].isChecked() != visible:
            self.boxes[name].setChecked(visible)   # re-enters through toggled
            return
        self.viewer.set_layer_visible(name, visible)

    def rows(self) -> list[tuple[str, bool]]:
        dep = self.session.deployment
        return [] if dep is None else [(c.name, c.passed) for c in dep.checks]

    def refresh(self) -> None:
        dep = self.session.deployment
        checks = [] if dep is None else dep.checks
        self.table.setRowCount(len(checks))
        for i, c in enumerate(checks):
            for j, text in enumerate((c.name, "ok" if c.passed else "FAIL", f"{c.value:.4g}", f"{c.limit:.4g}")):
                item = QTableWidgetItem(text)
                item.setToolTip(c.detail)
                self.table.setItem(i, j, item)
        if dep is None:
            self.summary.setText("")
        else:
            d = dep.placement.device
            cov = "n/a" if dep.coverage is None else f"{dep.coverage:.1%}"
            self.summary.setText(f"Device {d.diameter:.2f} × {d.length:.0f} mm, {d.n_wires} wires of "
                                 f"{d.wire_diameter * 1000:.0f} µm. Metal coverage over the opening: {cov}.")
