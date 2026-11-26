import numpy as np
import pytest

from vsw.app.session import Action


def _deploy(qtbot, w, fv):
    w.vessel_tab.aneurysm.pick(np.array([0, 7.0, 0]))
    w.stent_tab.deploy.deploy()
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    w.stent_tab.deploy.player.step(10_000)      # to the end of the replay: the deployed stent


def test_simulation_tab_is_a_placeholder(qtbot, hybrid):
    w, _ = hybrid
    assert "fluid.stl" in w.simulation_tab.text() and "Not available yet" in w.simulation_tab.text()


def test_properties_start_empty(qtbot, hybrid):
    w, _ = hybrid
    sec = w.properties.sections()
    assert set(sec) == {"Vessel", "Device", "Deployment"}
    assert all(v == "—" for rows in sec.values() for _, v in rows)


@pytest.mark.vmtk
def test_deploy_results_export(qtbot, prepared_hybrid, tmp_path):
    w, fv = prepared_hybrid
    _deploy(qtbot, w, fv)
    assert w.tabs.currentWidget() is w.results_tab
    rows = w.results_tab.rows()
    assert rows and all(ok for _, ok in rows)
    assert "%" in w.results_tab.coverage_text()
    sec = w.properties.sections()
    assert dict(sec["Deployment"])["checks"] == "all pass" and "mm" in dict(sec["Device"])["rated size"]
    w.results_tab.export(tmp_path / "runs")
    qtbot.waitUntil(lambda: w.results_tab.last_run is not None and not w.busy, timeout=90000)
    assert (w.results_tab.last_run / "fluid.stl").exists()
    assert w.session.next_action() == Action.DONE and w.next_label.text() == "Done: results exported"


@pytest.mark.vmtk
def test_new_point_after_deploy_clears_results(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _deploy(qtbot, w, fv)
    w.vessel_tab.aneurysm.pick(np.array([0, 6.9, 0.3]))
    assert w.results_tab.rows() == [] and dict(w.properties.sections()["Deployment"])["checks"] == "—"
    assert any("Cleared the deployment" in l for l in w.console_dock.lines()) or \
        any("Cleared" in l and "deployment" in l for l in w.console_dock.lines())



@pytest.mark.vmtk
def test_findings_table_kinds_and_na(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    w.stent_tab.deploy.deploy()                                  # the default plan: no aneurysm marked
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    t = w.results_tab.checks.table
    assert [t.horizontalHeaderItem(j).text() for j in range(t.columnCount())] == ["check", "kind", "result",
                                                                                  "value", "limit"]
    rows = {t.item(i, 0).text(): (t.item(i, 1).text(), t.item(i, 2).text()) for i in range(t.rowCount())}
    assert rows["no_penetration"][0] == "tool check" and rows["apposition"][0] == "finding"
    assert rows["aneurysm_opening"][1] == "n/a"



@pytest.mark.vmtk
def test_results_list_openings_and_warnings(qtbot, prepared_hybrid):
    # review I6: coverage per opening and the plan warnings only reached metrics.json
    w, fv = prepared_hybrid
    _deploy(qtbot, w, fv)
    text = w.results_tab.checks.summary.text()
    assert "Openings covered:" in text and "aneurysm" in text and "%" in text
    w.stent_tab.device.set_device(2.5, 10)                 # too small for the r=2 vessel: a diameter warning
    w.stent_tab.deploy.deploy()
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    assert "Plan warnings:" in w.results_tab.checks.summary.text()



@pytest.mark.vmtk
def test_checks_table_fits_its_rows(qtbot, prepared_hybrid):
    # the table showed a scroll bar (or, stretched, a big empty area) and pushed the summary out of view:
    # it should be exactly as tall as its rows, with the summary straight under it
    w, fv = prepared_hybrid
    w.resize(1200, 1400)
    w.show()
    w.tabs.setCurrentWidget(w.results_tab)
    _deploy(qtbot, w, fv)
    qtbot.wait(100)
    t = w.results_tab.checks.table
    rows = sum(t.rowHeight(i) for i in range(t.rowCount())) + t.horizontalHeader().height()
    assert not t.verticalScrollBar().isVisible()
    assert rows <= t.height() <= rows + 12
    summary = w.results_tab.checks.summary
    assert summary.isVisible() and summary.height() >= summary.heightForWidth(summary.width())
