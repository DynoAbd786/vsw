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
