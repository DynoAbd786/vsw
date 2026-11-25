import pytest

from shapes import straight_tube

pytestmark = pytest.mark.gui


def test_real_viewer_draws_a_vessel(qtbot):
    from vsw.app.viewer import Viewer
    v = Viewer()
    qtbot.addWidget(v.widget())
    v.widget().show()
    v.show_vessel(straight_tube())
    qtbot.wait(300)
    assert v.widget().isVisible() and "vessel" in v.layers()
    v.close()
