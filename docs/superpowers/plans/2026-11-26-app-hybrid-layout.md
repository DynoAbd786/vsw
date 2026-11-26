# Desktop app hybrid layout (plan 3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace `vsw-app`'s step-list window with the original app's layout — a tabbed Controls dock (Vessel, Stent, Display, Results, Simulation), a Properties dock and a Console dock around the 3D view — made intuitive by a next-action hint, disabled-with-reason controls, a non-blocking error banner and Console messages for cleared results.

**Architecture:** `Session` gains a small change/guidance API (next action, reasons, change events) so the window holds no workflow logic. A new `HybridWindow` hosts a toolbar, banner, docks and tabs; the plan-2 panels become `QGroupBox` groups inside tabs and keep their programmatic hooks. `Viewer` gains persistent layer visibility, opacity, framing and an overlay hint. The step-list `MainWindow` is removed at the end.

**Tech Stack:** PySide6 6.12, pyvistaqt 0.14, pytest-qt 4.5, the existing `vsw.app` (`Session`, `Viewer`, `worker`).

**Spec:** `docs/superpowers/specs/2026-11-26-app-hybrid-layout-design.md` (approved). Build on a new branch `feat/hybrid-layout` from `feat/desktop-app`.

## Global Constraints

- The seven design rules in the spec are requirements: one highlighted next action; nothing hidden, disabled controls show a one-line reason; **no `QMessageBox`** anywhere in `vsw.app` (errors → banner + Console); cleared results announced in the Console; self-explaining 3D view (empty-state and picking overlays); shortcuts Ctrl+O, Ctrl+D, Ctrl+E, Esc (cancel pick), F (frame stent, else vessel); never freeze (busy indicator in the toolbar, disabled buttons, deferred close).
- Docks are movable, floatable and closable; the View menu re-shows them. `QSettings("vsw", "vsw-app")` stores window geometry, dock state and the last open/export folders.
- The app follows the system theme; no custom stylesheet beyond the banner and the highlight.
- All existing rules hold: no algorithm code in `vsw.app`; long steps through `worker.run_job`; `QT_API=pyside6`; never set `QT_QPA_PLATFORM` in product code; widget tests offscreen with `FakeViewer`, real-window tests behind `VSW_GUI=1`.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Error in any step** (metres file, VMTK missing, out-of-range plan, failed deploy): banner + red Console line, no modal dialog, app usable. Test in Task 2 (monkeypatch `QMessageBox` to raise) and Task 4.
2. **Changing an earlier input after deploying** (new inlet, new aneurysm point): later results cleared, Console line names what was cleared, next-action hint goes back, stale 3D layers removed. Test in Tasks 1 and 3.
3. **A layer box unticked before new results arrive** (e.g. stent hidden, then deploy again): the new stent stays hidden; box and view agree. Test in Task 5.
4. **Dropping a non-mesh file or two files on the view:** banner says which file types are accepted; nothing loads. Test in Task 3.
5. **Closing a floated dock, then restarting the app:** docks and geometry restored from `QSettings`; View menu can re-show a closed dock. Test in Task 2.

---

### Task 1: Guidance API on `Session`

**Files:** Modify `src/vsw/app/session.py`; Test `tests/app/test_session.py`

**Interfaces — produces:**
- `class Action(enum.Enum): OPEN, FIND_CENTRELINES, PICK_ANEURYSM, PLAN, DEPLOY, EXPORT, DONE`.
- `Session.next_action(self) -> Action` — OPEN with no surface; FIND_CENTRELINES with no vessel; PICK_ANEURYSM with no point; PLAN when a point exists but no placement (plan error); DEPLOY with a placement but no deployment; EXPORT with a deployment not exported; DONE after export.
- `Session.blocked_reason(self, action: Action) -> str | None` — None when the action can run now; otherwise one line: OPEN never blocked; FIND_CENTRELINES "Load a vessel first"; PICK_ANEURYSM "Find the centrelines first"; DEPLOY "Mark the aneurysm first" or "No device fits this plan: <plan_error>"; EXPORT "Deploy first".
- `HINTS: dict[Action, str]`, exactly: OPEN "Next: open a vessel (Ctrl+O)"; FIND_CENTRELINES "Next: check the inlet, then find the centrelines"; PICK_ANEURYSM "Next: click the aneurysm (or Suggest)"; PLAN "Next: move or resize the stent until a device fits"; DEPLOY "Next: deploy the stent (Ctrl+D)"; EXPORT "Next: check the results, then export (Ctrl+E)"; DONE "Done: results exported".
- `Session.add_listener(self, fn: Callable[[str], None]) -> None` — every state change calls listeners with one human message, e.g. "Loaded side.vtp (2 open ends)", "Cleared the aneurysm point, plan and deployment because the centrelines changed". `_clear_from` builds the "Cleared …" message only for results that existed.

