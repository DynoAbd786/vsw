import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

LAYERS = ["vessel", "centrelines", "ends", "aneurysm", "plan", "stent", "gaps"]


def test_one_box_per_layer_in_sync_with_the_viewer(qtbot, hybrid):
    w, fv = hybrid
    assert list(w.display_tab.boxes) == LAYERS
    w.display_tab.boxes["vessel"].setChecked(False)
    assert fv.layer_visible("vessel") is False
    fv.set_layer_visible("centrelines", False)     # changed elsewhere: the box follows on refresh
    w.refresh()
    assert not w.display_tab.boxes["centrelines"].isChecked()


def test_opacity_and_framing(qtbot, hybrid):
    w, fv = hybrid
    w.display_tab.opacity.setValue(80)
    assert ("set_opacity", ("vessel", 0.8)) in fv.calls
    w.display_tab.frame_aneurysm.click()
    assert ("frame", ("aneurysm",)) in fv.calls


def test_f_frames_the_stent_or_the_vessel(qtbot, hybrid):
    w, fv = hybrid
    QTest.keyClick(w, Qt.Key_F)
    assert fv.calls[-1] == ("frame", ("vessel",))


@pytest.mark.vmtk
def test_hidden_layer_stays_hidden_for_new_results(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    w.display_tab.boxes["stent"].setChecked(False)
    w.vessel_tab.aneurysm.pick(np.array([0, 7.0, 0]))
    w.stent_tab.deploy.deploy()
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    w.stent_tab.deploy.player.step(10_000)
    assert fv.layer_visible("stent") is False and not w.display_tab.boxes["stent"].isChecked()
