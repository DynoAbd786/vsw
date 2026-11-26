"""Display tab: layers, vessel opacity, camera, screenshot."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFileDialog, QFormLayout, QHBoxLayout, QPushButton, QSlider

from vsw.app.tabs import Group, Tab

LAYERS = [("vessel", "Vessel"), ("centrelines", "Centrelines"), ("ends", "Open ends"),
          ("aneurysm", "Aneurysm point"), ("plan", "Planned stent"), ("stent", "Stent"),
          ("gaps", "Colour the stent by its gap to the wall")]


class LayersGroup(Group):
    def __init__(self, window):
        super().__init__("Layers", window)
        self.boxes: dict[str, QCheckBox] = {}
        for name, label in LAYERS:
            box = QCheckBox(label)
            box.setChecked(True)
            box.toggled.connect(lambda on, n=name: self._toggled(n, on))
            self.boxes[name] = box
            self.layout_.addWidget(box)
        self._syncing = False

    def _toggled(self, name, on):
        if not self._syncing:
            self.viewer.set_layer_visible(name, on)

    def update_view(self) -> None:
        self._syncing = True
        try:
            for name, box in self.boxes.items():
                box.setChecked(self.viewer.layer_visible(name))
        finally:
            self._syncing = False


class ViewGroup(Group):
    def __init__(self, window):
        super().__init__("View", window)
        form = QFormLayout()
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(10, 100)
        self.opacity.setValue(35)
        self.opacity.valueChanged.connect(lambda v: self.viewer.set_opacity("vessel", v / 100))
        form.addRow("Vessel opacity", self.opacity)
        self.layout_.addLayout(form)
        row = QHBoxLayout()
        self.reset = QPushButton("Reset view")
        self.frame_aneurysm = QPushButton("Frame aneurysm")
        self.frame_stent = QPushButton("Frame stent (F)")
        self.reset.clicked.connect(lambda: self.viewer.frame("vessel"))
        self.frame_aneurysm.clicked.connect(lambda: self.viewer.frame("aneurysm"))
        self.frame_stent.clicked.connect(lambda: self.viewer.frame("stent"))
        for b in (self.reset, self.frame_aneurysm, self.frame_stent):
            row.addWidget(b)
        self.layout_.addLayout(row)
        self.shot = QPushButton("Save screenshot…")
        self.shot.clicked.connect(self._choose_shot)
        self.layout_.addWidget(self.shot)

    def _choose_shot(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save screenshot", "vsw.png", "PNG (*.png)")
        if path:
            self.save_screenshot(Path(path))

    def save_screenshot(self, path: Path) -> None:
        self.viewer.screenshot(path)
        self.window_.console_dock.log(f"Saved screenshot {path}")


class DisplayTab(Tab):
    def __init__(self, window):
        self.layers = LayersGroup(window)
        self.view = ViewGroup(window)
        super().__init__([self.layers, self.view])

    @property
    def boxes(self):
        return self.layers.boxes

    @property
    def opacity(self):
        return self.view.opacity

    @property
    def frame_aneurysm(self):
        return self.view.frame_aneurysm