- [ ] **Step 1: Failing tests** (`vmtk`):

```python
def test_next_action_walks_the_workflow(tmp_path):
    s = Session(); assert s.next_action() == Action.OPEN
    ...  # load → FIND_CENTRELINES; prepare → PICK_ANEURYSM; set_aneurysm → DEPLOY; deploy → EXPORT; export → DONE

def test_blocked_reasons(tmp_path):
    s = Session(); assert s.blocked_reason(Action.DEPLOY) == "Mark the aneurysm first"
    s = _ready(tmp_path, side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0)); s.set_aneurysm(np.array([0, 10.0, 0]))
    assert s.blocked_reason(Action.DEPLOY).startswith("No device fits this plan:")

def test_clearing_is_announced(tmp_path):
    msgs = []; s = _ready(tmp_path); s.add_listener(msgs.append)
    s.set_aneurysm(np.array([0, 7.0, 0])); s.deploy(); s.prepare(inlet=_inlet(s))
    assert any(m.startswith("Cleared") and "deployment" in m for m in msgs)
```
- [ ] **Step 2:** `conda run -n vsw pytest tests/app/test_session.py -v` → new tests FAIL.
- [ ] **Step 3:** Implement. **Step 4:** same command → PASS. **Step 5: Commit** `feat: next-action guidance and change messages on Session`.

---

### Task 2: `HybridWindow` shell — toolbar, banner, docks, settings

**Files:** Create `src/vsw/app/hybrid.py`, `src/vsw/app/console.py`, `src/vsw/app/banner.py`; Test `tests/app/test_hybrid.py`

**Interfaces — produces:**
- `HybridWindow(session: Session, viewer: ViewerAPI, settings: QSettings | None = None)` with: `start_job(fn, on_done) -> bool` and `busy` (same contract as `MainWindow`, deferred close included — move that logic here); `report_error(error: Exception)` (banner + Console, never a dialog); toolbar `QAction`s `actions: dict[Action, QAction]` (OPEN, FIND_CENTRELINES, PICK_ANEURYSM, DEPLOY, EXPORT) with shortcuts Ctrl+O / – / – / Ctrl+D / Ctrl+E; `next_label: QLabel`; `busy_label: QLabel`; docks `controls_dock`, `properties_dock`, `console_dock` (`QDockWidget`s, all movable/floatable/closable, `objectName`s set for state saving); `tabs: QTabWidget` with tab titles exactly `["Vessel", "Stent", "Display", "Results", "Simulation"]`; `refresh()` re-reads `Session`: highlights `actions[session.next_action()]` (bold font + `setProperty("next", True)`), disables blocked actions with `setToolTip(reason)`, sets `next_label` to `HINTS[...]`.
- `console.ConsoleDock(QDockWidget)`: `log(message: str, level: str = "info", details: str | None = None)` → timestamped line (`HH:MM:SS`), red for `"error"`, details shown in an expandable block; `lines() -> list[str]` for tests. The window registers `console.log` as a `Session` listener.
- `banner.Banner(QFrame)`: `show_message(text: str, level: str)`, `clear()`, `text() -> str`; dismiss button.
- Settings: geometry + `saveState()` written on close, restored on construction; View menu has a toggle action per dock.

- [ ] **Step 1: Failing tests** (offscreen, `FakeViewer`, a temp `QSettings` file via `QSettings(str(tmp_path/"s.ini"), QSettings.IniFormat)`):

```python
def test_layout_matches_the_original(qtbot): ...   # tab titles as above; three docks; toolbar has the 5 actions
def test_next_action_highlighted_and_blocked_reasons(qtbot): ...   # fresh window: OPEN highlighted, next_label "Next: open a vessel (Ctrl+O)"; DEPLOY disabled with tooltip "Mark the aneurysm first"
def test_errors_never_open_a_dialog(qtbot, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: (_ for _ in ()).throw(AssertionError("dialog")))
    w = make(qtbot); w.start_job(lambda: 1 / 0, lambda r: None); qtbot.waitUntil(lambda: not w.busy)
    assert "division" in w.banner.text() and "division" in w.console_dock.lines()[-1]
def test_docks_and_geometry_are_restored(qtbot, tmp_path): ...   # float + close the console dock, close window; new window with the same settings: console hidden; View→Console shows it again
```
- [ ] **Step 2:** run `conda run -n vsw pytest tests/app/test_hybrid.py -v` → FAIL. **Step 3:** implement. **Step 4:** PASS. **Step 5: Commit** `feat: hybrid window shell with toolbar guidance, banner, docks and settings`.

