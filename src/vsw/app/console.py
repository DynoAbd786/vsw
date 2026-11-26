"""Console dock: a timestamped log of every step, library message and error."""
from datetime import datetime

from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QDockWidget, QTreeWidget, QTreeWidgetItem


class ConsoleDock(QDockWidget):
    def __init__(self, parent=None):
        super().__init__("Console", parent)
        self.setObjectName("console")
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.setWidget(self.tree)
        self.dark = False

    def set_dark(self, dark: bool) -> None:
        self.dark = dark

    def log(self, message: str, level: str = "info", details: str | None = None) -> None:
        item = QTreeWidgetItem([f"{datetime.now():%H:%M:%S}  {message}"])
        if level == "error":
            item.setForeground(0, QBrush(QColor("#ff6b6b" if self.dark else "#b00020")))
        elif level == "warning":
            item.setForeground(0, QBrush(QColor("#ffd166" if self.dark else "#8a6100")))
        if details:
            for line in details.rstrip().splitlines():
                item.addChild(QTreeWidgetItem([line]))
        self.tree.addTopLevelItem(item)
        self.tree.scrollToItem(item)

    def lines(self) -> list[str]:
        return [self.tree.topLevelItem(i).text(0) for i in range(self.tree.topLevelItemCount())]
