# Desktop app (plan 2 of 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Qt6 (PySide6) desktop app, `vsw-app`, running as a native Wayland window, that walks one vessel through the whole workflow — load, open ends and centrelines, click the aneurysm, plan the stent (slide it, size it), deploy with an expansion replay, inspect checks and gaps, export — using only the `vsw` library.

**Architecture:** Three layers. `vsw.app.session.Session` is a plain-Python controller (no Qt) holding the workflow state and calling library steps; it is tested headless. `vsw.app.viewer.Viewer` wraps a pyvistaqt `QtInteractor` and only draws. `vsw.app.window.MainWindow` holds one panel per step, runs long steps on a worker thread, and talks to the viewer through a small interface so tests can pass a fake viewer. Plan 1's `deploy_case` is first split into reusable steps so the app and the CLI run the same code.

**Tech Stack:** PySide6 6.12 (Qt6), pyvistaqt 0.14, PyVista 0.49 / VTK 9.7.2, pytest-qt 4.5, the `vsw` library from plan 1.

**Spec:** `docs/superpowers/specs/2026-11-25-stent-deployment-design.md` (section "Desktop app" and Constraints). Plan 1 (`docs/superpowers/plans/2026-11-25-stent-deployment-core.md`) is done on `feat/stent-core`; build this on a new branch `feat/desktop-app` from it.

## Global Constraints

- Main env only (`vsw`); add `pytest-qt=4.5` to `environment.yml` (conda-forge; tested to add without changing other packages).
- Qt binding: PySide6. `vsw.app` sets `os.environ.setdefault("QT_API", "pyside6")` before importing pyvistaqt or qtpy. Never set `QT_QPA_PLATFORM` in product code: the app must run as a native Wayland window (tested: VTK 9.7 + PySide6 6.12 + pyvistaqt 0.14 draw natively on Wayland and exit cleanly).
- No algorithm code in `vsw.app`: every computation is a call into `vsw` (library functions or the new steps in Task 1). Every app action has a CLI equivalent (`vsw deploy` options already cover them).
- Long steps (prepare, deploy, export) run off the GUI thread; the window never freezes. While a job runs, actions that would start another job are disabled.
- Library errors (`UnitsError`, `NoOpenEndsError`, `BridgeError`, `PlacementError`, `OutOfDeviceRange`, `FluidError`) are shown to the user with the library's own message; the app stays usable.
- Console script: `vsw-app = vsw.app.main:main` in `pyproject.toml`.
- pytest markers: existing `vmtk`, `data`; new `gui` = needs a real display (`WAYLAND_DISPLAY` or `DISPLAY`), skipped otherwise. Widget tests (not `gui`) run with `QT_QPA_PLATFORM=offscreen` set in `tests/app/conftest.py` and a fake viewer, so they never create a VTK render window.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Clicking Deploy (or Prepare) again while a job runs:** the second click does nothing; buttons are disabled until the job ends. Test in Task 3.
2. **A library error during a step** (metres surface, closed surface without seeds, VMTK env missing): an error message with the library's text appears, the step stays incomplete, later steps stay disabled, and the app keeps working. Test in Task 4.
3. **A plan that is out of device range** (or a placement error): the plan panel shows the reason and Deploy is disabled; moving the slider back into range re-enables it. Test in Task 5.
4. **Closing the window while a job runs:** the app waits for the worker and exits without a crash. Test in Task 3.
5. **Going back a step** (e.g. a new aneurysm point after deploying): later results are cleared and their steps marked incomplete, so nothing stale is shown or exported. Test in Task 2.

---

### Task 1: Split `deploy_case` into reusable steps