---

### Task 3: Vessel tab (Load, Ends & centrelines, Aneurysm) and drag-and-drop

**Files:** Create `src/vsw/app/tabs/__init__.py`, `src/vsw/app/tabs/vessel.py`; adapt `panels/load.py`, `panels/ends.py`, `panels/aneurysm.py` into `QGroupBox` groups (keep hooks `open_path`, `set_scale`, `choose_inlet_near`, `find_centrelines`, `row_count`, `pick`, `suggest`); Test `tests/app/test_tab_vessel.py`

**Interfaces — produces:**
- `tabs.Group(QGroupBox)` base: `reason_label: QLabel` under the title; `refresh()` sets the group enabled iff `blocked_reason` for its action is None, and shows the reason otherwise.
- `VesselTab(window)` with attributes `load`, `ends`, `aneurysm` (the groups). Toolbar actions OPEN / FIND_CENTRELINES / PICK_ANEURYSM trigger the same group methods.
- Drag-and-drop: `HybridWindow` accepts drops of one file with suffix `.vtp/.stl/.obj/.vtk` → `vessel.load.open_path`; anything else → banner "Drop one .vtp, .stl, .obj or .vtk file". Hook `HybridWindow.handle_drop(paths: list[Path])`.
- Picking: `Viewer.show_overlay(text: str | None)`; the window shows "Click the aneurysm wall · Esc to cancel" while a pick is armed; Esc → `viewer.disable_pick()` + overlay cleared. Empty view overlay: "Drop a vessel file here or press Ctrl+O" until a vessel is shown. (`FakeViewer` records `show_overlay`.)

- [ ] **Step 1: Failing tests:** port `test_panels_load.py` and the aneurysm parts of `test_panels_plan.py` to `HybridWindow` + tab groups (fixture `prepared_window` now builds a `HybridWindow`); add:

```python
def test_reasons_shown_until_ready(qtbot): ...   # fresh window: aneurysm group disabled, reason "Find the centrelines first"
def test_drop_accepts_one_mesh_only(qtbot, tmp_path): ...   # handle_drop([a.txt]) → banner text names the accepted types; handle_drop([side.vtp]) loads
def test_esc_cancels_picking(qtbot, prepared_window): ...   # arm pick; QTest.keyClick(w, Qt.Key_Escape) → fv.pick_callback is None and overlay cleared
def test_new_inlet_after_deploy_announces_clearing(qtbot, prepared_window): ...   # deploy, re-find centrelines → Console line starts "Cleared", show_plan(None) called
```
- [ ] **Step 2:** run `conda run -n vsw pytest tests/app -v` → new tests FAIL. **Step 3:** implement. **Step 4:** PASS. **Step 5: Commit** `feat: Vessel tab with reasons, drag-and-drop and Esc to cancel picking`.

---

### Task 4: Stent tab (Device, Placement, Deploy)

**Files:** Create `src/vsw/app/tabs/stent.py`; adapt `panels/plan.py` (Device + Placement groups) and `panels/deploy.py`; Test `tests/app/test_tab_stent.py`

