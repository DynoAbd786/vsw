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
def test_changing_an_end_role_clears_later_results(qtbot, prepared_hybrid):
    # review: the 3D label moved to the new inlet but the old centrelines, plan and deployment stayed
    w, fv = prepared_hybrid
    w.vessel_tab.aneurysm.pick(np.array([0, 7.0, 0]))
    w.start_job(w.session.deploy, lambda r: None)
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    other = 1 - w.session.inlet
    w.vessel_tab.ends.role_box(other).setCurrentText("Inlet")
    assert w.session.end_roles[other] == "inlet"
    assert w.session.next_action() == Action.FIND_CENTRELINES and w.session.deployment is None
    assert any("because the end labels changed" in l for l in w.console_dock.lines())
    assert ("show_plan", (None,)) in fv.calls and ("show_centrelines", (None,)) in fv.calls



def test_role_combo_changes_roles_and_blocks_without_inlet(qtbot, hybrid, tmp_path):
    w, _ = hybrid
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    w.vessel_tab.load.open_path(src)
    qtbot.waitUntil(lambda: w.session.surface is not None and not w.busy, timeout=10000)
    g = w.vessel_tab.ends
    assert sorted(g.role_box(k).currentText() for k in range(2)) == ["Inlet", "Outlet"]
    inlet = w.session.end_roles.index("inlet")
    g.role_box(inlet).setCurrentText("Outlet")
    assert w.session.end_roles == ["outlet", "outlet"]
    assert not w.actions[Action.FIND_CENTRELINES].isEnabled()
    assert g.reason_label.text() == "Label at least one inlet and one outlet"


@pytest.mark.vmtk
def test_suggest_a_stent_button_fills_controls(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    a = w.vessel_tab.aneurysm
    assert not a.suggest_stent_button.isEnabled()                # nothing to suggest for yet
    a.pick(np.array([0, 7.0, 0]))
    suggested = w.session.placement
    w.stent_tab.placement.set_far_end(suggested.s_end + 4.0)    # the user moves it away
    assert w.session.placement.s_end != pytest.approx(suggested.s_end)
    a.suggest_stent_button.click()
    p = w.session.placement
    assert p.s_end == pytest.approx(suggested.s_end) and p.neck_span is not None
    assert w.stent_tab.placement.slider.value() == round(p.s_end * 10)



def test_roles_stay_editable_without_an_inlet(qtbot, hybrid, tmp_path):
    # review C1: labelling every end Outlet disabled the role combos with the rest of the group
    w, _ = hybrid
    src = tmp_path / "side.vtp"
    side_aneurysm().save(src)
    w.vessel_tab.load.open_path(src)
    qtbot.waitUntil(lambda: w.session.surface is not None and not w.busy, timeout=10000)
    g = w.vessel_tab.ends
    g.role_box(w.session.end_roles.index("inlet")).setCurrentText("Outlet")
    assert not w.actions[Action.FIND_CENTRELINES].isEnabled()
    assert all(g.role_box(k).isEnabled() for k in range(g.row_count()))
    g.role_box(0).setCurrentText("Inlet")
    assert w.actions[Action.FIND_CENTRELINES].isEnabled()


def test_closed_surface_takes_several_inlet_seeds(qtbot, hybrid, tmp_path, monkeypatch):
    # review I7: spec goal 1, Pick inlet can be repeated for several inlets
    w, fv = hybrid
    src = tmp_path / "closed.vtp"
    pv_closed = __import__("pyvista").Sphere(radius=5.0)
    pv_closed.save(src)
    w.vessel_tab.load.open_path(src)
    qtbot.waitUntil(lambda: w.session.surface is not None and not w.busy, timeout=10000)
    g = w.vessel_tab.ends
    for point, inlet in (((0, 0, -5.0), True), ((0, 5.0, 0), True), ((0, 0, 5.0), False)):
        g._pick(inlet)
        fv.pick_callback(np.array(point))
    seen = {}
    monkeypatch.setattr(w.session, "prepare", lambda seeds=None, **k: seen.setdefault("seeds", seeds))
    g.find_centrelines()
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)
    sources, targets = seen["seeds"]
    assert len(sources) == 2 and len(targets) == 1
    assert "2 inlets" in g.seed_label.text()


@pytest.mark.vmtk
def test_setting_the_point_disarms_a_pending_pick(qtbot, prepared_hybrid):
    # Console from a real session: Suggest point set the point while "Click the aneurysm" was still armed,
    # so the next click in the view (meant to rotate) moved the aneurysm point
    w, fv = prepared_hybrid
    a = w.vessel_tab.aneurysm
    a.start_pick()
    assert fv.pick_callback is not None
    a.suggest()
    assert fv.pick_callback is None and fv.calls[-1] != ("show_overlay", ("Click the aneurysm wall · Esc to cancel",))
    assert ("show_overlay", (None,)) in fv.calls
