from pathlib import Path

from PySide6.QtWidgets import QDoubleSpinBox, QFileDialog, QFormLayout, QLabel, QPushButton

from vsw.app.panels import Panel
from vsw.app.session import Step


class LoadPanel(Panel):
    title = "1. Load a vessel"
    help = "A surface mesh (VTP, STL, OBJ or VTK) in millimetres. Use scale 1000 for a file in metres."

    def __init__(self, window):
        super().__init__(window)
        form = QFormLayout()
        self.scale = QDoubleSpinBox()
        self.scale.setRange(0.001, 10000)
        self.scale.setDecimals(3)
        self.scale.setValue(1.0)
        form.addRow("Scale", self.scale)
        self.layout_.addLayout(form)
        self.open_button = QPushButton("Open…")
        self.open_button.clicked.connect(self._choose)
        self.layout_.addWidget(self.open_button)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.layout_.addWidget(self.info)
        self.layout_.addStretch(1)

    def set_scale(self, value: float) -> None:
        self.scale.setValue(value)

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open vessel", "", "Surfaces (*.vtp *.stl *.obj *.vtk)")
        if path:
            self.open_path(path)

    def open_path(self, path) -> None:
        path, scale = Path(path), self.scale.value()

        def done(_):
            s = self.session
            self.viewer.show_vessel(s.surface)
            self.viewer.show_ends(s.ends, None)
            self.info.setText(f"{path.name}: {s.surface.n_points} points, {len(s.ends)} open ends")
            self.window_.go_to(Step.ENDS)

        self.window_.start_job(lambda: self.session.load(path, scale), done)

    def refresh(self) -> None:
        self.open_button.setEnabled(not self.window_.busy)
