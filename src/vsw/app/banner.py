"""Non-blocking message strip at the top of the Controls dock (instead of pop-up dialogs)."""
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton

STYLES = {"error": "background:#fde7e9; color:#8a1020; border:1px solid #e8a0a8;",
          "warning": "background:#fff4d6; color:#6b4e00; border:1px solid #e9cf7f;",
          "info": "background:#e7f1fd; color:#0b3d73; border:1px solid #a9c8ee;"}
DARK_STYLES = {"error": "background:#3a1d21; color:#ffb4bc; border:1px solid #7a2e38;",
               "warning": "background:#3a3018; color:#ffd98a; border:1px solid #7a6326;",
               "info": "background:#1b2b40; color:#a9cdfb; border:1px solid #2f4f7a;"}


class Banner(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 4, 4, 4)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        close = QToolButton()
        close.setText("✕")
        close.setAutoRaise(True)
        close.clicked.connect(self.clear)
        row.addWidget(self.label, 1)
        row.addWidget(close)
        self.dark = False
        self._level = "info"
        self.hide()

    def set_dark(self, dark: bool) -> None:
        self.dark = dark
        if self.isVisible():
            self._style()

    def _style(self):
        styles = DARK_STYLES if self.dark else STYLES
        self.setStyleSheet("QFrame{" + styles.get(self._level, styles["info"]) + " border-radius:4px;}")

    def show_message(self, text: str, level: str = "info") -> None:
        self.label.setText(text)
        self._level = level
        self._style()
        self.show()

    def clear(self) -> None:
        self.label.setText("")
        self._level = None
        self.hide()

    @property
    def level(self) -> str | None:
        """"error", "warning" (amber), "info", or None when nothing is shown."""
        return getattr(self, "_level", None) if self.label.text() else None

    def text(self) -> str:
        return self.label.text()
