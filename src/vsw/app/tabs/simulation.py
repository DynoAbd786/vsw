from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

TEXT = ("Blood-flow simulation will use the sealed solid (fluid.stl) written by Export. "
        "Not available yet.")


class SimulationTab(QWidget):
    def __init__(self):
        super().__init__()
        col = QVBoxLayout(self)
        self.label = QLabel(TEXT)
        self.label.setWordWrap(True)
        col.addWidget(self.label)
        col.addStretch(1)

    def text(self) -> str:
        return self.label.text()
