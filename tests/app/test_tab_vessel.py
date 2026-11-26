import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from shapes import side_aneurysm, straight_tube
from vsw.app.session import Action


def test_reasons_shown_until_ready(qtbot, hybrid, tmp_path):
    w, _ = hybrid
    assert w.vessel_tab.aneurysm.reason_label.text() == "Load a vessel first"
    assert not w.vessel_tab.aneurysm.body.isEnabled() and w.vessel_tab.load.body.isEnabled()
    p = tmp_path / "t.vtp"
    straight_tube().save(p)
    w.vessel_tab.load.open_path(p)
    qtbot.waitUntil(lambda: not w.busy, timeout=10000)
    assert w.vessel_tab.aneurysm.reason_label.text() == "Find the centrelines first"
    assert w.vessel_tab.ends.row_count() == 2


def test_empty_view_explains_itself(qtbot, hybrid):
    w, fv = hybrid
    assert ("show_overlay", ("Drop a vessel file here or press Ctrl+O",)) in fv.calls


def test_drop_accepts_one_mesh_only(qtbot, hybrid, tmp_path):
    w, _ = hybrid
    junk = tmp_path / "notes.txt"
    junk.write_text("x")
    w.handle_drop([junk])
    assert ".vtp" in w.banner.text() and w.session.surface is None
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    w.handle_drop([src, src])
    assert "one" in w.banner.text() and w.session.surface is None
    w.handle_drop([src])
    qtbot.waitUntil(lambda: w.session.surface is not None and not w.busy, timeout=20000)


def test_metres_file_explained_in_banner_then_fixed(qtbot, hybrid, tmp_path):
    w, _ = hybrid
    p = tmp_path / "m.vtp"
    straight_tube().scale(0.001).save(p)
    w.vessel_tab.load.open_path(p)
    qtbot.waitUntil(lambda: not w.busy, timeout=10000)
    assert "--scale 1000" in w.banner.text() and w.session.surface is None
    w.vessel_tab.load.set_scale(1000)
    w.vessel_tab.load.open_path(p)
    qtbot.waitUntil(lambda: w.session.surface is not None and not w.busy, timeout=10000)


@pytest.mark.vmtk
def test_find_centrelines_via_toolbar_highlight(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    assert any(c[0] == "show_centrelines" for c in fv.calls)
    assert w.actions[Action.DEPLOY].font().bold()             # a default plan: the aneurysm is optional
    assert any(c[0] == "show_plan" and c[1][0] is not None for c in fv.calls)


@pytest.mark.vmtk
def test_esc_cancels_picking(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    w.run_action(Action.PICK_ANEURYSM)
    assert fv.pick_callback is not None
    assert ("show_overlay", ("Click the aneurysm wall · Esc to cancel",)) in fv.calls
    QTest.keyClick(w, Qt.Key_Escape)
    assert fv.pick_callback is None and fv.calls[-1] == ("show_overlay", (None,))


@pytest.mark.vmtk
def test_new_inlet_after_deploy_announces_clearing(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    w.vessel_tab.aneurysm.pick(np.array([0, 7.0, 0]))
    w.start_job(w.session.deploy, lambda r: None)
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    n = len(fv.calls)
    w.vessel_tab.ends.find_centrelines()
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is None and w.session.vessel is not None,
                    timeout=60000)
    qtbot.waitUntil(lambda: any(l.split("  ", 1)[1].startswith("Cleared") for l in w.console_dock.lines()), timeout=2000)
    assert any(c[0] == "show_plan" and c[1][0] is not None and c[1][0].aneurysm_point is None for c in fv.calls[n:])


@pytest.mark.vmtk
def test_choosing_another_inlet_clears_later_results(qtbot, prepared_hybrid):
    # review: the 3D label moved to the new inlet but the old centrelines, plan and deployment stayed
    w, fv = prepared_hybrid
    w.vessel_tab.aneurysm.pick(np.array([0, 7.0, 0]))
    w.start_job(w.session.deploy, lambda r: None)
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    other = 1 - w.session.inlet
    w.vessel_tab.ends.table.selectRow(other)
    assert w.session.next_action() == Action.FIND_CENTRELINES and w.session.deployment is None
    assert any("because the inlet changed" in l for l in w.console_dock.lines())
    assert ("show_plan", (None,)) in fv.calls and ("show_centrelines", (None,)) in fv.calls
