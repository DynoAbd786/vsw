import time

import pytest
from PySide6.QtCore import QSettings, QThreadPool
from PySide6.QtWidgets import QMessageBox

from fake_viewer import FakeViewer
from vsw.app.session import HINTS, Action, Session


def make(qtbot, tmp_path, show=False):
    from vsw.app.hybrid import HybridWindow
    w = HybridWindow(Session(), FakeViewer(), settings=QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    qtbot.addWidget(w)
    if show:
        w.show()
    return w


@pytest.fixture(autouse=True)
def no_dialogs(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a modal dialog was opened")
    for name in ("warning", "critical", "information", "about", "question"):
        monkeypatch.setattr(QMessageBox, name, boom)


def test_layout_matches_the_original(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    assert [w.tabs.tabText(i) for i in range(w.tabs.count())] == ["Vessel", "Stent", "Display", "Results", "Simulation"]
    assert {d.objectName() for d in (w.controls_dock, w.properties_dock, w.console_dock)} == {"controls", "properties", "console"}
    assert set(w.actions) == {Action.OPEN, Action.FIND_CENTRELINES, Action.PICK_ANEURYSM, Action.DEPLOY, Action.EXPORT}
    assert w.actions[Action.OPEN].shortcut().toString() == "Ctrl+O"
    assert w.actions[Action.DEPLOY].shortcut().toString() == "Ctrl+D"
    assert w.actions[Action.EXPORT].shortcut().toString() == "Ctrl+E"


def test_next_action_highlighted_and_blocked_reasons(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    assert w.actions[Action.OPEN].font().bold() and not w.actions[Action.DEPLOY].font().bold()
    assert w.next_label.text() == HINTS[Action.OPEN]
    assert not w.actions[Action.DEPLOY].isEnabled()
    assert w.actions[Action.DEPLOY].toolTip() == "Load a vessel first"


def test_errors_never_open_a_dialog(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    w.start_job(lambda: 1 / 0, lambda r: None)
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)
    assert "division" in w.banner.text() and "division" in w.console_dock.lines()[-1]


def test_session_messages_reach_the_console_from_a_worker(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    w.start_job(lambda: w.session._emit("hello from the worker"), lambda r: None)
    qtbot.waitUntil(lambda: any("hello from the worker" in l for l in w.console_dock.lines()), timeout=5000)


def test_docks_and_geometry_are_restored(qtbot, tmp_path):
    w = make(qtbot, tmp_path, show=True)
    w.console_dock.close()
    w.close()
    w2 = make(qtbot, tmp_path, show=True)
    assert not w2.console_dock.isVisible()
    w2.console_dock.toggleViewAction().trigger()
    assert w2.console_dock.isVisible()


def test_second_click_while_busy_is_ignored(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    started = []
    assert w.start_job(lambda: time.sleep(0.5) or 1, lambda r: None)
    assert not w.start_job(lambda: started.append(1), lambda r: None)
    assert w.busy and w.busy_label.text()
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)
    assert started == []


def test_close_during_a_job_finishes_it_then_closes(qtbot, tmp_path):
    w = make(qtbot, tmp_path, show=True)
    done = []
    w.start_job(lambda: time.sleep(1.0) or 1, lambda r: done.append(r))
    t = time.time()
    w.close()
    assert time.time() - t < 0.5 and w.isVisible()
    qtbot.waitUntil(lambda: not w.isVisible(), timeout=5000)
    assert done == [1] and QThreadPool.globalInstance().activeThreadCount() == 0


def test_3d_view_paused_while_a_job_runs(qtbot, tmp_path):
    # VTK is not thread-safe: drawing on the GUI thread while the worker builds meshes deadlocked (0065)
    w = make(qtbot, tmp_path)
    w.start_job(lambda: time.sleep(0.3) or 1, lambda r: None)
    assert w.viewer.calls[-1] == ("pause", (True,)) or ("pause", (True,)) in w.viewer.calls
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)
    pauses = [c for c in w.viewer.calls if c[0] == "pause"]
    assert pauses[-1] == ("pause", (False,))


def _tab(w):
    return w.tabs.tabText(w.tabs.currentIndex())


def _load(qtbot, w, tmp_path):
    from shapes import side_aneurysm
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    w.vessel_tab.load.open_path(src)
    qtbot.waitUntil(lambda: w.session.next_action() == Action.FIND_CENTRELINES and not w.busy, timeout=20000)


def test_toolbar_step_shows_its_tab(qtbot, tmp_path):
    # the process at the top and the tab where it is adjusted go together
    w = make(qtbot, tmp_path)
    w.action_handlers[Action.OPEN] = lambda: None            # no file dialog in a test
    for action, tab in [(Action.DEPLOY, "Stent"), (Action.EXPORT, "Results"), (Action.OPEN, "Vessel"),
                        (Action.FIND_CENTRELINES, "Vessel"), (Action.PICK_ANEURYSM, "Vessel")]:
        w.tabs.setCurrentWidget(w.display_tab)
        w.run_action(action)                                  # blocked steps still show where they are done
        assert _tab(w) == tab, action


def test_tab_follows_the_next_step(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    w.tabs.setCurrentWidget(w.results_tab)
    _load(qtbot, w, tmp_path)                                 # next: find the centrelines
    assert _tab(w) == "Vessel"


def test_tab_left_alone_while_browsing_display(qtbot, tmp_path):
    w = make(qtbot, tmp_path)
    w.tabs.setCurrentWidget(w.display_tab)
    _load(qtbot, w, tmp_path)
    assert _tab(w) == "Display"


def test_a_running_job_says_what_it_is_doing(qtbot, tmp_path):
    # the 3D view pauses during a job (VTK is not thread-safe), which looked like a freeze
    w = make(qtbot, tmp_path, show=True)
    finished = []
    w.start_job(lambda: time.sleep(1.3), lambda r: finished.append(1), label="Deploying the stent")
    assert w.banner.level == "info" and w.banner.text().startswith("Deploying the stent…")
    assert "3D view is paused" in w.banner.text()
    qtbot.waitUntil(w.progress.isVisible, timeout=1000)                    # shown on the next layout pass
    assert w.progress.maximum() == 0                                        # moving, no fixed end
    qtbot.waitUntil(lambda: " 1 s" in w.banner.text(), timeout=3000)       # the seconds count up
    qtbot.waitUntil(lambda: finished == [1], timeout=5000)
    qtbot.waitUntil(lambda: not w.progress.isVisible(), timeout=1000)
    assert w.banner.level != "info"


def test_jobs_are_named(qtbot, tmp_path):
    w = make(qtbot, tmp_path, show=True)
    names = []
    real = w.start_job
    w.start_job = lambda fn, done, label="Working": names.append(label) or real(fn, done, label=label)
    w.vessel_tab.load.open_path(tmp_path / "missing.vtp")
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)
    assert names == ["Loading the vessel"]
