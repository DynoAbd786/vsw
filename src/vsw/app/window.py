"""Main window: step list | 3D view | step panel."""
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QSplitter, QStackedWidget)

from vsw.app import worker
from vsw.app.session import Session, Step

STEP_TITLES = {Step.LOAD: "1. Load vessel", Step.ENDS: "2. Ends & centrelines", Step.ANEURYSM: "3. Aneurysm",
               Step.PLAN: "4. Plan stent", Step.DEPLOY: "5. Deploy", Step.INSPECT: "6. Inspect",
               Step.EXPORT: "7. Export"}


class MainWindow(QMainWindow):
    def __init__(self, session: Session, viewer):
        super().__init__()
        self.session, self.viewer = session, viewer
        self.busy = False
        self.closing = False
        self.last_error: str | None = None
        self.setWindowTitle("vsw — virtual flow-diverter deployment")
        self.steps = QListWidget()
        for step in Step:
            self.steps.addItem(QListWidgetItem(STEP_TITLES[step]))
        self.panels = QStackedWidget()
        self.panel_for: dict[Step, object] = {}
        for step in Step:
            self.add_panel(step, QLabel(STEP_TITLES[step]))
        from vsw.app.panels.ends import EndsPanel
        from vsw.app.panels.load import LoadPanel
        self.load_panel = LoadPanel(self)
        self.add_panel(Step.LOAD, self.load_panel)
        self.ends_panel = EndsPanel(self)
        self.add_panel(Step.ENDS, self.ends_panel)
        from vsw.app.panels.aneurysm import AneurysmPanel
        from vsw.app.panels.plan import PlanPanel
        self.aneurysm_panel = AneurysmPanel(self)
        self.add_panel(Step.ANEURYSM, self.aneurysm_panel)
        self.plan_panel = PlanPanel(self)
        self.add_panel(Step.PLAN, self.plan_panel)
        from vsw.app.panels.deploy import DeployPanel
        from vsw.app.panels.export import ExportPanel
        from vsw.app.panels.inspect import InspectPanel
        self.deploy_panel = DeployPanel(self)
        self.add_panel(Step.DEPLOY, self.deploy_panel)
        self.inspect_panel = InspectPanel(self)
        self.add_panel(Step.INSPECT, self.inspect_panel)
        self.export_panel = ExportPanel(self)
        self.add_panel(Step.EXPORT, self.export_panel)
        self.steps.currentRowChanged.connect(self.panels.setCurrentIndex)
        self.steps.currentRowChanged.connect(lambda _: self.viewer.disable_pick())
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.steps)
        split.addWidget(viewer.widget())
        split.addWidget(self.panels)
        split.setStretchFactor(1, 1)
        self.setCentralWidget(split)
        self.resize(1400, 850)
        self.steps.setCurrentRow(0)
        self.refresh()

    def add_panel(self, step: Step, panel) -> None:
        """Install (or replace) the panel shown for `step`."""
        if step in self.panel_for:
            old = self.panel_for[step]
            self.panels.removeWidget(old)
            old.deleteLater()
        self.panels.insertWidget(int(step), panel)
        self.panel_for[step] = panel

    def step_enabled(self, step: Step) -> bool:
        done = self.session.completed()
        return step == Step.LOAD if done is None else step <= done + 1

    def refresh(self) -> None:
        for step in Step:
            item = self.steps.item(int(step))
            flags = item.flags()
            enabled = self.step_enabled(step)
            item.setFlags(flags | Qt.ItemIsEnabled if enabled else flags & ~Qt.ItemIsEnabled)
        for panel in self.panel_for.values():
            if hasattr(panel, "refresh"):
                panel.refresh()
        self.statusBar().showMessage("working…" if self.busy else (self.last_error or "ready"))

    def go_to(self, step: Step) -> None:
        if self.step_enabled(step):
            self.steps.setCurrentRow(int(step))

    def start_job(self, fn: Callable, on_done: Callable) -> bool:
        """Run `fn` on a worker thread; False (and nothing started) while another job runs."""
        if self.busy:
            return False
        self.viewer.disable_pick()   # a pick armed earlier must not change the session mid-job
        self.busy, self.last_error = True, None
        self.refresh()

        def done(result):
            self.busy = False
            try:
                on_done(result)
            finally:
                self.refresh()
                if self.closing:
                    self.close()

        def failed(error):
            self.busy = False
            if self.closing:              # no dialog while closing
                self.last_error = f"{type(error).__name__}: {error}"
                self.close()
                return
            self.show_error(error)

        worker.run_job(self, fn, done, failed)
        return True

    def show_error(self, error: Exception) -> None:
        self.last_error = f"{type(error).__name__}: {error}"
        self.refresh()
        QMessageBox.warning(self, "vsw", str(error))

    def closeEvent(self, event):
        if self.busy:
            # Never block the GUI thread or exit under a running worker: finish the step, then close.
            self.closing = True
            self.statusBar().showMessage("finishing the current step, then closing…")
            event.ignore()
            return
        worker.wait_all()
        self.viewer.close()
        event.accept()