**Files:**
- Modify: `src/vsw/pipeline.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Produces:
  - `@dataclass class Deployment: placement: Placement; envelope: Envelope; expansion: ExpansionResult; labels: np.ndarray; braid: Braid; stent: pv.PolyData; fluid: pv.PolyData | None; fluid_error: str | None; checks: list[Check]; coverage: float | None; field: WallField; timings: dict[str, float]` with property `passed -> bool` (all checks pass).
  - `deploy_placement(vessel: Vessel, placement: Placement) -> Deployment` — everything `deploy_case` does after planning: envelope, expand, bridge, classify (neck rows), braid, `finish_braid`, stent mesh, fluid (catching `FluidError`), all checks, coverage.
  - `write_outputs(run_dir: Path, vessel: Vessel, dep: Deployment) -> None` — writes `combined.vtm`, `fluid.stl` (if any), `centreline.vtp`, `placement.json`, `frames/envelope.npz`.
  - `deploy_case` keeps its signature and behaviour and is rewritten on top of these two.

- [ ] **Step 1: Write the failing test** (`vmtk`):

```python
def test_deploy_placement_matches_deploy_case(side_vessel):
    from vsw.pipeline import deploy_placement
    from vsw.placement import plan_placement
    dep = deploy_placement(side_vessel, plan_placement(side_vessel, np.array([0, 7.0, 0])))
    assert dep.passed
    assert [c.name for c in dep.checks] == ["no_penetration", "apposition", "wire_lengths", "spacing", "kinks",
                                            "converged", "outputs", "aneurysm_opening"]
    assert 0.15 < dep.coverage < 0.4 and dep.fluid is not None
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_pipeline.py -v`. Expected: the new test FAILS (import error); the others pass.
- [ ] **Step 3:** Implement `Deployment`, `deploy_placement`, `write_outputs`; rewrite `deploy_case` on top of them.
- [ ] **Step 4:** Run `conda run -n vsw pytest -q`. Expected: all pass (the existing pipeline/batch tests guard behaviour).
- [ ] **Step 5: Commit** `refactor: split deploy_case into deploy_placement and write_outputs`.

---

### Task 2: `Session`, the headless workflow controller

**Files:**
- Create: `src/vsw/app/__init__.py` (sets `QT_API`), `src/vsw/app/session.py`
- Test: `tests/app/test_session.py`

**Interfaces:**
- Consumes: `load_surface`, `find_open_ends`, `prepare_vessel`, `guess_aneurysm_point`, `plan_placement`, `deploy_placement`, `write_outputs`, `BraidedDevice`.
- Produces in `session.py` (no Qt imports):
  - `class Step(enum.IntEnum): LOAD = 0; ENDS = 1; ANEURYSM = 2; PLAN = 3; DEPLOY = 4; INSPECT = 5; EXPORT = 6`.
  - `class Session` with attributes `surface: pv.PolyData | None`, `ends: list[OpenEnd]`, `vessel: Vessel | None`, `aneurysm_point: np.ndarray | None`, `placement: Placement | None`, `plan_error: str | None`, `deployment: Deployment | None`, `source_path: Path | None`, and:
    - `completed(self) -> Step | None` — highest completed step (None before a load).
    - `load(path: str | Path, scale: float = 1.0) -> None` → sets `surface`, `ends`; clears everything after LOAD.
    - `prepare(inlet: int | None = None, seeds: tuple[np.ndarray, list[np.ndarray]] | None = None) -> None` → `vessel` (inlet = index into `ends`).
    - `suggest_aneurysm() -> np.ndarray` (`guess_aneurysm_point`; raises `NoAneurysmFound`).
    - `set_aneurysm(point: np.ndarray) -> None` → then calls `plan()` with automatic sizing.
    - `plan(path_index: int | None = None, centre_s: float | None = None, diameter: float | None = None, length: float | None = None) -> Placement | None` → on `OutOfDeviceRange`/`PlacementError` sets `placement=None`, `plan_error=str(e)` and returns None; otherwise clears `plan_error`. `diameter` and `length` must be given together (else `ValueError`).
    - `deploy() -> Deployment` (requires a placement).
    - `export(out_root: Path) -> Path` → `write_outputs` plus `metrics.json` in the same layout as `deploy_case`; returns the run folder.
  - Any call that changes an earlier step clears all later results (`vessel`… `deployment`).

- [ ] **Step 1: Write the failing tests** (`vmtk`, using `tests/shapes.py` written to a temp `.vtp`):

```python
def test_full_workflow(tmp_path):
    src = tmp_path / "side.vtp"; side_aneurysm().save(src)
    s = Session()
    s.load(src); assert s.completed() == Step.LOAD and len(s.ends) == 2
    s.prepare(inlet=int(np.argmin([np.linalg.norm(e.centre - [0, 0, -18]) for e in s.ends])))
    assert s.completed() == Step.ENDS
    s.set_aneurysm(np.array([0, 7.0, 0])); assert s.placement is not None and s.completed() == Step.PLAN
    dep = s.deploy(); assert dep.passed and s.completed() == Step.INSPECT
    run = s.export(tmp_path / "runs"); assert (run / "combined.vtm").exists() and (run / "metrics.json").exists()

