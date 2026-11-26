"""Results tab: checks, coverage, timings, export."""
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget,
                               QTableWidgetItem)

from vsw.app.session import Action
from vsw.app.tabs import Group, Tab


class ChecksGroup(Group):
    action = Action.EXPORT   # blocked with "… first" until there is a deployment

    def __init__(self, window):
        super().__init__("Checks", window)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["check", "kind", "result", "value", "limit"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # sized to its rows instead (_fit)
        self.layout_.addWidget(self.table)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.layout_.addWidget(self.summary)

    def update_view(self) -> None:
        dep = self.session.deployment
        checks = [] if dep is None else dep.checks
        self.table.setRowCount(len(checks))
        for i, c in enumerate(checks):
            kind = "tool check" if c.kind == "tool" else "finding"
            result = ("n/a" if c.passed is None else "ok" if c.passed else
                      "FAIL" if c.kind == "tool" else "over limit")
            colour = (QColor("#d64545") if c.passed is False and c.kind == "tool" else
                      QColor("#c98a00") if c.passed is False else None)
            for j, text in enumerate((c.name, kind, result, f"{c.value:.4g}", f"{c.limit:.4g}")):
                item = QTableWidgetItem(text)
                item.setToolTip(c.detail)
                if colour is not None:
                    item.setForeground(colour)
                self.table.setItem(i, j, item)
        self._fit()
        if dep is None:
            self.summary.setText("")
        else:
            cov = "n/a" if dep.coverage is None else f"{dep.coverage:.1%}"
            parts = [f"Metal coverage over the aneurysm opening: {cov}."]
            if dep.openings_covered:
                parts.append("Openings covered: " + "; ".join(
                    f"{o['label']} {o['area']:.1f} mm² ({o['coverage']:.0%} wire)" for o in dep.openings_covered) + ".")
            if dep.placement.warnings:
                parts.append("Plan warnings: " + "; ".join(w.message for w in dep.placement.warnings) + ".")
            parts.append(f"Time: {sum(dep.timings.values()):.1f} s.")
            self.summary.setText(" ".join(parts))


    def _fit(self) -> None:
        """Exactly as tall as the header and rows: no scroll bar, no empty area, the summary right below."""
        self.table.resizeRowsToContents()
        h = self.table.horizontalHeader().height() + sum(self.table.rowHeight(i) for i in range(self.table.rowCount()))
        self.table.setFixedHeight(h + 2 * self.table.frameWidth())


class ExportGroup(Group):
    action = Action.EXPORT

    def __init__(self, window):
        super().__init__("Export", window)
        row = QHBoxLayout()
        self.folder = QLineEdit(str(window.settings.value("last_export", str(Path.home() / "vsw-runs"))))
        browse = QPushButton("…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder)
        row.addWidget(browse)
        self.layout_.addLayout(row)
        buttons = QHBoxLayout()
        self.export_button = QPushButton("Export (Ctrl+E)")
        self.export_button.clicked.connect(lambda: self.export(Path(self.folder.text())))
        self.open_button = QPushButton("Open folder")
        self.open_button.clicked.connect(self._open_folder)
        buttons.addWidget(self.export_button)
        buttons.addWidget(self.open_button)
        self.layout_.addLayout(buttons)
        self.result = QLabel("")
        self.result.setWordWrap(True)
        self.layout_.addWidget(self.result)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Output folder", self.folder.text())
        if d:
            self.folder.setText(d)

    def _open_folder(self):
        run = self.session.last_run
        if run is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(run)))

    def export(self, folder: Path) -> None:
        def done(run):
            self.window_.settings.setValue("last_export", str(Path(folder)))
            self.result.setText(f"Saved to {run}")

        self.window_.start_job(lambda: self.session.export(Path(folder)), done, label="Exporting")

    def update_view(self) -> None:
        self.open_button.setEnabled(self.session.last_run is not None)
        if self.session.last_run is None:
            self.result.setText("")


class ResultsTab(Tab):
    def __init__(self, window):
        self.window_ = window
        self.checks = ChecksGroup(window)
        self.export_group = ExportGroup(window)
        super().__init__([self.checks, self.export_group])

    def rows(self) -> list[tuple[str, bool]]:
        dep = self.window_.session.deployment
        return [] if dep is None else [(c.name, c.passed) for c in dep.checks]

    def coverage_text(self) -> str:
        return self.checks.summary.text()

    def export(self, folder: Path) -> None:
        self.export_group.export(folder)

    @property
    def last_run(self) -> Path | None:
        return self.window_.session.last_run
