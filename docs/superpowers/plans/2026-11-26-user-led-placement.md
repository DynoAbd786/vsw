# User-led Placement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn vsw into a user-led tool:
- labelled inlets and outlets, several inlets allowed;
- placement by far end plus device, with the aneurysm optional;
- warnings instead of refusals;
- findings instead of pass/fail;
- a CFD-ready fluid domain with named boundary patches.

**Architecture:**
- `placement.place()` builds a Placement from a path, a far end and a device. It never raises for anatomy;
  it attaches warnings, plus a `blocked` reason for geometric impossibility. `suggest()` wraps today's
  `plan_placement` and re-expresses its result through `place()`.
- Checks gain a kind: tool faults vs anatomy findings.
- The VMTK job runs once per inlet and keeps the capper's cap ids. The export labels fluid triangles through
  manifold3d face ids.
- The app swaps the centre slider for a far-end slider, From inlet and To outlet menus, and Suggest a stent.

**Tech Stack:** Python 3.12, NumPy, PyVista/VTK 9.7, Warp, manifold3d 3.5, VMTK 1.5 (worker env), PySide6.

**Spec:** `docs/superpowers/specs/2026-11-26-user-led-placement-design.md`

## Global Constraints

- The app only calls Session and the library; no algorithm code in the GUI.
- Every open end is an Inlet or an Outlet; defaults: the largest end is the Inlet, the others are Outlets.
- There is one path per inlet × outlet pair, each running from its own inlet.
- Warning codes: `diameter`, `taper`, `length`, `aneurysm_far`, `no_neck`.
- The only blocks are: far end past the path end; near end before the path start (braid past the vessel
  start).
- Tool-fault checks: `no_penetration`, `converged`, `wire_lengths`, `outputs`. Findings: `apposition`,
  `kinks`, `spacing`, end squeeze, opening coverage. `aneurysm_opening` is not applicable without an
  aneurysm point.
- Batch and run categories: `within_limits`, `with_findings`, `failed`, `could_not_deploy`, `error`.
  CLI exit codes: 0 / 1 / 3 / 2 / 3 respectively.