def test_out_of_range_plan_sets_error(tmp_path): ...   # side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0), point (0,10,0): placement None, "rated" or "devices treat" in plan_error, completed() == Step.ANEURYSM

def test_going_back_clears_later_results(tmp_path): ...   # after deploy(), set_aneurysm(new point) → deployment is None; after prepare() again → placement and aneurysm_point are None

def test_load_error_leaves_session_unchanged(tmp_path): ...   # load a metres surface → UnitsError raised, surface stays None / previous surface kept
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/app/test_session.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement `vsw/app/__init__.py` and `session.py`.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: headless Session controller for the desktop app`.

---

### Task 3: Window shell, worker thread, viewer interface

**Files:**
- Modify: `environment.yml` (add `pytest-qt=4.5`), `pyproject.toml` (`vsw-app` script, `gui` marker)
- Create: `src/vsw/app/main.py`, `src/vsw/app/window.py`, `src/vsw/app/worker.py`, `src/vsw/app/viewer_api.py`
- Test: `tests/app/conftest.py`, `tests/app/fake_viewer.py`, `tests/app/test_window.py`

**Interfaces:**
- Produces:
  - `viewer_api.ViewerAPI` (a `typing.Protocol`): `widget() -> QWidget`; `show_vessel(surface: pv.PolyData) -> None`; `show_ends(ends: list[OpenEnd], inlet: int | None) -> None`; `show_centrelines(centrelines: pv.PolyData) -> None`; `show_aneurysm(point: np.ndarray | None) -> None`; `show_plan(placement: Placement | None) -> None`; `play_expansion(frames: np.ndarray, interval_ms: int = 30) -> None`; `show_result(dep: Deployment) -> None`; `set_layer_visible(name: str, visible: bool) -> None` (names `"vessel"`, `"stent"`, `"centrelines"`, `"gaps"`); `enable_surface_pick(callback: Callable[[np.ndarray], None]) -> None`; `disable_pick() -> None`; `close() -> None`.
  - `worker.run_job(parent: QObject, fn: Callable[[], T], on_done: Callable[[T], None], on_error: Callable[[Exception], None]) -> None` — runs `fn` on a `QThreadPool` worker; callbacks run on the GUI thread; `worker.wait_all(timeout_ms: int = 60000) -> None`.
  - `window.MainWindow(session: Session, viewer: ViewerAPI)`: left = step list (`QListWidget`, one row per `Step`, rows after `completed()+1` disabled), centre = viewer widget, right = `QStackedWidget` of panels (placeholders until Tasks 4–6), status bar; `busy: bool` property; `closeEvent` calls `wait_all` before accepting.
  - `main.main(argv: list[str] | None = None) -> int` builds `QApplication`, `Session`, real `Viewer` (Task 4), `MainWindow`, optional `--open FILE`.
  - `tests/app/fake_viewer.FakeViewer`: implements `ViewerAPI`, records calls in `self.calls: list[tuple[str, tuple]]`, `widget()` returns a plain `QWidget`.

- [ ] **Step 1: Write the failing tests** (`tests/app/conftest.py` sets `QT_QPA_PLATFORM=offscreen` for non-`gui` tests and registers the `gui` skip):

```python
def test_steps_unlock_in_order(qtbot):
    w = MainWindow(Session(), FakeViewer()); qtbot.addWidget(w)
    assert w.step_enabled(Step.LOAD) and not w.step_enabled(Step.ENDS)

