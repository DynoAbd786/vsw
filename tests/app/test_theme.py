from PySide6.QtCore import QSettings
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from fake_viewer import FakeViewer
from vsw.app.session import Session


def _make(qtbot, path):
    from vsw.app.hybrid import HybridWindow
    w = HybridWindow(Session(), FakeViewer(), settings=QSettings(str(path), QSettings.IniFormat))
    qtbot.addWidget(w)
    return w


def _lightness():
    return QApplication.instance().palette().color(QPalette.Window).lightness()


def test_dark_by_default_and_toggle_is_remembered(qtbot, tmp_path):
    w = _make(qtbot, tmp_path / "s.ini")
    assert w.dark_action.isChecked() and _lightness() < 80
    assert ("set_dark", (True,)) in w.viewer.calls
    w.dark_action.trigger()
    assert not w.dark_action.isChecked() and _lightness() > 180
    assert w.viewer.calls[-1] == ("set_dark", (False,)) or ("set_dark", (False,)) in w.viewer.calls
    w.close()
    w2 = _make(qtbot, tmp_path / "s.ini")
    assert not w2.dark_action.isChecked() and _lightness() > 180
    w2.dark_action.trigger()                               # leave the app dark for the other tests
