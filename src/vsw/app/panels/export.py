from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton

from vsw.app.panels import Panel


class ExportPanel(Panel):
    title = "7. Export"
    help = ("Writes combined.vtm (vessel + stent), fluid.stl (sealed solid), metrics.json and the rest, in the "
            "same layout as `vsw deploy`.")

    def __init__(self, window):
        super().__init__(window)
        row = QHBoxLayout()
        self.folder = QLineEdit("runs")
        browse = QPushButton("…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.folder)
        row.addWidget(browse)
        self.layout_.addLayout(row)
        self.export_button = QPushButton("Export")
        self.export_button.clicked.connect(lambda: self.export(Path(self.folder.text())))
        self.layout_.addWidget(self.export_button)
        self.result = QLabel("")
        self.result.setWordWrap(True)
        self.layout_.addWidget(self.result)
        self.layout_.addStretch(1)
        self.last_run: Path | None = None

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Output folder", self.folder.text())
        if d:
            self.folder.setText(d)

    def export(self, folder: Path) -> None:
        def done(run):
            self.last_run = run
            self.result.setText(f"Saved to {run}")

        self.window_.start_job(lambda: self.session.export(Path(folder)), done)

    def refresh(self) -> None:
        self.export_button.setEnabled(self.session.deployment is not None and not self.window_.busy)
        if self.session.last_run is None:
            self.last_run = None
            self.result.setText("")