def test_second_click_while_busy_is_ignored(qtbot):
    w = MainWindow(Session(), FakeViewer()); qtbot.addWidget(w)
    started = []
    w.start_job(lambda: time.sleep(0.5) or 1, lambda r: None); w.start_job(lambda: started.append(1), lambda r: None)
    assert w.busy
    qtbot.waitUntil(lambda: not w.busy, timeout=5000)
    assert started == []

def test_close_waits_for_running_job(qtbot):
    w = MainWindow(Session(), FakeViewer()); qtbot.addWidget(w)
    done = []
    w.start_job(lambda: time.sleep(0.5) or 1, lambda r: done.append(r))
    w.close()                                  # must block until the worker thread has finished
    assert not w.busy and QThreadPool.globalInstance().activeThreadCount() == 0
    qtbot.waitUntil(lambda: done == [1], timeout=2000)   # its callback still arrives, without a crash
```
(`MainWindow.start_job(fn, on_done) -> bool` returns False and does nothing while busy; `step_enabled(step) -> bool`.)
- [ ] **Step 2:** `conda env update -n vsw -f environment.yml`; run `conda run -n vsw pytest tests/app/test_window.py -v`. Expected: FAIL (modules missing).
- [ ] **Step 3:** Implement `viewer_api.py`, `worker.py`, `window.py`, `main.py`, the fake viewer and conftest.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: desktop app shell with worker thread and viewer interface`.

---

### Task 4: Real viewer, Load and Ends panels

**Files:**
- Create: `src/vsw/app/viewer.py`, `src/vsw/app/panels/__init__.py`, `src/vsw/app/panels/load.py`, `src/vsw/app/panels/ends.py`
- Modify: `src/vsw/app/window.py` (install panels)
- Test: `tests/app/test_panels_load.py`, `tests/app/test_viewer_gui.py`

**Interfaces:**
- Consumes: `ViewerAPI`, `MainWindow.start_job`, `Session.load/prepare`.
- Produces:
  - `viewer.Viewer(parent: QWidget | None = None)` implementing `ViewerAPI` with a `pyvistaqt.QtInteractor`; actors kept by layer name; `enable_surface_pick` uses `QtInteractor.enable_surface_point_picking(callback, show_point=False)`; `show_result` colours the stent by wire gap to the wall (`compute_implicit_distance` against the vessel, colour range 0–0.5 mm, layer `"gaps"` toggles colouring vs plain).
  - `panels.load.LoadPanel(window)`: "Open…" (`QFileDialog`, filters `*.vtp *.stl *.obj *.vtk`), scale spin box (default 1, "1000 if the file is in metres"); on success: `viewer.show_vessel`, step ENDS unlocked.
  - `panels.ends.EndsPanel(window)`: table of open ends (index, radius mm), inlet chosen by radio (default largest), "Find centrelines" runs `Session.prepare` as a job; for a surface with no open ends, "Pick inlet" / "Pick outlet" buttons collect seeds through `enable_surface_pick`; on success `show_centrelines`.
  - Errors from a job: `QMessageBox.warning` with the exception text; `window.last_error: str | None` stores it (for tests).
  - `tests/app/conftest.py` fixture `prepared_window(qtbot, tmp_path) -> tuple[MainWindow, FakeViewer]`: a window with `side_aneurysm()` loaded and prepared through the panels (inlet near (0,0,−18)), waited until `Step.ANEURYSM` is enabled; used by Tasks 5 and 6.

- [ ] **Step 1: Write the failing tests:**

