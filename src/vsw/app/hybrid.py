"""The app window in the original FVD sim layout: Controls (tabs), Properties and Console docks around the
3D view, with a toolbar that always shows the next action."""
import traceback
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QSettings, Qt, QTimer, Signal
from pathlib import Path

from PySide6.QtGui import QAction, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QDockWidget, QLabel, QMainWindow, QProgressBar, QTabWidget, QToolBar,
                               QVBoxLayout, QWidget)

from vsw.app import worker
from vsw.app.banner import Banner
from vsw.app.console import ConsoleDock
from vsw.app.session import HINTS, Action, Session

TOOLBAR = [(Action.OPEN, "Open", "Ctrl+O"), (Action.FIND_CENTRELINES, "Find centrelines", None),
           (Action.PICK_ANEURYSM, "Pick aneurysm", None), (Action.DEPLOY, "Deploy", "Ctrl+D"),
           (Action.EXPORT, "Export", "Ctrl+E")]
TABS = ["Vessel", "Stent", "Display", "Results", "Simulation"]
# where each step of the toolbar is adjusted; the window shows it when the step is clicked or comes next
STEP_TAB = {Action.OPEN: "Vessel", Action.FIND_CENTRELINES: "Vessel", Action.PICK_ANEURYSM: "Vessel",
            Action.PLAN: "Stent", Action.DEPLOY: "Stent", Action.EXPORT: "Results", Action.DONE: "Results"}
WORKFLOW_TABS = {"Vessel", "Stent", "Results"}   # browsing Display or Simulation is never interrupted
EMPTY_HINT = "Drop a vessel file here or press Ctrl+O"
MESH_SUFFIXES = {".vtp", ".stl", ".obj", ".vtk"}


class _Bridge(QObject):
    """Session listeners may run on the worker thread; this hands their messages to the GUI thread."""
    message = Signal(str)


