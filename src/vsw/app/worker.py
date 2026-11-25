"""Run long steps on a worker thread; callbacks arrive on the GUI thread."""
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Job(QRunnable):
    def __init__(self, fn: Callable, signals: _Signals):
        super().__init__()
        self.fn, self.signals = fn, signals

    def run(self):
        try:
            result = self.fn()
        except Exception as e:  # handed to the GUI thread, never raised in the worker
            self.signals.failed.emit(e)
        else:
            self.signals.done.emit(result)


def run_job(parent: QObject, fn: Callable, on_done: Callable, on_error: Callable) -> None:
    # Lives on the GUI thread, so connected callbacks run there. Freed with `parent`: deleteLater after the
    # callback crashed pytest-qt when the window was closed while a job was running.
    signals = _Signals(parent)
    signals.done.connect(on_done)
    signals.failed.connect(on_error)
    QThreadPool.globalInstance().start(_Job(fn, signals))


def wait_all(timeout_ms: int = 60000) -> bool:
    return QThreadPool.globalInstance().waitForDone(timeout_ms)