- Fluid patches: `wall`, `stent`, `inlet_<k>`, `outlet_<k>` (k = the end's index). Files:
  - `fluid.stl`: multi-solid ASCII;
  - `fluid/<patch>.stl`;
  - `fluid_patches.json`, with area, triangles, and for caps the centre, outward normal and radius.
- Auto length without an aneurysm: 10 mm. Auto diameter: the smallest rated size at or above the widest
  vessel under the stent, or the largest rated size, with a `diameter` warning.
- The live re-plan stays under about 40 ms on Aneurisk 0001.
- Every commit ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Far end dragged so the near end falls before the path start:** the plan is shown with a `blocked`
   reason, Deploy is disabled, and nothing crashes. Test in Task 2.
2. **Switching To outlet to a shorter path while a plan exists:** the far end is clamped to the new path.
   Test in Task 6.
3. **Changing an end's role after a deploy:** clears the centrelines, plan and deployment, and the Console
   says so. Test in Task 6.
4. **No Inlet, or no Outlet, labelled:** Find centrelines is disabled with the reason "Label at least one
   inlet and one outlet". Test in Task 6.
5. **The stent reaching a capped end:** the fluid patches still cover every triangle exactly once. Test in
   Task 4.

---

### Task 1: Several inlets, cap ids kept

**Files:**
- Modify: `src/vsw_vmtk/jobs.py` (`job_prepare`)
- Modify: `src/vsw/vessel.py` (`Vessel`, `prepare_vessel`)
- Modify: `src/vsw/pipeline.py` (`deploy_case` call)
- Modify: `src/vsw/cli.py` (repeatable `--inlet-near`)
- Test: `tests/shapes.py` (`h_vessel`), `tests/test_vessel.py`

**Interfaces:**
- Produces:
  - `prepare_vessel(surface, roles: list[str] | None = None, inlet_near: np.ndarray | None = None,
    seeds: tuple[list[np.ndarray], list[np.ndarray]] | None = None, step=0.1) -> Vessel`. Roles are
    indexed like `find_open_ends`. `inlet_near` picks the one inlet when `roles` is None. `seeds` is
    (sources, targets).
  - `Vessel.roles: list[str]`, `Vessel.path_inlet: list[int]`, `Vessel.path_outlet: list[int]` (end
    indices; -1 for seed-only surfaces).
  - `Vessel.inlet` stays: the first inlet, for old callers.
  - `capped` carries the cell array `CellEntityIds` (1 = wall, each cap its own id). Also
    `Vessel.cap_end: dict[int, int]` (cap entity id → end index, by nearest cap centroid).
- VMTK job params: `"sources": [[x,y,z], ...]` (one centreline run per source, appended, with cell data
  `SourceIndex`), `"targets"`, `"cap"`. The old `"source"` key is still accepted.

- [ ] **Step 1: Write the failing tests**

```python
# tests/shapes.py: h_vessel() — tubes r=1.5 at x=-6 and x=+6 along z in [-15, 15], joined by a
# horizontal r=1.2 tube at z=0; four open ends (bottoms are the inlets in the test)

@pytest.mark.vmtk
def test_two_inlets_give_a_path_per_inlet_and_outlet():
    s = h_vessel(); ends = find_open_ends(s)
    roles = ["inlet" if e.centre[2] < 0 else "outlet" for e in ends]
    v = prepare_vessel(s, roles=roles)
    assert len(v.paths) == 4
    assert sorted(zip(v.path_inlet, v.path_outlet)) == sorted((i, o) for i in (0, 1, 2, 3) if roles[i] == "inlet"
                                                               for o in (0, 1, 2, 3) if roles[o] == "outlet")
    for p, i in zip(v.paths, v.path_inlet):
        assert np.linalg.norm(p.points[0] - ends[i].centre) < 1.0       # each path starts at its own inlet

@pytest.mark.vmtk
def test_capped_surface_keeps_cap_ids(straight_vessel):
    ids = np.asarray(straight_vessel.capped.cell_data["CellEntityIds"])
    assert set(np.unique(ids)) == {1} | set(straight_vessel.cap_end)
    assert sorted(straight_vessel.cap_end.values()) == [0, 1]

def test_roles_need_an_inlet_and_an_outlet():
    with pytest.raises(ValueError, match="at least one inlet and one outlet"):
        prepare_vessel(straight_tube(), roles=["outlet", "outlet"])
```

- [ ] **Step 2: Run them to verify they fail**

Run: `conda run -n vsw python -m pytest -q -n 0 tests/test_vessel.py -k "two_inlets or cap_ids or roles_need"`
Expected: FAIL (unexpected keyword `roles`; no `cap_end`).

- [ ] **Step 3: Implement**
- **VMTK job:** loop over sources, running one `vmtkCenterlines` per source with all targets. Tag
  `SourceIndex` and append with `vtkAppendPolyData`.
- **Capper:** set `CellEntityIdsArrayName = "CellEntityIds"` and keep that array on `capped`.
- **Python side:** derive `path_inlet` from `SourceIndex`, and `path_outlet` as the target nearest each
  path's last point.
- **Validation:** raise `ValueError("label at least one inlet and one outlet")` before calling VMTK.

- [ ] **Step 4: Run the tests, then the whole suite**

Run: `conda run -n vsw python -m pytest -q`
Expected: all pass (old single-inlet tests unchanged).

- [ ] **Step 5: Commit** — `feat: several inlets (a path per inlet and outlet); keep cap ids`

### Task 2: Place by far end, with warnings and blocks

**Files:**
- Modify: `src/vsw/placement.py`
- Test: `tests/test_placement.py`

**Interfaces:**
- Consumes: `Vessel.paths`.
- Produces:
  - `@dataclass(frozen=True) class PlanWarning: code: str; message: str`.
  - `Placement` gains:
    - `warnings: tuple[PlanWarning, ...] = ()`;
    - `blocked: str | None = None`;
    - `neck_span: tuple[float, float] | None`;
    - `aneurysm_point: np.ndarray | None`.
  - `near_end(path: Path, far_end_s: float, device: BraidedDevice, step: float = 0.05) -> float`. This
    walks upstream from the far end, spending the wire length ring by ring with the same helix rule as
    `lay_braid` (ring radius = min(device.rated_envelope_radius, path.radius_at(s)) - wire radius). It
    returns -inf if the wire is not used up by s = 0.
  - `place(vessel, path_index: int, far_end_s: float, device: BraidedDevice | None = None,
    aneurysm_point: np.ndarray | None = None, neck_span: tuple | None = None) -> Placement`.
  - `suggest(vessel, aneurysm_point: np.ndarray, path_index: int | None = None) -> Placement`.
  - `plan_placement` is unchanged (the batch's within-limits rule).

- [ ] **Step 1: Write the failing tests** (on the hand-made profile helper `_profile_vessel`)

```python
def test_place_by_far_end_on_a_uniform_vessel(monkeypatch):
    v, _ = _profile_vessel(monkeypatch, lambda s: np.full_like(s, 1.5))
    p = place(v, 0, far_end_s=60.0, device=BraidedDevice(3.0, 10.0))
    assert p.s_end == 60.0 and p.s_start == pytest.approx(50.0, abs=0.1) and p.warnings == () and p.blocked is None
    q = place(v, 0, far_end_s=65.0, device=BraidedDevice(3.0, 10.0))
    assert q.s_start - p.s_start == pytest.approx(5.0, abs=0.1)

def test_near_end_follows_a_narrowing(monkeypatch):     # lengthens where it opens less (walk, not median)
    v, _ = _profile_vessel(monkeypatch, lambda s: np.where(s < 55.0, 1.2, 1.5))
    p = place(v, 0, far_end_s=60.0, device=BraidedDevice(3.0, 10.0))
    assert 60.0 - p.s_start > 10.5

def test_out_of_range_is_a_warning_not_a_refusal(monkeypatch):
    v, _ = _profile_vessel(monkeypatch, lambda s: np.where(s >= 58.0, 0.6, 1.5))
    p = place(v, 0, far_end_s=60.0, device=None)
    assert {w.code for w in p.warnings} == {"taper"} and p.blocked is None

def test_auto_diameter_too_wide_takes_the_largest_and_warns(monkeypatch):
    v, _ = _profile_vessel(monkeypatch, lambda s: np.full_like(s, 2.7))
    p = place(v, 0, far_end_s=60.0)
    assert p.device.diameter == 5.0 and p.device.length == 10.0 and "diameter" in {w.code for w in p.warnings}

def test_blocked_past_either_end(monkeypatch):
    v, _ = _profile_vessel(monkeypatch, lambda s: np.full_like(s, 1.5))
    assert "past the end" in place(v, 0, far_end_s=101.0, device=BraidedDevice(3.0, 10.0)).blocked
    assert "vessel start" in place(v, 0, far_end_s=4.0, device=BraidedDevice(3.0, 10.0)).blocked

def test_suggest_never_raises_for_anatomy(monkeypatch):
    v, a = _profile_vessel(monkeypatch, lambda s: np.where(s >= 53.6, 0.3, 1.5))   # nothing fits anywhere
    p = suggest(v, a)
    assert p.blocked is None and "taper" in {w.code for w in p.warnings} and p.neck_span == (48.0, 50.5)
```

- [ ] **Step 2: Run them to verify they fail**

Run: `conda run -n vsw python -m pytest -q -n 0 tests/test_placement.py -k "place_by or near_end_follows or warning_not or too_wide or blocked_past or suggest_never"`
Expected: FAIL (ImportError: `place`).

- [ ] **Step 3: Implement `near_end`, `place` and `suggest` in `src/vsw/placement.py`**
- **Warnings in `place`:** reuse `smallest_fitting`'s diameter rule and the taper rule (END_ZONE means)
  as warnings.
- **`length` warning:** only when a neck span is given and the stent does not cover it plus 3 mm on each
  side.
- **`suggest`:**
  - Wraps `plan_placement`. On success, return `place(path, p.s_end, p.device, aneurysm, neck)`.
  - On `OutOfDeviceRange`, place the stent centred on the neck with Auto sizing and add the error's
    reason as a warning.
  - On `PlacementError` (more than 10 mm away, or no neck), project the point onto the anchor path (or the
    nearest path) and add an `aneurysm_far` or `no_neck` warning.

- [ ] **Step 4: Run the placement tests, then the whole suite**

Run: `conda run -n vsw python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit** — `feat: place by far end; warnings and blocks instead of refusals`

### Task 3: Findings, tool faults, categories

**Files:**
- Modify: `src/vsw/checks.py`, `src/vsw/deploy.py` (`classify_openings`), `src/vsw/pipeline.py`,
  `src/vsw/batch.py`, `src/vsw/cli.py`
- Test: `tests/test_checks.py`, `tests/test_pipeline.py`, `tests/test_batch.py`

**Interfaces:**
- Consumes: Placement (Task 2).
- Produces:
  - `Check.kind: str` (`"tool"` or `"finding"`).
  - `Check.passed: bool | None` (None = not applicable).
  - `check_end_squeeze(placement) -> Check` (finding: the larger end compression against 30%).
  - `opening_coverage(braid, points, labels, device) -> list[dict]` (`{"label": "aneurysm"|"branch",
    "index": k, "coverage": float}`), recorded under `metrics["openings_covered"]`.
  - `Deployment.status -> str`: `"within_limits"` | `"with_findings"` | `"failed"`. `"failed"` means any
    failed tool check; `"with_findings"` means any failed finding, or any plan warning.
  - `deploy_case(surface_path, out_root, aneurysm_point=None, far_end=None, path_index=None, ...)`:
    - with a far end, it places with `place`;
    - otherwise it suggests from the aneurysm point;
    - a `blocked` plan gives `could_not_deploy`.
  - `RunResult.category` is one of the five categories.
  - `classify_openings(result, aneurysm_point=None, ...)`: None labels every opening BRANCH.

- [ ] **Step 1: Write the failing tests**
- `test_tool_and_finding_kinds`: `check_no_penetration(...).kind == "tool"` and
  `check_apposition(...).kind == "finding"`.
- `test_no_aneurysm_point_makes_aneurysm_check_not_applicable`: `check_aneurysm_opening(labels,
  has_aneurysm=False).passed is None`.
- `test_deploy_without_an_aneurysm` (vmtk): `deploy_case(side tube, far_end=30.0, path_index=0)`, then
  check:
  - `category in ("within_limits", "with_findings")`;
  - `metrics["openings_covered"]` lists the sac as `branch`.
- `test_warning_plan_deploys_with_findings` (vmtk): tapered tube, far end past the taper, then check:
  - category `with_findings`;
  - `metrics["warnings"][0]["code"] == "taper"`.
- `test_blocked_plan_is_could_not_deploy`: a far end beyond the path end gives category
  `could_not_deploy` and exit code 2 from `vsw deploy`.
- `test_batch_categories`: the report's count table lists the five categories.

- [ ] **Step 2: Run them to verify they fail**

Run: `conda run -n vsw python -m pytest -q -n 0 tests/test_checks.py tests/test_pipeline.py tests/test_batch.py`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement**

Kinds are set where each `Check` is built. `pipeline` computes `status`, and `cli` maps the exit codes
`{"within_limits": 0, "with_findings": 1, "could_not_deploy": 2, "failed": 3, "error": 3}`. Update the
existing tests that expect `passed`/`out_of_device_range` to the new categories, one line each.

- [ ] **Step 4: Run the whole suite**

Run: `conda run -n vsw python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit** — `feat: findings vs tool faults; deploy without an aneurysm; new categories`

### Task 4: CFD-ready fluid patches

**Files:**
- Modify: `src/vsw/export.py` (`fluid_solid` → returns labelled mesh), `src/vsw/pipeline.py`
  (`write_outputs`)
- Test: `tests/test_export.py`

**Interfaces:**
- Consumes: `capped["CellEntityIds"]`, `Vessel.cap_end`, `Vessel.roles` (Task 1).
- Produces:
  - `fluid_solid(capped, braid, device, cap_end: dict[int,int] | None = None, roles: list[str] | None =
    None) -> pv.PolyData`, with cell data `patch` (string names) via a `patch_id` int array plus
    `field_data["patch_names"]`.
  - `write_fluid(run_dir: Path, fluid: pv.PolyData, ends) -> dict` writes `fluid.stl` (multi-solid ASCII),
    `fluid/<patch>.stl` and `fluid_patches.json`, and returns the patches dict.
- Labelling:
  - vessel triangles carry their CellEntityIds through manifold3d's `MeshGL.face_id`;
  - wire triangles are those whose `run_original_id` is not the vessel's;
  - the fallback for a face id missing after `decompose`/pocket removal is the nearest-label of the input.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.vmtk
def test_fluid_patches_on_a_stented_straight_tube(tmp_path, straight_vessel):
    # deploy a 4.5x20 stent at s=15..45 (fixed placement), export to tmp_path
    names = set(json.loads((run / "fluid_patches.json").read_text()))
    assert names == {"wall", "stent", "inlet_0", "outlet_1"}
    for cap in ("inlet_0", "outlet_1"):
        m = pv.read(run / "fluid" / f"{cap}.stl")
        assert np.ptp(m.points @ normal(cap)) < 0.05             # flat disc at the end
        assert info[cap]["normal"] points away from the tube centre
    total = sum(info[n]["triangles"] for n in names)
    assert total == pv.read(run / "fluid.stl").n_cells
    assert (run / "fluid.stl").read_text().count("endsolid") == 4

def test_surface_without_open_ends_exports_wall_and_stent_with_a_warning(tmp_path):
    # spec decision 5: no caps, so no inlet/outlet patches; fluid_patches.json carries
    # "warning": "the surface has no open ends; CFD needs open inlets and outlets"
    ...

@pytest.mark.vmtk
def test_patches_cover_every_triangle_when_the_stent_reaches_a_cap(tmp_path, straight_vessel):
    # stent ending 0.5 mm from the outlet cap
    assert sum(...) == fluid.n_cells and set(np.unique(fluid.cell_data["patch_id"])) >= {0, 1, 2, 3}
```

- [ ] **Step 2: Run them to verify they fail**

Run: `conda run -n vsw python -m pytest -q -n 0 tests/test_export.py -k patches`
Expected: FAIL (no `fluid_patches.json`).

- [ ] **Step 3: Implement** (as in Interfaces; patch normals come from the cap triangles' area-weighted
  normal, oriented outward from the domain)

- [ ] **Step 4: Run the whole suite**

Run: `conda run -n vsw python -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Commit** — `feat: CFD-ready fluid domain with named boundary patches`

### Task 5: CLI options

**Files:**
- Modify: `src/vsw/cli.py`
- Test: `tests/test_pipeline.py` (CLI tests already live there)

**Interfaces:**
- `vsw deploy SURFACE` options:
  - `[--aneurysm X,Y,Z]`;
  - `[--far-end S]`;
  - `[--path I | --from-inlet I --to-outlet J]`;
  - `[--inlet-near X,Y,Z]...` (repeatable);
  - plus the existing options.
- `--far-end` without `--path`/`--from-inlet` uses the widest-outlet path from the first inlet.
- Neither `--aneurysm` nor `--far-end` exits 2 with the message
  "give --aneurysm for a suggestion or --far-end to place".

- [ ] **Step 1: Failing tests**
- `test_cli_far_end_without_aneurysm` (exit 0 or 1; `metrics["placement"]["s_end"] == 30.0`).
- `test_cli_from_inlet_to_outlet` (H vessel: the path's `path_inlet`/`path_outlet` match).
- `test_cli_needs_aneurysm_or_far_end` (exit 2 and the message).
- [ ] **Step 2: Run to fail** — `conda run -n vsw python -m pytest -q -n 0 tests/test_pipeline.py -k cli`
- [ ] **Step 3: Implement** — argparse; map `--from-inlet/--to-outlet` to the path index via
  `Vessel.path_inlet/path_outlet`.
- [ ] **Step 4: Whole suite** — `conda run -n vsw python -m pytest -q`, all pass.
- [ ] **Step 5: Commit** — `feat(cli): --far-end, --from-inlet/--to-outlet, several --inlet-near`

### Task 6: Session

**Files:**
- Modify: `src/vsw/app/session.py`
- Test: `tests/app/test_session.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces:
  - `Session.end_roles: list[str]` (defaults on load) and `Session.set_end_role(k, role)`. A role change
    clears from ENDS with "the end labels changed".
  - `Session.prepare(seeds=None)` uses `end_roles`.
  - `Session.plan(path_index: int, far_end_s: float, diameter=None, length=None)` and
    `preview_plan(same) -> Placement` (preview never mutates or emits).
  - `Session.suggest_stent()`: needs an aneurysm point; commits `suggest()`.
  - `Session.set_aneurysm(p)` sets the point and calls `suggest_stent()`.
  - `Session.default_plan()` is called after `prepare`: path = first inlet's widest-outlet path,
    far end = its midpoint + 5 mm (clamped), device Auto.
- Next-action and blocked rules:
  - After the centrelines, next = DEPLOY when the plan is not blocked, else PLAN.
  - PICK_ANEURYSM is never "next" but always allowed.
  - Deploy's blocked reason = `placement.blocked`.
  - FIND_CENTRELINES is blocked with "Label at least one inlet and one outlet" while the roles lack
    either.
- Messages: the Console logs warnings as "Warning: <message>". A path change clamps the far end to the new
  path's length.
- HINTS:
  - PLAN: "Next: move the stent until it can be deployed";
  - DEPLOY: "Next: deploy the stent (Ctrl+D), or mark the aneurysm for a suggestion".

- [ ] **Step 1: Failing tests**
- `test_default_plan_after_centrelines` (placement exists, aneurysm None, next DEPLOY).
- `test_role_change_clears_and_announces`.
- `test_no_inlet_blocks_find_centrelines`.
- `test_path_change_clamps_far_end` (H vessel or side vessel with two paths).
- `test_warning_does_not_block_deploy` (tapered: warnings, next DEPLOY).
- `test_blocked_plan_blocks_deploy_with_reason`.
- `test_set_aneurysm_suggests`.
- Rewrite the session tests that assumed aneurysm-first ordering.
- [ ] **Step 2: Run to fail** — `conda run -n vsw python -m pytest -q -n 0 tests/app/test_session.py`
- [ ] **Step 3: Implement** — as in Interfaces.
- [ ] **Step 4: Whole suite** — all pass.
- [ ] **Step 5: Commit** — `feat(app): session places by far end; end roles; suggestions`

### Task 7: App controls

**Files:**
- Modify:
  - `src/vsw/app/tabs/vessel.py` (ends table: Role column with a combo per row; Aneurysm group:
    "Suggest a stent");
  - `src/vsw/app/tabs/stent.py` (Placement: "From inlet" and "To outlet" combos, a "Far end" slider in
    0.1 mm ticks with live preview as now, a "Set far end" pick button, and the readout
    "From <near> to <far> mm (<len> mm deployed)");
  - `src/vsw/app/tabs/results.py` (findings table: Check | Kind | Value | Limit | Status, with "n/a" for
    None);
  - `src/vsw/app/banner.py` (warning list in amber);
  - `src/vsw/app/viewer.py` (blocked plan drawn red);
  - `src/vsw/app/hybrid.py` (Pick aneurysm stays in the toolbar; STEP_TAB unchanged).
- Test: `tests/app/test_tab_vessel.py`, `tests/app/test_tab_stent.py`, `tests/app/test_tab_results.py`,
  `tests/app/fake_viewer.py` (`show_plan(placement)` unchanged).

**Interfaces:**
- Consumes: Session (Task 6).
- The far-end slider replaces the centre slider (`TICKS_PER_MM` stays 10). "Set far end" arms a surface
  pick, and the picked point is projected onto the chosen path.

- [ ] **Step 1: Failing tests**
- `test_role_combo_changes_roles_and_blocks_without_inlet`.
- `test_from_inlet_to_outlet_menus_choose_the_path` (H vessel).
- `test_far_end_slider_moves_far_end_live_and_commits_on_release`.
- `test_set_far_end_by_click`.
- `test_warning_shows_amber_and_deploy_enabled`.
- `test_blocked_shows_reason_and_deploy_disabled`.
- `test_suggest_a_stent_button_fills_controls`.
- `test_findings_table_kinds_and_na`.
- Update the existing slider tests from centre to far end.
- [ ] **Step 2: Run to fail** — `conda run -n vsw python -m pytest -q -n 0 tests/app`
- [ ] **Step 3: Implement** — as in Files and Interfaces.
- [ ] **Step 4: Whole suite, then the real windows** — `conda run -n vsw python -m pytest -q`, then
  `VSW_GUI=1 conda run -n vsw python -m pytest -q -n 0 tests/app`; all pass.
- [ ] **Step 5: Commit** — `feat(app): far-end placement, inlet and outlet menus, roles, findings`

### Task 8: Batch rerun and docs

**Files:**
- Modify: `README.md` (usage: roles, far end, CFD patches, categories)
- Create: `docs/results/aneurisk-report-user-led.md`

- [ ] **Step 1:** Run the batch:
  `conda run -n vsw vsw batch <Aneurisk models> --points data/aneurisk_points.csv --out runs/aneurisk-user-led`.
  Expected: no `error` from placement (suggestions never fail for anatomy; only VMTK or input failures
  remain errors). List every vessel whose category changed against
  `docs/results/aneurisk-report-smarter-placement.md`, and explain each in the report: the near end is
  now walked rather than taken from the median radius.
- [ ] **Step 2:** Save the report, update the README, and commit:
  `docs: user-led placement batch report and README`.