```python
@pytest.mark.vmtk
def test_load_and_prepare_via_panels(qtbot, tmp_path):   # FakeViewer
    src = tmp_path / "side.vtp"; side_aneurysm().save(src)
    w = MainWindow(Session(), fv := FakeViewer()); qtbot.addWidget(w)
    w.load_panel.open_path(src)
    qtbot.waitUntil(lambda: w.step_enabled(Step.ENDS), timeout=10000)
    assert ("show_vessel",) == fv.calls[0][:1]
    w.ends_panel.choose_inlet_near(np.array([0, 0, -18])); w.ends_panel.find_centrelines()
    qtbot.waitUntil(lambda: w.step_enabled(Step.ANEURYSM), timeout=30000)
    assert any(c[0] == "show_centrelines" for c in fv.calls)

def test_load_error_is_shown_and_app_stays_usable(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    p = tmp_path / "m.vtp"; straight_tube().scale(0.001).save(p)
    w = MainWindow(Session(), FakeViewer()); qtbot.addWidget(w)
    w.load_panel.open_path(p)
    qtbot.waitUntil(lambda: not w.busy, timeout=10000)
    assert "--scale 1000" in w.last_error and not w.step_enabled(Step.ENDS)

@pytest.mark.gui
def test_real_viewer_draws_a_vessel(qtbot):
    v = Viewer(); qtbot.addWidget(v.widget()); v.widget().show()
    v.show_vessel(straight_tube()); qtbot.wait(200)
    assert v.widget().isVisible() and "vessel" in v.layers()
```
(`LoadPanel.open_path(path)` and `EndsPanel.choose_inlet_near(point)` / `find_centrelines()` are the programmatic hooks the buttons call; `Viewer.layers() -> set[str]`.)
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/app -v`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement the viewer and the two panels.
- [ ] **Step 4:** Run `conda run -n vsw pytest tests/app -v` on the desktop (so `gui` runs). Expected: PASS.
- [ ] **Step 5: Commit** `feat: real 3D viewer, load and open-ends panels`.

---

### Task 5: Aneurysm and Plan panels

**Files:**
- Create: `src/vsw/app/panels/aneurysm.py`, `src/vsw/app/panels/plan.py`
- Test: `tests/app/test_panels_plan.py`

**Interfaces:**
- Consumes: `Session.suggest_aneurysm/set_aneurysm/plan`, `ViewerAPI.enable_surface_pick/show_aneurysm/show_plan`, `RATED_DIAMETERS`, `RATED_LENGTHS`.
- Produces:
  - `AneurysmPanel`: "Click the aneurysm" (turns picking on; a pick calls `Session.set_aneurysm`), "Suggest" (`suggest_aneurysm`, then set), shows the point's coordinates; `pick(point)` is the programmatic hook.
  - `PlanPanel`: path selector (`QComboBox` over `vessel.paths`), position slider (centre along the path, 0.1 mm steps, initial = automatic centre), diameter and length combos with "Auto" plus the rated values, a read-out of device, span, neck and deployed length, and the plan error in red when `Session.plan` returns None. Every change calls `Session.plan(...)` (fast, on the GUI thread) and `viewer.show_plan`. The Deploy step unlocks only when `session.placement` is not None. Hooks: `set_centre(s: float)`, `set_device(diameter: float | None, length: float | None)`.

- [ ] **Step 1: Write the failing tests** (`vmtk`, FakeViewer, a helper that loads and prepares `side_aneurysm()` through the panels):

```python
def test_pick_plans_automatically(qtbot, prepared_window):
    w, fv = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    assert w.session.placement is not None and w.step_enabled(Step.DEPLOY)
    assert any(c[0] == "show_plan" for c in fv.calls)

def test_out_of_range_disables_deploy_then_recovers(qtbot, prepared_window):
    w, _ = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    w.plan_panel.set_centre(1.0)                          # stent would run off the vessel start
    assert "vessel end" in w.plan_panel.error_text() and not w.step_enabled(Step.DEPLOY)
    w.plan_panel.set_centre(18.0)
    assert w.plan_panel.error_text() == "" and w.step_enabled(Step.DEPLOY)

