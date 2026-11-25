import time

from PySide6.QtCore import QThreadPool

from fake_viewer import FakeViewer
from vsw.app.session import Session, Step
from vsw.app.window import MainWindow


def _window(qtbot):
    w = MainWindow(Session(), FakeViewer())
    qtbot.addWidget(w)
    return w


def test_steps_unlock_in_order(qtbot):
    w = _window(qtbot)
    assert w.step_enabled(Step.LOAD) and not w.step_enabled(Step.ENDS)


def test_second_click_while_busy_is_ignored(qtbot):
    w = _window(qtbot)
    started = []
    assert w.start_job(lambda: time.sleep(0.5) or 1, lambda r: None)
    assert not w.start_job(lambda: started.append(1), lambda r: None)
    assert w.busy
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)
    assert started == []


def test_job_error_is_shown_and_cleared(qtbot, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    w = _window(qtbot)
    w.start_job(lambda: 1 / 0, lambda r: None)
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)
    assert "division" in w.last_error


def test_close_waits_for_running_job(qtbot):
    w = _window(qtbot)
    done = []
    w.start_job(lambda: time.sleep(0.5) or 1, lambda r: done.append(r))
    w.close()                                  # must block until the worker thread has finished
    assert not w.busy and QThreadPool.globalInstance().activeThreadCount() == 0
    qtbot.waitUntil(lambda: done == [1], timeout=2000)
