"""One panel per workflow step."""
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class Panel(QWidget):
    title = ""
    help = ""

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.layout_ = QVBoxLayout(self)
        heading = QLabel(f"<b>{self.title}</b>")
        self.layout_.addWidget(heading)
        if self.help:
            text = QLabel(self.help)
            text.setWordWrap(True)
            self.layout_.addWidget(text)

    @property
    def session(self):
        return self.window_.session

    @property
    def viewer(self):
        return self.window_.viewer

    def refresh(self) -> None:
        """Re-read the session; called by the window after every change."""
