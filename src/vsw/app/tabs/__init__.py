"""Tabs of the Controls dock. Each holds groups; a group shows why it is disabled instead of hiding."""
from PySide6.QtWidgets import QGroupBox, QLabel, QVBoxLayout, QWidget

from vsw.app.session import Action


class Group(QGroupBox):
    action: Action | None = None   # the workflow action whose readiness enables this group

    def __init__(self, title: str, window):
        super().__init__(title)
        self.window_ = window
        outer = QVBoxLayout(self)
        self.reason_label = QLabel("")
        self.reason_label.setStyleSheet("color: palette(mid); font-style: italic;")
        self.reason_label.setWordWrap(True)
        outer.addWidget(self.reason_label)
        self.body = QWidget()
        self.layout_ = QVBoxLayout(self.body)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.body, 1)

    @property
    def session(self):
        return self.window_.session

    @property
    def viewer(self):
        return self.window_.viewer

    def refresh(self) -> None:
        reason = self.session.blocked_reason(self.action) if self.action is not None else None
        self.reason_label.setText(reason or "")
        self.reason_label.setVisible(bool(reason))
        self.body.setEnabled(reason is None and not self.window_.busy)
        self.update_view()

    def update_view(self) -> None:
        """Re-read the session into this group's widgets."""


class Tab(QWidget):
    def __init__(self, groups: list[Group], stretch: Group | None = None):
        """`stretch`: the group that takes the spare height (a table that should fill a tall window);
        otherwise the spare height goes under the groups."""
        super().__init__()
        col = QVBoxLayout(self)
        for g in groups:
            col.addWidget(g, 1 if g is stretch else 0)
        if stretch is None:
            col.addStretch(1)
        self.groups = groups

    def refresh(self) -> None:
        for g in self.groups:
            g.refresh()
