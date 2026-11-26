import numpy as np
import pytest

from vsw.app.session import Action

pytestmark = pytest.mark.vmtk


def _pick(w):
    w.vessel_tab.aneurysm.pick(np.array([0, 7.0, 0]))


def test_pick_plans_and_moves_to_the_stent_tab(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _pick(w)
    assert w.tabs.currentWidget() is w.stent_tab
    assert w.actions[Action.DEPLOY].isEnabled() and w.actions[Action.DEPLOY].font().bold()
    assert any(c[0] == "show_plan" and c[1][0] is not None for c in fv.calls)


def test_device_line_shows_the_stent_parameters(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    _pick(w)
    line = w.stent_tab.device.params_label.text()
    assert "48 wires × 30 µm" in line and "70°" in line and "8%" in line


def test_blocked_plan_goes_to_banner_and_reason(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    _pick(w)
    suggested = w.session.placement.s_end
    w.stent_tab.placement.set_far_end(2.0)                # the braid would run past the vessel start
    assert "vessel start" in w.banner.text() and "vessel start" in w.stent_tab.deploy.reason_label.text()
    assert not w.actions[Action.DEPLOY].isEnabled()
    w.stent_tab.placement.set_far_end(suggested)          # back where the suggestion put it (device kept)
    assert w.banner.text() == "" and w.actions[Action.DEPLOY].isEnabled()


def test_manual_device_and_back_to_auto(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    _pick(w)
    w.stent_tab.device.set_device(4.5, 14)
    assert (w.session.placement.device.diameter, w.session.placement.device.length) == (4.5, 14.0)
    w.stent_tab.device.set_device(None, None)
    assert w.session.placement.device.diameter == 4.0


def test_result_is_drawn_only_after_the_replay(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _pick(w)
    w.run_action(Action.DEPLOY)
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    player = w.stent_tab.deploy.player
    assert player.n == len(w.session.deployment.expansion.frames) and player.playing
    assert "show_result" not in [c[0] for c in fv.calls] and "show_replay_frame" in [c[0] for c in fv.calls]
    assert w.tabs.currentWidget() is w.stent_tab           # stays to watch the deployment
    player.step(10_000)
    assert fv.calls[-1][0] == "show_result" and w.tabs.currentWidget() is w.results_tab
    assert w.actions[Action.EXPORT].font().bold()


def test_replay_controls_after_a_deploy(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    g = w.stent_tab.deploy
    assert not g.play_button.isEnabled() and "Deploy to watch" in g.frame_label.text()
    _pick(w)
    w.run_action(Action.DEPLOY)
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    g.play_button.click()                                   # pause the autoplay
    assert not g.player.playing and g.play_button.isEnabled()
    g.timeline.setValue(5)
    assert g.player.index == 5 and g.frame_label.text().startswith(f"Frame 6 / {g.player.n}: catheter tip at")
    wires, catheter = fv.calls[-1][1]
    assert len(wires) == 48 and catheter.shape[1] == 3
    g.forward_button.click()
    assert g.player.index == 6 and g.timeline.value() == 6
    g.speed_box.setCurrentIndex(g.speed_box.findData(4.0))
    g.speed_box.activated.emit(g.speed_box.currentIndex())
    assert g.player.speed == 4.0
    g.last_button.click()
    assert g.frame_label.text().endswith("deployed") and fv.calls[-1][0] == "show_result"


def test_a_job_pauses_the_replay(qtbot, prepared_hybrid):
    import time
    w, _ = prepared_hybrid
    _pick(w)
    w.run_action(Action.DEPLOY)
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    assert w.stent_tab.deploy.player.playing
    w.start_job(lambda: time.sleep(0.2), lambda _: None)
    assert not w.stent_tab.deploy.player.playing
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)


def test_armed_pick_is_disarmed_when_deploy_starts(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _pick(w)
    w.vessel_tab.aneurysm.start_pick()
    w.stent_tab.deploy.deploy()
    assert fv.pick_callback is None
    before = w.session.aneurysm_point.copy()
    w.vessel_tab.aneurysm.pick(np.array([0, 6.9, 0.3]))
    assert np.allclose(w.session.aneurysm_point, before)
    qtbot.waitUntil(lambda: not w.busy, timeout=90000)


def test_deploy_explains_why_it_is_disabled(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    assert w.stent_tab.deploy.body.isEnabled()            # a default plan: no aneurysm needed to deploy
    w.stent_tab.placement.set_far_end(2.0)
    assert w.stent_tab.deploy.reason_label.text().startswith("The braid would run past the vessel start")
    assert not w.stent_tab.deploy.body.isEnabled()


def test_replay_never_draws_a_stale_stent(qtbot, prepared_hybrid):
    # review: a replay still running when the plan changed drew the old stent back when it finished
    w, fv = prepared_hybrid
    _pick(w)
    w.stent_tab.deploy.deploy()
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    w.vessel_tab.aneurysm.pick(np.array([0, 6.9, 0.3]))    # mid-replay: the deployment is cleared
    n = len(fv.calls)
    w.stent_tab.deploy.player.step(10_000)
    qtbot.wait(200)
    assert not {"show_result", "show_replay_frame"} & {c[0] for c in fv.calls[n:]}
    assert w.stent_tab.deploy.player.n == 0


def test_far_end_slider_moves_the_plan_live_and_commits_on_release(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _pick(w)
    g, committed = w.stent_tab.placement, w.session.placement
    lines = len(w.console_dock.lines())
    g.slider.setSliderDown(True)
    g.slider.setValue(g.slider.value() - 20)                     # far end 2 mm upstream, still dragging
    def drawn_far_end():
        p = [c[1][0] for c in fv.calls if c[0] == "show_plan"][-1]
        return None if p is None else p.s_end
    qtbot.waitUntil(lambda: drawn_far_end() is not None and abs(drawn_far_end() - (committed.s_end - 2.0)) < 0.05,
                    timeout=2000)
    assert w.session.placement is committed and len(w.console_dock.lines()) == lines
    assert g.summary.text().startswith("From ")
    g.slider.setSliderDown(False)
    g.slider.sliderReleased.emit()
    assert w.session.placement is not committed
    assert w.session.placement.s_end == pytest.approx(committed.s_end - 2.0, abs=0.05)


def test_dragging_off_the_vessel_explains_live(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    _pick(w)
    g = w.stent_tab.placement
    g.slider.setSliderDown(True)
    g.slider.setValue(20)                                        # far end at 2 mm: the braid runs past the start
    qtbot.waitUntil(lambda: "vessel start" in g.summary.text(), timeout=2000)
    assert w.banner.text() == "" and w.session.plan_error is None


def test_set_far_end_by_click(qtbot, prepared_hybrid):
    w, fv = prepared_hybrid
    g = w.stent_tab.placement
    g.set_far_end_button.click()
    assert fv.pick_callback is not None
    fv.pick_callback(np.array([2.0, 0.0, 6.0]))                  # on the wall, 24 mm along the path
    p = w.session.placement
    assert p.s_end == pytest.approx(p.path.project(np.array([2.0, 0.0, 6.0]))[0], abs=0.05)
    assert fv.pick_callback is None


def test_warning_shows_amber_and_deploy_enabled(qtbot, hybrid, tmp_path):
    from shapes import side_aneurysm_tapered
    w, _ = hybrid
    src = tmp_path / "tapered.vtp"
    side_aneurysm_tapered().save(src)
    w.vessel_tab.load.open_path(src)
    qtbot.waitUntil(lambda: w.session.surface is not None and not w.busy, timeout=10000)
    w.vessel_tab.ends.choose_inlet_near(np.array([0, 0, -18.0]))
    w.vessel_tab.ends.find_centrelines()
    qtbot.waitUntil(lambda: w.session.vessel is not None and not w.busy, timeout=60000)
    _pick(w)
    assert "taper" in {x.code for x in w.session.placement.warnings}
    assert w.banner.level == "warning" and "narrows" in w.banner.text()
    assert w.actions[Action.DEPLOY].isEnabled()


def test_redeploy_clears_the_old_replay_and_dragging_pauses_it(qtbot, prepared_hybrid):
    w, _ = prepared_hybrid
    _pick(w)
    w.run_action(Action.DEPLOY)
    qtbot.waitUntil(lambda: not w.busy and w.session.deployment is not None, timeout=90000)
    player = w.stent_tab.deploy.player
    assert player.playing
    w.stent_tab.placement.slider.sliderPressed.emit()      # grabbing Position: the replay would fight the preview
    assert not player.playing
    w.stent_tab.deploy.deploy()                            # deploy again: the old replay must not be held
    assert player.n == 0 and player.dep is None
    qtbot.waitUntil(lambda: not w.busy, timeout=90000)


def test_from_inlet_to_outlet_menus_choose_the_path(qtbot, hybrid, tmp_path):
    from shapes import h_vessel
    w, _ = hybrid
    src = tmp_path / "h.vtp"
    h_vessel().save(src)
    w.vessel_tab.load.open_path(src)
    qtbot.waitUntil(lambda: w.session.surface is not None and not w.busy, timeout=10000)
    ends = w.session.ends
    for k, e in enumerate(ends):
        w.vessel_tab.ends.role_box(k).setCurrentText("Inlet" if e.centre[2] < 0 else "Outlet")
    w.vessel_tab.ends.find_centrelines()
    qtbot.waitUntil(lambda: w.session.vessel is not None and not w.busy, timeout=60000)
    g = w.stent_tab.placement
    inlets = [g.inlet_box.itemData(k) for k in range(g.inlet_box.count())]
    assert sorted(inlets) == sorted(k for k, e in enumerate(ends) if e.centre[2] < 0)
    g.inlet_box.setCurrentIndex(1)
    g.inlet_box.activated.emit(1)
    g.outlet_box.setCurrentIndex(0)
    g.outlet_box.activated.emit(0)
    v, p = w.session.vessel, w.session.placement
    assert (v.path_inlet[p.path_index], v.path_outlet[p.path_index]) == (g.inlet_box.itemData(1),
                                                                        g.outlet_box.itemData(0))



def test_new_centrelines_reset_the_plan_controls(qtbot, prepared_hybrid):
    # review I2: the tab's far end and device survived new centrelines and were applied to the new paths
    w, _ = prepared_hybrid
    st = w.stent_tab
    st.placement.set_far_end(30.0)
    st.device.set_device(4.5, 14)
    w.vessel_tab.ends.find_centrelines()
    qtbot.waitUntil(lambda: not w.busy and w.session.vessel is not None, timeout=60000)
    assert st.far_end is None and st.device_choice == (None, None)
    assert st.device.diameter_box.currentIndex() == 0 and st.device.length_box.currentIndex() == 0


def test_suggestion_fills_the_device_controls(qtbot, prepared_hybrid):
    # review I3: after Suggest the combos said Auto, so the first nudge re-sized the device
    w, _ = prepared_hybrid
    _pick(w)
    p = w.session.placement
    st = w.stent_tab
    assert st.device_choice == (p.device.diameter, p.device.length)
    assert st.device.diameter_box.currentData() == p.device.diameter
    st.placement.set_far_end(p.s_end + 0.5)
    assert (w.session.placement.device.diameter, w.session.placement.device.length) == (p.device.diameter,
                                                                                        p.device.length)