**Interfaces — produces:** `StentTab(window)` with groups `device` (diameter/length Auto or rated; read-only line `"48 wires × 30 µm, braid angle 70°, max wire strain 8%"` from the current placement's `BraidedDevice` or the default), `placement` (path, position slider, summary; hooks `set_centre`, `set_device`, `error_text`), `deploy` (Deploy, Replay; hook `deploy()`). A plan error goes to the banner as well as the group's reason line. Toolbar DEPLOY = `deploy.deploy`.

- [ ] **Step 1: Failing tests:** port the rest of `test_panels_plan.py` and the deploy parts of `test_panels_result.py` (replay-before-result, armed pick disarmed, deploy disabled without a plan); add:

```python
def test_device_line_shows_the_stent_parameters(qtbot, prepared_window): ...   # after a pick: "48 wires × 30 µm" and "70°" in device line
def test_out_of_range_goes_to_banner_and_reason(qtbot, prepared_window): ...   # set_centre(1.0): banner and deploy group reason contain "vessel end"; DEPLOY action disabled
```
- [ ] **Steps 2–5** as above; commit `feat: Stent tab with device parameters and placement`.

---

### Task 5: Display tab and viewer layer state

**Files:** Create `src/vsw/app/tabs/display.py`; modify `src/vsw/app/viewer.py`, `viewer_api.py`, `tests/app/fake_viewer.py`; Test `tests/app/test_tab_display.py`, add to `tests/app/test_viewer_gui.py`

**Interfaces — produces:**
- `ViewerAPI` additions: `layer_visible(name: str) -> bool`; `set_opacity(name: str, value: float)`; `frame(name: str)` (reset camera to that layer's bounds, falling back to the vessel); `show_overlay(text: str | None)` (Task 3); `screenshot(path)`. Layer names: `vessel, centrelines, ends, aneurysm, plan, stent, gaps`.
- `Viewer` remembers each layer's visibility and applies it whenever that layer is (re)drawn.
- `DisplayTab`: one check box per layer bound to `set_layer_visible` and initialised from `layer_visible`; vessel opacity slider (0.1–1.0, default 0.35); buttons Reset view, Frame aneurysm, Frame stent (also F), Save screenshot… (file dialog; hook `save_screenshot(path)`).

- [ ] **Step 1: Failing tests:**

```python
def test_hidden_layer_stays_hidden_for_new_results(qtbot, prepared_window): ...   # untick "stent", deploy → FakeViewer state says stent hidden; box unticked
@pytest.mark.gui
def test_viewer_applies_remembered_visibility(qtbot): ...   # real Viewer: set_layer_visible("vessel", False); show_vessel(...) again → actor not visible
```
- [ ] **Steps 2–5**; commit `feat: Display tab and remembered layer visibility`.

---

### Task 6: Results tab, Simulation placeholder, Properties dock

**Files:** Create `src/vsw/app/tabs/results.py`, `src/vsw/app/tabs/simulation.py`, `src/vsw/app/properties.py`; adapt `panels/inspect.py`, `panels/export.py`; Test `tests/app/test_tab_results.py`

**Interfaces — produces:** `ResultsTab` (checks table with tooltips, coverage, timings; Export group with remembered folder, Export, Open folder via `QDesktopServices.openUrl`; hooks `rows()`, `export(folder)`, `last_run`); `SimulationTab` (label "Blood-flow simulation will use the sealed solid (fluid.stl). Not available yet."); `PropertiesDock.sections() -> dict[str, list[tuple[str, str]]]` with keys `"Vessel"`, `"Device"`, `"Deployment"`, values "—" when absent, refreshed from `Session`.

- [ ] **Step 1: Failing tests:** port `test_deploy_inspect_export` and `test_new_point_after_deploy_clears_result`; add `test_properties_follow_the_session` (fresh: all "—"; after deploy: device "3.0" or "4.0" mm and "all checks pass") and `test_simulation_tab_is_a_placeholder`.
- [ ] **Steps 2–5**; commit `feat: Results tab, Simulation placeholder and Properties dock`.

---

### Task 7: Switch over, remove the step list, end-to-end on the desktop

**Files:** Modify `src/vsw/app/main.py` (build `HybridWindow`); delete `src/vsw/app/window.py` and `tests/app/test_window.py` (their remaining tests — busy guard, deferred close — already moved to `test_hybrid.py` in Task 2); remove now-unused panel classes; modify `tests/app/test_app_gui.py`, `README.md`, `docs/results/app-screenshot.png`

- [ ] **Step 1:** Update `test_app_gui.py` (`gui`, `vmtk`) to drive `HybridWindow` with the real `Viewer`: drop `side.vtp` via `handle_drop`, follow `session.next_action()` using the toolbar actions only (prepare with the inlet chosen near (0,0,−18), pick (0,7,0) via the Vessel tab hook), deploy, wait for EXPORT, assert all checks pass, export, assert `next_label` reads "Done: results exported", platform `wayland` when `WAYLAND_DISPLAY` is set.
- [ ] **Step 2:** `VSW_GUI=1 conda run -n vsw pytest tests/app -q -p no:cacheprovider` → PASS; `conda run -n vsw pytest -q -p no:cacheprovider` → PASS.
- [ ] **Step 3:** Screenshot of the new window on Aneurisk 0065 (scripted as in plan 2) → `docs/results/app-screenshot.png`; README "Desktop app" section rewritten for the tabs, docks, next-action hint and shortcuts.
- [ ] **Step 4: Commit** `feat: hybrid layout replaces the step list`; then the final whole-branch review.