class HybridWindow(QMainWindow):
    def __init__(self, session: Session, viewer, settings: QSettings | None = None):
        super().__init__()
        self.session, self.viewer = session, viewer
        self.settings = settings or QSettings("vsw", "vsw-app")
        self.busy = self.closing = False
        self.last_error: str | None = None
        self.action_handlers: dict[Action, Callable[[], None]] = {}
        self._last_next: Action | None = None
        self.setWindowTitle("vsw — virtual flow-diverter deployment")
        self.setCentralWidget(viewer.widget())

        bar = QToolBar("Workflow")
        bar.setObjectName("workflow")
        self.addToolBar(bar)
        self.actions: dict[Action, QAction] = {}
        for action, text, key in TOOLBAR:
            qa = QAction(text, self)
            if key:
                qa.setShortcut(QKeySequence(key))
            qa.triggered.connect(lambda _=False, a=action: self.run_action(a))
            bar.addAction(qa)
            self.actions[action] = qa
        bar.addSeparator()
        self.next_label = QLabel("")
        self.busy_label = QLabel("")
        bar.addWidget(self.next_label)
        bar.addSeparator()
        bar.addWidget(self.busy_label)
        self.progress = QProgressBar()       # moving while a job runs: it has no fixed end
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(140)
        self.progress.setTextVisible(False)
        self._progress_action = bar.addWidget(self.progress)   # a toolbar shows/hides its widgets via the action
        self._progress_action.setVisible(False)
        self._job_timer = QTimer(self)
        self._job_timer.timeout.connect(self._job_tick)
        self._job_label, self._job_seconds = "", 0

        self.banner = Banner()
        self.tabs = QTabWidget()
        self.tab_for: dict[str, QWidget] = {}
        for title in TABS:
            self.set_tab(title, QWidget())
        controls = QWidget()
        col = QVBoxLayout(controls)
        col.setContentsMargins(4, 4, 4, 4)
        col.addWidget(self.banner)
        col.addWidget(self.tabs, 1)
        self.controls_dock = self._dock("Controls", "controls", controls, Qt.LeftDockWidgetArea)
        self.properties_dock = self._dock("Properties", "properties", QLabel("—"), Qt.RightDockWidgetArea)
        self.console_dock = ConsoleDock(self)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.console_dock)

        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction(self.actions[Action.OPEN])
        file_menu.addSeparator()
        quit_action = file_menu.addAction("Quit")
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.triggered.connect(self.close)
        view_menu = self.menuBar().addMenu("View")
        for dock in (self.controls_dock, self.properties_dock, self.console_dock):
            view_menu.addAction(dock.toggleViewAction())
        view_menu.addSeparator()
        self.dark_action = QAction("Dark mode", self, checkable=True)
        self.dark_action.toggled.connect(self.set_dark)
        view_menu.addAction(self.dark_action)
        help_menu = self.menuBar().addMenu("Help")
        help_menu.addAction("Keyboard shortcuts").triggered.connect(self._log_shortcuts)

        self._bridge = _Bridge(self)
        self._bridge.message.connect(self.console_dock.log)
        session.add_listener(self._bridge.message.emit)

        from vsw.app.tabs.vessel import VesselTab
        self.vessel_tab = VesselTab(self)
        self.set_tab("Vessel", self.vessel_tab)
        self.action_handlers[Action.OPEN] = self.vessel_tab.load.choose_file
        self.action_handlers[Action.FIND_CENTRELINES] = self.vessel_tab.ends.find_centrelines
        self.action_handlers[Action.PICK_ANEURYSM] = self.vessel_tab.aneurysm.start_pick
        from vsw.app.tabs.stent import StentTab
        self.stent_tab = StentTab(self)
        self.set_tab("Stent", self.stent_tab)
        self.action_handlers[Action.DEPLOY] = self.stent_tab.deploy.deploy
        from vsw.app.tabs.display import DisplayTab
        self.display_tab = DisplayTab(self)
        self.set_tab("Display", self.display_tab)
        from vsw.app.tabs.results import ResultsTab
        from vsw.app.tabs.simulation import SimulationTab
        self.results_tab = ResultsTab(self)
        self.set_tab("Results", self.results_tab)
        self.action_handlers[Action.EXPORT] = lambda: self.results_tab.export(
            Path(self.results_tab.export_group.folder.text()))
        self.simulation_tab = SimulationTab()
        self.set_tab("Simulation", self.simulation_tab)
        from vsw.app.properties import PropertiesView
        self.properties = PropertiesView(session)
        self.set_properties(self.properties)

        self.setAcceptDrops(True)
        # QVTKRenderWindowInteractor hands every key to VTK and never ignores it: catch ours first.
        self.viewer.widget().installEventFilter(self)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.cancel_pick)
        self.viewer.show_overlay(EMPTY_HINT)

        dark = str(self.settings.value("dark", "true")).lower() in ("true", "1")
        self.dark_action.setChecked(dark)
        self.set_dark(dark)

        self.resize(1500, 900)
        if self.settings.value("geometry") is not None:
            self.restoreGeometry(self.settings.value("geometry"))
        if self.settings.value("state") is not None:
            self.restoreState(self.settings.value("state"))
        self.refresh()

    # --- layout helpers ------------------------------------------------------------------------------
    def _dock(self, title: str, name: str, widget: QWidget, area) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(name)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def set_tab(self, title: str, widget: QWidget) -> None:
        """Install (or replace) the widget for one of the fixed tabs."""
        index = TABS.index(title)
        if title in self.tab_for:
            self.tabs.removeTab(index)
            self.tab_for[title].deleteLater()
        self.tabs.insertTab(index, widget, title)
        self.tab_for[title] = widget

    def set_dark(self, dark: bool) -> None:
        from vsw.app.theme import apply_theme
        apply_theme(dark)
        self.viewer.set_dark(dark)
        self.banner.set_dark(dark)
        self.console_dock.set_dark(dark)
        self.settings.setValue("dark", "true" if dark else "false")

    def set_properties(self, widget: QWidget) -> None:
        self.properties_dock.setWidget(widget)

    def _log_shortcuts(self):
        self.console_dock.log("Shortcuts: Ctrl+O open · Ctrl+D deploy · Ctrl+E export · Esc cancel picking · "
                              "F frame the stent (or the vessel) · Ctrl+Q quit")

    # --- picking and drag-and-drop ------------------------------------------------------------------
    def begin_pick(self, callback, hint: str) -> None:
        self.viewer.enable_surface_pick(callback)
        self.viewer.show_overlay(hint)

    def cancel_pick(self) -> None:
        self.viewer.disable_pick()
        self.viewer.show_overlay(None if self.session.surface is not None else EMPTY_HINT)

    def handle_drop(self, paths: list[Path]) -> None:
        paths = [Path(p) for p in paths]
        if len(paths) != 1 or paths[0].suffix.lower() not in MESH_SUFFIXES:
            what = "one file at a time" if len(paths) > 1 else f"{paths[0].name if paths else 'that'}"
            self.banner.show_message(f"Drop one .vtp, .stl, .obj or .vtk file ({what} cannot be opened).", "warning")
            return
        self.vessel_tab.load.open_path(paths[0])

    def eventFilter(self, obj, event):
        if obj is self.viewer.widget() and event.type() == QEvent.KeyPress and self._handle_key(event):
            return True
        return super().eventFilter(obj, event)

    def _handle_key(self, event) -> bool:
        if event.key() == Qt.Key_Escape:
            self.cancel_pick()
            return True
        if event.key() == Qt.Key_F and not event.modifiers():
            self.viewer.frame("stent" if self.session.deployment is not None else "vessel")
            return True
        return False

    def keyPressEvent(self, event):
        if self._handle_key(event):   # also reached when a child widget has focus and ignores the key
            return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.handle_drop([Path(u.toLocalFile()) for u in event.mimeData().urls()])

    # --- guidance -----------------------------------------------------------------------------------
    def show_step_tab(self, action: Action) -> None:
        tab = self.tab_for.get(STEP_TAB.get(action, ""))
        if tab is not None:
            self.tabs.setCurrentWidget(tab)

    def run_action(self, action: Action) -> None:
        self.show_step_tab(action)    # even a blocked step: its tab shows why
        handler = self.action_handlers.get(action)
        if handler is not None and self.actions[action].isEnabled():
            handler()

    def refresh(self) -> None:
        s = self.session
        nxt = s.next_action()
        for action, qa in self.actions.items():
            reason = s.blocked_reason(action)
            qa.setEnabled(reason is None and not self.busy)
            qa.setToolTip(reason or qa.text())
            font = QFont(qa.font())
            font.setBold(action == nxt)
            qa.setFont(font)
            qa.setProperty("next", action == nxt)
        self.next_label.setText(HINTS[nxt])
        self.busy_label.setText("working…" if self.busy else "")
        if nxt != self._last_next:
            self._last_next = nxt
            current = self.tabs.tabText(self.tabs.currentIndex())
            replay_pending = getattr(getattr(getattr(self, "stent_tab", None), "deploy", None), "_to_results", False)
            if current in WORKFLOW_TABS and not replay_pending:   # after a deploy, Results follows the replay
                self.show_step_tab(nxt)
        for widget in list(self.tab_for.values()) + [self.properties_dock.widget()]:
            if hasattr(widget, "refresh"):
                widget.refresh()

    # --- jobs and errors ----------------------------------------------------------------------------
    def report_error(self, error: Exception) -> None:
        self.last_error = f"{type(error).__name__}: {error}"
        details = "".join(traceback.format_exception(error)) if error.__traceback__ else None
        self.banner.show_message(str(error), "error")
        self.console_dock.log(self.last_error, "error", details)
        self.refresh()

    def _job_notice(self) -> str:
        return f"{self._job_label}… {self._job_seconds} s · the 3D view is paused while this runs"

    def _job_tick(self) -> None:
        self._job_seconds += 1
        if self.banner.level == "info":
            self.banner.show_message(self._job_notice(), "info")

    def _end_job(self) -> None:
        self._job_timer.stop()
        self._progress_action.setVisible(False)
        if QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        if self.banner.level == "info":
            self.banner.clear()

    def start_job(self, fn: Callable, on_done: Callable, label: str = "Working") -> bool:
        """Run `fn` on a worker thread; False (and nothing started) while another job runs. While it runs the
        banner says what is running and for how long, the toolbar shows a moving bar and the cursor is busy:
        the 3D view is paused (VTK is not thread-safe), which otherwise looked like a frozen window."""
        if self.busy:
            return False
        self.viewer.disable_pick()   # a pick armed earlier must not change the session mid-job
        self.viewer.pause(True)      # VTK is not thread-safe: no drawing while the worker uses it
        self.busy, self.last_error = True, None
        self._job_label, self._job_seconds = label, 0
        self.banner.show_message(self._job_notice(), "info")
        self._progress_action.setVisible(True)
        QApplication.setOverrideCursor(Qt.BusyCursor)
        self._job_timer.start(1000)
        self.refresh()

        def done(result):
            self.busy = False
            self._end_job()
            self.viewer.pause(False)
            try:
                on_done(result)
            except Exception as e:   # a display error must not go unseen
                self.report_error(e)
            finally:
                self.refresh()
                if self.closing:
                    self.close()

        def failed(error):
            self.busy = False
            self._end_job()
            self.viewer.pause(False)
            self.report_error(error)
            if self.closing:
                self.close()

        worker.run_job(self, fn, done, failed)
        return True

    def closeEvent(self, event):
        if self.busy:
            # Never block the GUI thread or exit under a running worker: finish the step, then close.
            self.closing = True
            self.busy_label.setText("finishing the current step, then closing…")
            event.ignore()
            return
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state", self.saveState())
        self.settings.sync()
        worker.wait_all()
        self.viewer.close()
        event.accept()