def test_manual_device(qtbot, prepared_window):
    w, _ = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0])); w.plan_panel.set_device(4.5, 14)
    assert (w.session.placement.device.diameter, w.session.placement.device.length) == (4.5, 14.0)
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/app/test_panels_plan.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement both panels.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: aneurysm picking and stent planning panels`.

---

### Task 6: Deploy, Inspect and Export panels

**Files:**
- Create: `src/vsw/app/panels/deploy.py`, `src/vsw/app/panels/inspect.py`, `src/vsw/app/panels/export.py`
- Test: `tests/app/test_panels_result.py`

**Interfaces:**
- Consumes: `Session.deploy/export`, `Deployment`, `ViewerAPI.play_expansion/show_result/set_layer_visible`.
- Produces:
  - `DeployPanel`: "Deploy" runs `Session.deploy` as a job (busy indicator); on success `viewer.play_expansion(dep.expansion.frames)` then `show_result(dep)`; "Replay" replays; hook `deploy()`.
  - `InspectPanel`: checks table (name, ok/FAIL, value, limit, detail), metal coverage, device and timings; layer check boxes for `vessel`, `stent`, `centrelines`, `gaps`; hook `rows() -> list[tuple[str, bool]]`.
  - `ExportPanel`: output folder (default `runs/`), "Export" runs `Session.export` as a job and shows the run folder; hook `export(folder: Path)`; `last_run: Path | None`.

- [ ] **Step 1: Write the failing tests** (`vmtk`, FakeViewer, `prepared_window` + pick):

```python
def test_deploy_inspect_export(qtbot, prepared_window, tmp_path):
    w, fv = prepared_window
    w.aneurysm_panel.pick(np.array([0, 7.0, 0]))
    w.deploy_panel.deploy()
    qtbot.waitUntil(lambda: w.step_enabled(Step.INSPECT), timeout=60000)
    assert [c[0] for c in fv.calls if c[0] in ("play_expansion", "show_result")] == ["play_expansion", "show_result"]
    assert all(ok for _, ok in w.inspect_panel.rows())
    w.inspect_panel.set_layer("stent", False); assert ("set_layer_visible", ("stent", False)) in fv.calls
    w.export_panel.export(tmp_path / "runs")
    qtbot.waitUntil(lambda: w.export_panel.last_run is not None, timeout=60000)
    assert (w.export_panel.last_run / "fluid.stl").exists()

def test_new_point_after_deploy_clears_result(qtbot, prepared_window): ...   # after deploy, pick again → step INSPECT disabled, inspect table empty
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/app/test_panels_result.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the three panels.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: deploy, inspect and export panels`.

---

### Task 7: End-to-end on the real desktop, README

**Files:**
- Create: `tests/app/test_app_gui.py`, `docs/results/app-screenshot.png`
- Modify: `README.md`

- [ ] **Step 1: Write the test** (`gui`, `vmtk`): build `MainWindow(Session(), Viewer())`, show it, run load → prepare → pick (0,7,0) → deploy → wait for INSPECT via the panel hooks, assert all checks pass, then `w.viewer.screenshot(path)` (add `Viewer.screenshot(path: Path) -> None`) and assert the PNG exists and is larger than 10 kB; assert `QGuiApplication.platformName() == "wayland"` when `WAYLAND_DISPLAY` is set.
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/app/test_app_gui.py -v` on the desktop. Expected: FAIL until `screenshot` exists, then PASS.
- [ ] **Step 3:** Run the app by hand on Aneurisk 0065 (`vsw-app --open .../0065.vtp`), walk every step, save a screenshot to `docs/results/app-screenshot.png`.
- [ ] **Step 4:** README: an "App" section (how to start it, the seven steps, the screenshot), noting every step has a `vsw deploy` equivalent.
- [ ] **Step 5:** Run the full suite on the desktop: `conda run -n vsw pytest -q`. Expected: all pass.
- [ ] **Step 6: Commit** `docs: desktop app section and screenshot`.
