# Stent deployment core (plan 1 of 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A headless Python library and `vsw` command-line tool that take any vessel surface plus an aneurysm point, deploy a 48-wire braided flow diverter against the wall on the GPU, write the combined model, the sealed fluid solid and checked measurements, and report a pass rate over a folder of vessels (the ~100 Aneurisk vessels).

**Architecture:** Two conda environments. The main env (`vsw`: VTK 9.7, PyVista 0.49, Warp, manifold3d) holds all stent code. VMTK lives in a second env (`vsw-vmtk`: VTK 9.2.6) and is reached only through one bridge: a child process that reads a request folder and writes a response folder. The deployment is a structured cylindrical surface ("envelope") expanded on the GPU against a winding-number signed distance to the capped vessel, capped at the device's rated radius, with the braid then laid onto it with conserved wire length.

**Tech Stack:** Python 3.12 (main) / 3.11 (VMTK), NVIDIA Warp 1.19, PyVista 0.49 / VTK 9.7.2, VMTK 1.5.0 / VTK 9.2.6, SciPy, manifold3d 3.5, pytest.

**Spec:** `docs/superpowers/specs/2026-11-25-stent-deployment-design.md` (copied into the repo in Task 1). Plan 2 (PySide6 desktop app) is written after this plan lands; it only calls this library.

**Repo:** `/home/mk/code/jobs/internships/FVD sim/vsw` (new, `git init` in Task 1; creating the GitHub remote and pushing is left to the owner). Package name `vsw` is the spec's placeholder.

## Global Constraints

- Licence GPLv3 (copy `LICENSE` from `FVD sim/FD-Deployment_Algorithm/LICENSE`).
- Main env `vsw`: conda-forge only, `python=3.12`, `vtk=9.7.2`, `pyvista=0.49`, `pyvistaqt=0.14`, `pyside6=6.12`, `warp-lang=1.19`, `scipy`, `meshio`, `pytest`; plus `manifold3d==3.5.5` via `pip install --no-deps`. Never install VTK or PyVista from pip.
- VMTK env `vsw-vmtk`: conda-forge only, `python=3.11`, `vmtk=1.5.0`, `vtk=9.2.6`, `numpy<2`; no Qt, PyVista or GUI code. Code that runs there (`src/vsw_vmtk`) imports only `vtk`, `vmtk`, `numpy`, stdlib.
- Each environment file states each pin's reason (VMTK needs VTK 9.2.6; PyVista ≥0.45 needs VTK ≥9.3.1 and conda does not catch it; VTK 9.2 cannot draw native Wayland windows).
- Units: millimetres everywhere.
- GPU inside/outside: always `wp.mesh_query_point_sign_winding_number`, never `..._sign_normal` (the latter got 86–107 of 9,601 points wrong on a VMTK-capped vessel).
- Boundary loops: group boundary-edge points by `scipy.sparse.csgraph.connected_components` on the edge lines, not PyVista `connectivity()`.
- Device catalogue: rated outer diameters 2.5–5.0 mm in 0.25 mm steps; rated lengths (10, 12, 14, 16, 18, 20, 25, 30, 35) mm; default device 48 wires, wire diameter 0.030 mm, braid angle 70° to the axis at rated diameter.
- Placement: landing zone 3.0 mm each side; rated diameter = smallest rated size ≥ largest parent-vessel diameter (2 × inscribed-sphere radius) in the two landing zones.
- Check limits: penetration ≤ 0.005 mm; apposition gap ≤ 0.1 mm (outside openings); wire length within 1% of design; spacing max/median gap ≤ 1.5; expansion must converge within its step limit with no NaNs; `fluid.stl` watertight, manifold, one body.
- Batch: every vessel in the folder counts in the denominator; categories `passed`, `failed`, `out_of_device_range`, `error`.
- Output layout per run: `runs/<case-id>/<run-id>/{combined.vtm, fluid.stl, centreline.vtp, placement.json, metrics.json, frames/envelope.npz}`; batch writes `runs/report.json` and `runs/report.md`.
- Data is never committed. Aneurisk data path comes from `VSW_DATA` (default `/home/mk/code/jobs/internships/FVD sim/3D-Aneurysm-Segmentation/data`).
- pytest markers: `vmtk` (needs the VMTK env; skipped with a reason if `vsw doctor` would fail on it), `data` (needs `VSW_DATA`). Warp code runs on `cuda:0` when present, else `cpu`; tests never skip for lack of a GPU.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Surface in metres** (bounding-box diagonal < 1.0): `load_surface` raises `UnitsError` naming the `--scale 1000` option; with `scale=1000` it loads. Test in Task 3.
2. **Surface with no open ends and no seed points given**: `prepare_vessel` raises `NoOpenEndsError` naming `--inlet-point/--outlet-point`; with seeds it works. Test in Task 3.
3. **VMTK env missing, or VMTK fails on a mesh**: `BridgeError` carries the worker's message and traceback; the batch records that vessel as `error` and carries on. Tests in Tasks 2 and 10.
4. **Aneurysm point not beside any path** (more than 10 mm from every centreline path, or no opening found along the ray): `PlacementError` with the distance in the message. Test in Task 4.
5. **Stent crossing a side branch**: that patch is labelled a branch opening (label 2), excluded from apposition, and the run still passes. Test in Tasks 5 and 9 (fixture `side_aneurysm_with_branch`).

---

### Task 1: Repo, both environments, `doctor`, test shapes

**Files:**
- Create: `environment.yml`, `environment-vmtk.yml`, `scripts/setup_envs.sh`, `pyproject.toml`, `LICENSE`, `README.md` (stub: what it is, setup, research-only disclaimer), `.gitignore` (`runs/`, `*.egg-info`, `__pycache__/`)
- Create: `src/vsw/__init__.py` (`__version__ = "0.1.0"`), `src/vsw/gpu.py`, `src/vsw/doctor.py`, `src/vsw_vmtk/__init__.py`
- Create: `tests/conftest.py`, `tests/shapes.py`, `tests/test_shapes.py`, `tests/test_doctor.py`
- Copy: the spec and this plan into `docs/superpowers/{specs,plans}/`

**Interfaces:**
- Produces: `vsw.gpu.default_device() -> str` (`"cuda:0"` if `wp.get_cuda_device_count() > 0` else `"cpu"`; calls `wp.init()` once).
- Produces: `vsw.doctor.run_doctor() -> list[tuple[str, bool, str]]` (check name, ok, detail) covering: main-env versions match the pins, Warp device, VMTK python found and `import vmtk.vtkvmtk` works there (uses `vsw.bridge.find_vmtk_python`, Task 2; until Task 2 lands this check reports "bridge not built").
- `tests/conftest.py` also holds the shared helpers later tasks use: `fixed_placement(vessel, device, s_start, s_end) -> Placement` (Task 5, builds a `Placement` directly), `cylinder_points(radius, length, du=0.05, n_v=96) -> (points (n_u,n_v,3), u)` (Task 6), `shift_z(braid, dz) -> Braid` (Task 7), and session fixtures `straight_vessel`, `bent_vessel`, `side_vessel`, `sab_vessel` (each shape prepared once through the bridge, inlet at the z<0 end). Each helper is added in the task that first needs it.
- Produces in `tests/shapes.py` (all open-ended, triangulated, edges ≤ 0.1 mm unless noted, z is the vessel axis):
  - `straight_tube(r=2.0, length=60.0) -> pv.PolyData`, z ∈ [−length/2, length/2], 128 around.
  - `bent_tube(r=1.8, bend_radius=15.0, angle_deg=90.0, straight=10.0) -> pv.PolyData` (straight, quarter-arc, straight; swept circle, 128 around).
  - `side_aneurysm(r=2.0, sac_r=3.0, sac_offset=4.0, sac_z=0.0, length=36.0) -> pv.PolyData`: contour 0 of `min(tube_sdf, sphere_sdf)` on a 0.08 mm `pv.ImageData`, clipped at z = ±length/2 to open the ends. Dome = (0, sac_offset+sac_r, sac_z); neck spans z ∈ sac_z ± 2.236.
  - `side_branch(r=2.0, branch_r=0.8, branch_len=10.0, length=36.0) -> pv.PolyData`: tube plus a +x branch at z=0, same implicit-union method, three open ends.
  - `side_aneurysm_with_branch() -> pv.PolyData`: `side_aneurysm()` (sac on +y at z=0) plus a branch r=0.8, length 10, on +x at z=−4; three open ends.
  - `wide_tube(r=3.0, length=60.0) -> pv.PolyData`.
- `tests/conftest.py`: registers markers `vmtk`, `data`; fixture `vmtk_available` (session) that skips `vmtk`-marked tests with the doctor's reason; fixture `data_dir` that skips `data` tests when `VSW_DATA` is unset or missing.

- [ ] **Step 1:** `git init`, write both environment files with pin reasons as comments, `scripts/setup_envs.sh` (creates/updates `vsw` and `vsw-vmtk`, `pip install --no-deps manifold3d==3.5.5` and `pip install --no-deps -e .` into **both** envs so `python -m vsw_vmtk` resolves in the VMTK env), `pyproject.toml` (packages `vsw` and `vsw_vmtk` under `src/`, console script `vsw = vsw.cli:main`, pytest markers).
- [ ] **Step 2:** Run `bash scripts/setup_envs.sh`. Expected: both envs exist; `conda run -n vsw python -c "import vtk,pyvista,warp,manifold3d;print(vtk.vtkVersion.GetVTKVersion(),pyvista.__version__)"` prints `9.7.2 0.49.x`; `conda run -n vsw-vmtk python -c "from vmtk import vtkvmtk;import vtk;print(vtk.vtkVersion.GetVTKVersion())"` prints `9.2.6`.
- [ ] **Step 3: Write failing tests** `tests/test_shapes.py`:

```python
@pytest.mark.parametrize("make,n_ends", [(straight_tube, 2), (bent_tube, 2), (side_aneurysm, 2), (side_branch, 3),
                                         (side_aneurysm_with_branch, 3), (wide_tube, 2)])
def test_shape_open_ends(make, n_ends):
    s = make()
    assert s.is_all_triangles
    assert count_boundary_loops(s) == n_ends   # helper in tests/shapes.py using connected_components

def test_side_aneurysm_dome_on_surface():
    s = side_aneurysm()
    assert np.min(np.linalg.norm(s.points - [0, 7.0, 0], axis=1)) < 0.1

def test_default_device_is_string():
    assert default_device() in ("cuda:0", "cpu")
```
`tests/test_doctor.py`: `run_doctor()` returns a list whose main-env checks are all ok.
- [ ] **Step 4:** Run `conda run -n vsw pytest tests/test_shapes.py tests/test_doctor.py -v`. Expected: FAIL (modules missing).
- [ ] **Step 5:** Implement `tests/shapes.py`, `vsw/gpu.py`, `vsw/doctor.py`.
- [ ] **Step 6:** Run the same command. Expected: PASS.
- [ ] **Step 7: Commit** `chore: repo, two environments, doctor and test shapes`.

---

### Task 2: The VMTK bridge (`prepare` job)

**Files:**
- Create: `src/vsw_vmtk/__main__.py`, `src/vsw_vmtk/jobs.py`, `src/vsw/bridge.py`
- Test: `tests/test_bridge.py`

**Interfaces:**
- Request folder: `request.json` = `{"job": str, "params": dict, "inputs": {name: file}}` + input `.vtp` files. Response: `response.json` = `{"ok": bool, "outputs": {name: file}, "info": dict, "error": str|null, "traceback": str|null, "versions": {"vtk": str, "vmtk": str}}` + output `.vtp` files. The worker always writes `response.json`, including on exceptions; exit code 0 when it managed to write it.
- Worker entry: `python -I -m vsw_vmtk <request_dir>` (run with the VMTK env's python).
- Jobs in `vsw_vmtk/jobs.py`:
  - `version` → info `{"vtk", "vmtk"}`.
  - `prepare` → inputs `surface`; params `{"cap": bool, "source": [x,y,z], "targets": [[x,y,z], ...], "step": float}`. Caps with `vmtkSurfaceCapper` (`Method="centerpoint"`, `Interactive=0`) when `cap`, then `vmtkCenterlines` (`SeedSelectorName="pointlist"`, `AppendEndPoints=1`, `Resampling=1`, `ResamplingStepLength=step`). Outputs `capped`, `centrelines` (must carry `MaximumInscribedSphereRadius`).
- Main side `vsw/bridge.py`:
  - `class BridgeError(RuntimeError)` with attributes `job: str`, `message: str`, `worker_traceback: str | None`.
  - `find_vmtk_python() -> pathlib.Path`: `VSW_VMTK_PYTHON` if set; else `<conda base>/envs/vsw-vmtk/bin/python` where conda base is derived from `sys.prefix` (`.../envs/vsw` → `...`) or `CONDA_EXE`; raises `BridgeError` naming `scripts/setup_envs.sh` if missing.
  - `run_job(job: str, inputs: dict[str, pv.PolyData], params: dict, timeout: float = 300.0) -> tuple[dict[str, pv.PolyData], dict]` (outputs, info). Uses a `tempfile.TemporaryDirectory`; raises `BridgeError` on non-`ok`, missing response, timeout, or non-zero exit.
- `vsw.doctor` gains the VMTK check via `run_job("version", {}, {})`.
- A `branches` job (VMTK branch split) is deferred to the parent-vessel phase: nothing in this plan uses it.

- [ ] **Step 1: Write failing tests** (all `@pytest.mark.vmtk`):

```python
def test_version_job():
    _, info = run_job("version", {}, {})
    assert info["vtk"] == "9.2.6" and info["vmtk"].startswith("1.5")

def test_prepare_straight_tube():
    s = straight_tube()
    out, info = run_job("prepare", {"surface": s}, {"cap": True, "source": [0, 0, -30], "targets": [[0, 0, 30]], "step": 0.1})
    assert out["capped"].n_open_edges == 0
    cl = out["centrelines"]
    assert cl.n_cells == 1
    assert np.allclose(cl["MaximumInscribedSphereRadius"][50:-50], 2.0, atol=0.03)

def test_worker_error_is_reported():
    with pytest.raises(BridgeError) as e:
        run_job("prepare", {"surface": pv.PolyData()}, {"cap": True, "source": [0, 0, 0], "targets": [[0, 0, 1]], "step": 0.1})
    assert e.value.worker_traceback

def test_missing_env_is_clear(monkeypatch):   # not marked vmtk
    monkeypatch.setenv("VSW_VMTK_PYTHON", "/nonexistent/python")
    with pytest.raises(BridgeError, match="setup_envs.sh"):
        run_job("version", {}, {})
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_bridge.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement worker and bridge as specified.
- [ ] **Step 4:** Run the same command. Expected: PASS; `vsw doctor`-style check `run_doctor()` now all ok.
- [ ] **Step 5: Commit** `feat: VMTK bridge with prepare job`.

---

### Task 3: Loading vessels, open ends, centreline paths

**Files:**
- Create: `src/vsw/vessel.py`
- Test: `tests/test_vessel.py`

**Interfaces:**
- Consumes: `vsw.bridge.run_job`.
- Produces:
  - `class UnitsError(ValueError)`, `class NoOpenEndsError(ValueError)`.
  - `load_surface(path: str | Path, scale: float = 1.0) -> pv.PolyData`: read (PyVista, falling back to meshio), multiply points by `scale`, triangulate, clean; raise `UnitsError` (message contains `--scale 1000`) when bounding-box diagonal < 1.0.
  - `@dataclass(frozen=True) class OpenEnd: centre: np.ndarray; radius: float` (radius = mean distance of loop points to centre).
  - `find_open_ends(surface: pv.PolyData) -> list[OpenEnd]`, sorted by radius, largest first.
  - `@dataclass(frozen=True) class Path: points: np.ndarray (N,3); radius: np.ndarray (N,); s: np.ndarray (N,)` (cumulative arc length from the inlet), with `length -> float`, `point_at(s: float) -> np.ndarray`, `tangent_at(s: float) -> np.ndarray` (unit), `radius_at(s: float) -> float`, `project(p: np.ndarray) -> tuple[float, float]` (arc length of nearest point, distance).
  - `@dataclass class Vessel: surface: pv.PolyData; capped: pv.PolyData; ends: list[OpenEnd]; centrelines: pv.PolyData; paths: list[Path]` (one `Path` per centreline cell, inlet → outlet).
  - `prepare_vessel(surface: pv.PolyData, inlet_near: np.ndarray | None = None, seeds: tuple[np.ndarray, list[np.ndarray]] | None = None, step: float = 0.1) -> Vessel`: inlet = end nearest `inlet_near`, else the largest; targets = the other ends. A surface with no open ends needs `seeds` (source, targets) and is not capped; without them raise `NoOpenEndsError` (message names `--inlet-point/--outlet-point`).

- [ ] **Step 1: Write failing tests:**

```python
def test_open_ends_side_branch():
    ends = find_open_ends(side_branch())
    assert len(ends) == 3
    assert ends[-1].radius == pytest.approx(0.8, abs=0.05)

def test_metres_rejected_then_scaled(tmp_path):
    p = tmp_path / "m.vtp"; straight_tube().scale(0.001).save(p)
    with pytest.raises(UnitsError, match="--scale 1000"):
        load_surface(p)
    assert load_surface(p, scale=1000).length == pytest.approx(straight_tube().length, rel=1e-3)

@pytest.mark.vmtk
def test_prepare_bent_tube_paths():
    v = prepare_vessel(bent_tube())
    assert len(v.paths) == 1
    assert v.paths[0].length == pytest.approx(20 + np.pi * 15 / 2, rel=0.02)
    assert np.median(v.paths[0].radius) == pytest.approx(1.8, abs=0.03)

@pytest.mark.vmtk
def test_closed_surface_needs_seeds():
    closed = straight_tube().fill_holes(100).triangulate()
    with pytest.raises(NoOpenEndsError, match="--inlet-point"):
        prepare_vessel(closed)
    v = prepare_vessel(closed, seeds=(np.array([0, 0, -29.5]), [np.array([0, 0, 29.5])]))
    assert v.paths[0].length > 55

@pytest.mark.vmtk
@pytest.mark.data
def test_aneurisk_0001_matches_reference(data_dir):
    v = prepare_vessel(load_surface(data_dir / "models/0001.vtp"))
    ref = pv.read(data_dir / "centerlines/0001.vtp")
    assert len(v.ends) == 8 and len(v.paths) == 7
    d, _ = cKDTree(ref.points).query(v.centrelines.points)
    assert d.mean() < 0.1
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_vessel.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `vsw/vessel.py`.
- [ ] **Step 4:** Run the same command (with `VSW_DATA` set). Expected: PASS.
- [ ] **Step 5: Commit** `feat: vessel loading, open ends and centreline paths`.

---

### Task 4: Device model and placement

**Files:**
- Create: `src/vsw/device.py`, `src/vsw/placement.py`
- Test: `tests/test_device.py`, `tests/test_placement.py`

**Interfaces:**
- Consumes: `Vessel`, `Path` (Task 3).
- Produces in `device.py`:
  - `RATED_DIAMETERS: tuple[float, ...]` (2.5 … 5.0 step 0.25), `RATED_LENGTHS = (10, 12, 14, 16, 18, 20, 25, 30, 35)`.
  - `@dataclass(frozen=True) class BraidedDevice: diameter: float; length: float; n_wires: int = 48; wire_diameter: float = 0.030; braid_angle_deg: float = 70.0` with
    - `wire_radius -> float` (`wire_diameter / 2`), `rated_envelope_radius -> float` (`diameter / 2 - wire_radius`),
    - `wire_length -> float` (`length / cos(braid_angle)`),
    - `helix_angle(envelope_radius: float) -> float` (radians; `asin(min(1, sin(α0) * envelope_radius / rated_envelope_radius))`),
    - `deployed_length(envelope_radius: float) -> float` (`wire_length * cos(helix_angle(r))`).
- Produces in `placement.py`:
  - `class PlacementError(ValueError)`, `class OutOfDeviceRange(ValueError)` with `reason: str` (`"diameter"` or `"vessel end"` or `"length"`).
  - `@dataclass(frozen=True) class Placement: path_index: int; path: Path; s_start: float; s_end: float; neck_span: tuple[float, float]; device: BraidedDevice; aneurysm_point: np.ndarray`.
  - `choose_path(vessel: Vessel, aneurysm_point: np.ndarray, path_index: int | None = None) -> int`: nearest path by `Path.project`; ties within 0.05 mm → the one with larger median radius after the nearest point; raise `PlacementError` if the nearest distance > 10 mm.
  - `estimate_neck_span(vessel: Vessel, path: Path, aneurysm_point: np.ndarray) -> tuple[float, float]`: algorithm below.
  - `plan_placement(vessel: Vessel, aneurysm_point: np.ndarray, path_index: int | None = None, landing: float = 3.0, device: BraidedDevice | None = None, centre_s: float | None = None) -> Placement`. `centre_s` overrides where the stent is centred (how the app and CLI move it along the path).

Neck span (not determined by the tests alone):
```
s_a = path.project(aneurysm_point).s ; dir_a = component of (aneurysm_point - path.point_at(s_a)) ⟂ tangent, normalised
for s in s_a-15 … s_a+15 step 0.1 (clamped to the path):
    ray from path.point_at(s) along dir_a rotated with the local frame (parallel transport of dir_a along the path)
    h(s) = distance to first hit on vessel.surface (vtkOBBTree / pv.ray_trace); no hit -> inf
opening(s) = h(s) > 1.5 * path.radius_at(s)
span = the contiguous run of opening(s) containing s_a; PlacementError if opening(s_a) is False
```
Sizing: `d_land = 2 * max(path.radius over [s0-landing, s0] ∪ [s1, s1+landing])`; diameter = smallest rated ≥ `d_land` (`OutOfDeviceRange("diameter")` if none or `d_land < 2.5 - 0.25`); `r_env = median(path.radius over the covered span) - wire_radius`; length = smallest rated with `deployed_length(r_env) ≥ (s1 - s0) + 2*landing` (`OutOfDeviceRange("length")` if none); centred on `(s0+s1)/2`; `OutOfDeviceRange("vessel end")` if `s_start < 0` or `s_end > path.length`. A `device` passed in skips sizing but not the end check.

- [ ] **Step 1: Write failing tests:**

```python
def test_device_numbers():
    d = BraidedDevice(4.0, 20.0)
    assert d.wire_length == pytest.approx(58.476, abs=0.01)
    assert d.deployed_length(d.rated_envelope_radius) == pytest.approx(20.0, abs=1e-6)
    assert d.deployed_length(1.735) == pytest.approx(33.35, rel=0.01)

@pytest.mark.vmtk
def test_place_side_aneurysm():
    v = prepare_vessel(side_aneurysm(), inlet_near=np.array([0, 0, -18]))
    p = plan_placement(v, np.array([0, 7.0, 0]))
    assert p.neck_span[0] == pytest.approx(18 - 2.236, abs=0.3)
    assert p.neck_span[1] == pytest.approx(18 + 2.236, abs=0.3)
    assert p.device.diameter in (4.0, 4.25)          # inscribed radius can creep up next to the neck
    assert (p.s_start + p.s_end) / 2 == pytest.approx(18.0, abs=0.3)
    assert p.s_end - p.s_start >= (p.neck_span[1] - p.neck_span[0]) + 6.0 - 1e-6
    moved = plan_placement(v, np.array([0, 7.0, 0]), centre_s=17.0)
    assert (moved.s_start + moved.s_end) / 2 == pytest.approx(17.0, abs=1e-6)

@pytest.mark.vmtk
def test_wide_vessel_out_of_range():
    v = prepare_vessel(side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0), inlet_near=np.array([0, 0, -18]))
    with pytest.raises(OutOfDeviceRange) as e:
        plan_placement(v, np.array([0, 10.0, 0]))
    assert e.value.reason == "diameter"

@pytest.mark.vmtk
def test_aneurysm_near_end_out_of_range():
    v = prepare_vessel(side_aneurysm(sac_z=15.0), inlet_near=np.array([0, 0, -18]))
    with pytest.raises(OutOfDeviceRange) as e:
        plan_placement(v, np.array([0, 7.0, 15.0]))
    assert e.value.reason == "vessel end"

@pytest.mark.vmtk
def test_point_far_from_vessel():
    v = prepare_vessel(straight_tube(), inlet_near=np.array([0, 0, -30]))
    with pytest.raises(PlacementError, match="mm"):
        plan_placement(v, np.array([0, 25.0, 0]))
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_device.py tests/test_placement.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `device.py` and `placement.py`.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: braided device model and automatic placement`.

---

### Task 5: Wall field and GPU expansion

**Files:**
- Create: `src/vsw/field.py`, `src/vsw/deploy.py`
- Test: `tests/test_field.py`, `tests/test_deploy.py`

**Interfaces:**
- Consumes: `Vessel`, `Placement`, `BraidedDevice`, `vsw.gpu.default_device`.
- Produces in `field.py`:
  - `class WallField: __init__(self, capped: pv.PolyData, device: str | None = None)`; attributes `mesh: wp.Mesh`, `device: str`; `signed_distance(self, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]` → `(d (N,), closest (N,3))`, `d < 0` inside, winding-number sign.
  - `@wp.func wall_query(mesh: wp.uint64, p: wp.vec3, max_dist: float) -> wp.vec4` (xyz = closest point, w = signed distance), shared by kernels.
- Produces in `deploy.py`:
  - `FREE, CONTACT, CAPPED = 0, 1, 2`; opening labels `WALL, ANEURYSM_OPENING, BRANCH_OPENING = 0, 1, 2`.
  - `@dataclass class Envelope: u: np.ndarray (n_u,) arc length along the path; n_v: int; centres: np.ndarray (n_u,3); frames: np.ndarray (n_u,2,3)` (parallel-transported unit normals e1,e2) `; points: np.ndarray (n_u,n_v,3)`.
  - `make_envelope(placement: Placement, du: float = 0.05, n_v: int = 96, margin: float = 0.2) -> Envelope`: rows from `s_start - margin*L` to `s_end + margin*L` (clamped to the path), initial radius `min(0.3, 0.5 * min path radius over the rows)`.
  - `@dataclass class ExpansionResult: points: np.ndarray (n_u,n_v,3); state: np.ndarray (n_u,n_v) int8; converged: bool; steps: int; seconds: float; frames: np.ndarray (F,n_u,n_v,3) float32`.
  - `expand(envelope: Envelope, field: WallField, device: BraidedDevice, max_steps: int = 20000, tol: float = 1e-5, frame_every: int = 50) -> ExpansionResult`.
  - `classify_openings(result: ExpansionResult, aneurysm_point: np.ndarray) -> np.ndarray (n_u,n_v) int8`: connected components (4-neighbour, wrapping in v) of `state == CAPPED`; the component with the point nearest `aneurysm_point` → `ANEURYSM_OPENING`, other components → `BRANCH_OPENING`, everything else `WALL`.

Expansion step (all points at once in Warp kernels; force sizes and `dt` are the builder's, the rules are fixed):
```
for each point not CONTACT/CAPPED:
    x += dt * (f_out * radial_unit(x, centre_row) + k_smooth * (mean of 4 neighbours - x))
    q = wall_query(x):  if q.w > -wire_radius: x = q.xyz + (wire_radius) * unit(centre_row_point_on_axis - q.xyz) ; state = CONTACT
    if |x - centre_row| >= rated_envelope_radius: x = centre_row + rated_envelope_radius * radial_unit ; state = CAPPED
stop when max |Δx| < tol over a step (converged = True) or steps == max_steps (converged = False)
```
NaN anywhere → `converged = False` and stop.

- [ ] **Step 1: Write failing tests** (`tests/test_field.py` not vmtk: use a closed `pv.Cylinder(direction=(0,0,1), radius=2, height=40, resolution=128)`; `tests/test_deploy.py` marked `vmtk`, using session fixtures that prepare each shape once):

```python
def test_signed_distance_cylinder():
    f = WallField(pv.Cylinder(direction=(0, 0, 1), radius=2.0, height=40, resolution=128).triangulate())
    pts = np.array([[0, 0, 0], [1.5, 0, 0], [2.5, 0, 0], [0, 0, 19.9]])
    d, _ = f.signed_distance(pts)
    assert d[0] == pytest.approx(-2.0, abs=0.01) and d[1] == pytest.approx(-0.5, abs=0.01)
    assert d[2] == pytest.approx(0.5, abs=0.01) and d[3] == pytest.approx(-0.1, abs=0.01)

def test_straight_tube_all_contact(straight_vessel):
    dev = BraidedDevice(4.5, 20.0)
    r = expand(make_envelope(fixed_placement(straight_vessel, dev, 15, 45)), WallField(straight_vessel.capped), dev)
    assert r.converged
    core = r.state[20:-20]
    assert (core == CONTACT).mean() > 0.99
    rad = np.linalg.norm(r.points[20:-20, :, :2], axis=-1)
    assert rad.min() > 1.975 and rad.max() < 1.990
    d, _ = WallField(straight_vessel.capped).signed_distance(r.points.reshape(-1, 3))
    assert d.max() <= -dev.wire_radius + 0.002

def test_bent_tube_no_penetration(bent_vessel): ...   # D 4.0 device over the arc: d.max() <= -0.015 + 0.002, CONTACT fraction > 0.99, converged

def test_side_aneurysm_opening(side_vessel):
    dev = BraidedDevice(4.5, 12.0)
    r = expand(make_envelope(fixed_placement(side_vessel, dev, 12, 24)), WallField(side_vessel.capped), dev)
    lab = classify_openings(r, np.array([0, 7.0, 0]))
    z = r.points[..., 2]
    assert (lab[(np.abs(z) < 1.5) & (r.points[..., 1] > 1.9)] == ANEURYSM_OPENING).all()
    assert (lab[np.abs(z) > 3.0] == WALL).all()

def test_branch_and_aneurysm_openings(sab_vessel):   # side_aneurysm_with_branch, inlet near (0,0,-18)
    dev = BraidedDevice(4.5, 14.0)
    r = expand(make_envelope(fixed_placement(sab_vessel, dev, 10, 26)), WallField(sab_vessel.capped), dev)
    assert r.converged
    lab = classify_openings(r, np.array([0, 7.0, 0]))
    p = r.points
    assert (lab[(np.abs(p[..., 2] + 4) < 0.4) & (p[..., 0] > 1.9)] == BRANCH_OPENING).all()
    assert (lab[(np.abs(p[..., 2]) < 1.5) & (p[..., 1] > 1.9)] == ANEURYSM_OPENING).all()
```
`fixed_placement(vessel, device, s_start, s_end)` is a test helper in `tests/conftest.py` building a `Placement` directly (bypasses sizing).
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_field.py tests/test_deploy.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `field.py`, then `deploy.py`.
- [ ] **Step 4:** Run the same command. Expected: PASS. Note seconds per expansion in the commit message.
- [ ] **Step 5: Commit** `feat: GPU expansion against winding-number wall distance`.

---

### Task 6: Laying the braid

**Files:**
- Create: `src/vsw/braid.py`
- Test: `tests/test_braid.py`

**Interfaces:**
- Consumes: `Envelope`, `ExpansionResult` (only `points`), `BraidedDevice`.
- Produces:
  - `@dataclass class Braid: wires: list[np.ndarray]` (each (M,3), wire centre lines) `; uv: list[np.ndarray]` (each (M,2): row coordinate u as fractional row index, v in radians) `; direction: np.ndarray (n_wires,) of ±1; design_length: float; u_start: float`.
  - `lay_braid(points: np.ndarray (n_u,n_v,3), u: np.ndarray (n_u,), device: BraidedDevice, u_start: float, ds: float = 0.005) -> Braid`. Raises `BraidError` if a wire runs off the last envelope row before reaching `wire_length`.

Algorithm (fixed; integrate in 3D metric so wire length is conserved):
```
wires k = 0..n-1: direction +1 for k < n/2 else -1; start v_k = 2π (k mod n/2) / (n/2); start u = u_start
step until accumulated 3D length == device.wire_length:
    X(u,v) = bilinear interpolation of points (periodic in v)
    e_u = ∂X/∂u, e_v = ∂X/∂v (finite differences on the grid); r_local = |e_v|
    α = device.helix_angle(r_local)
    du = cos α * ds / |e_u| ; dv = direction * sin α * ds / |e_v|
    (u, v) += (du, dv); append X(u, v)
```
- [ ] **Step 1: Write failing tests** (pure numpy; build an analytic cylinder envelope with helper `cylinder_points(radius, length, du=0.05, n_v=96)` in `tests/conftest.py`):

```python
def test_braid_rated_cylinder():
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(dev.rated_envelope_radius, 30.0)
    b = lay_braid(pts, u, dev, u_start=0.0)
    assert len(b.wires) == 48
    lengths = [np.linalg.norm(np.diff(w, axis=0), axis=1).sum() for w in b.wires]
    assert np.allclose(lengths, dev.wire_length, rtol=0.01)
    z = np.concatenate(b.wires)[:, 2]
    assert z.max() - z.min() == pytest.approx(20.0, rel=0.01)
    t = np.diff(b.wires[0], axis=0); ang = np.degrees(np.arccos(np.abs(t[:, 2]) / np.linalg.norm(t, axis=1)))
    assert np.median(ang) == pytest.approx(70.0, abs=1.0)

def test_braid_lengthens_in_narrow_vessel():
    dev = BraidedDevice(4.0, 20.0)
    pts, u = cylinder_points(1.735, 50.0)
    z = np.concatenate(lay_braid(pts, u, dev, 0.0).wires)[:, 2]
    assert z.max() - z.min() == pytest.approx(33.35, rel=0.02)

def test_braid_runs_off_envelope():
    pts, u = cylinder_points(1.735, 20.0)
    with pytest.raises(BraidError):
        lay_braid(pts, u, BraidedDevice(4.0, 20.0), 0.0)
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_braid.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `braid.py`.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: lay braid with conserved wire length`.

---

### Task 7: Wire tubes, combined model, sealed fluid solid

**Files:**
- Create: `src/vsw/export.py`
- Test: `tests/test_export.py`

**Interfaces:**
- Consumes: `Braid`, `BraidedDevice`, capped vessel (`pv.PolyData`).
- Produces:
  - `wire_tube(centreline: np.ndarray (M,3), radius: float, n_sides: int = 8) -> pv.PolyData`: closed tube swept with parallel-transport frames, end caps fanned to the end points; caps wound so the mesh is consistently oriented (outward); never `vtkTubeFilter`.
  - `stent_mesh(braid: Braid, device: BraidedDevice) -> pv.PolyData` (all tubes appended; each tube closed).
  - `write_combined(path: Path, vessel_surface: pv.PolyData, stent: pv.PolyData) -> None` (`pv.MultiBlock` with blocks named `"vessel"`, `"stent"`, saved as `.vtm`).
  - `class FluidError(RuntimeError)`.
  - `fluid_solid(capped: pv.PolyData, braid: Braid, device: BraidedDevice) -> pv.PolyData`: manifold3d — `Manifold(Mesh(vert_properties=float32, tri_verts=uint32))` for the capped vessel and for each `wire_tube`; if a mesh comes back with negative volume or non-`NoError` status, retry with reversed winding, then raise `FluidError` with the status; result = vessel − `Manifold.batch_boolean(wires, OpType.Add)`.
  - `mesh_report(mesh: pv.PolyData) -> dict` → `{"open_edges": int, "manifold": bool, "bodies": int, "volume": float}` (`bodies` via `split_bodies().n_blocks`).

- [ ] **Step 1: Write failing tests:**

```python
def test_wire_tube_closed_and_right_volume():
    s = np.linspace(0, 1, 2000)
    c = np.c_[np.cos(6 * np.pi * s), np.sin(6 * np.pi * s), -15 + 30 * s]
    t = wire_tube(c, 0.015)
    rep = mesh_report(t)
    assert rep["open_edges"] == 0 and rep["manifold"] and rep["bodies"] == 1
    length = np.linalg.norm(np.diff(c, axis=0), axis=1).sum()
    assert rep["volume"] == pytest.approx(length * np.pi * 0.015**2 * (8 / (2*np.pi)) * np.sin(2*np.pi/8), rel=0.02)

def test_fluid_solid_straight(tmp_path):
    dev = BraidedDevice(4.0, 20.0)
    vessel = pv.Cylinder(direction=(0, 0, 1), radius=2.0, height=40, resolution=128).triangulate()
    pts, u = cylinder_points(dev.rated_envelope_radius - 0.0006, 30.0)   # just inside the facets
    b = lay_braid(pts, u, dev, 0.0); b = shift_z(b, -10.0)               # conftest helper: centre the 20 mm braid on z=0
    f = fluid_solid(vessel, b, dev)
    rep = mesh_report(f)
    assert rep["open_edges"] == 0 and rep["manifold"] and rep["bodies"] == 1
    wires_vol = sum(mesh_report(wire_tube(w, dev.wire_radius))["volume"] for w in b.wires)
    assert vessel.volume - rep["volume"] == pytest.approx(wires_vol, rel=0.15)  # overlaps at crossings make the union smaller

def test_combined_has_two_blocks(tmp_path): ...  # write_combined then pv.read: keys == ["vessel", "stent"]
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_export.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `export.py`.
- [ ] **Step 4:** Run the same command. Expected: PASS (nanobind "leaked" lines at exit are expected noise).
- [ ] **Step 5: Commit** `feat: wire tubes, combined model and sealed fluid solid`.

---

### Task 8: Checks and metal coverage

**Files:**
- Create: `src/vsw/checks.py`
- Test: `tests/test_checks.py`

**Interfaces:**
- Consumes: `Braid`, `BraidedDevice`, `WallField`, `ExpansionResult`, opening labels (Task 5), `mesh_report` (Task 7).
- Produces:
  - `@dataclass(frozen=True) class Check: name: str; passed: bool; value: float; limit: float; detail: str = ""`.
  - `check_no_penetration(braid, field, device, tol=0.005) -> Check` — value = max over all wire points of `d + wire_radius`.
  - `check_apposition(braid, field, device, labels, limit=0.1) -> Check` — wire points whose (u,v) falls on a `WALL` label cell; value = max of `-d - wire_radius`; detail reports the fraction of wire points over openings.
  - `check_wire_lengths(braid, device, rtol=0.01) -> Check` — value = max |L_i / wire_length − 1|.
  - `check_spacing(braid, n_samples=50, limit=1.5) -> Check` — at `n_samples` u-rows spread over the braid, per direction, sort the wires' v (mod 2π), value = max over rows of (max gap / median gap).
  - `check_converged(result: ExpansionResult) -> Check` (value = steps, limit = max_steps; fails on `converged=False` or any NaN).
  - `check_outputs(stent: pv.PolyData, fluid: pv.PolyData | None, fluid_error: str | None) -> Check` — every tube body closed; fluid open_edges 0, manifold, 1 body; fails with `fluid_error` as detail when the boolean failed.
  - `metal_coverage(braid, points, labels, device, sample=0.01) -> float | None` — sample the `ANEURYSM_OPENING` cells' surface (from `points`) on a ~`sample`-mm grid; covered if the nearest wire centre-line point (KD-tree over wires resampled at ≤ 0.005 mm) is within `wire_radius`; returns covered/total, `None` if no opening.

- [ ] **Step 1: Write failing tests** (mostly on the analytic cylinder from Task 6/7, so no VMTK needed):

```python
def test_clean_braid_passes(cyl):          # fixture: rated braid in pv.Cylinder r=2.0, WallField, all-WALL labels
    b, f, dev, labels = cyl
    assert check_no_penetration(b, f, dev).passed
    assert check_apposition(b, f, dev, labels).passed
    assert check_wire_lengths(b, dev).passed and check_spacing(b).passed

def test_penetration_detected(cyl):
    b, f, dev, _ = cyl
    b.wires[3][100] *= np.array([1.02, 1.02, 1.0])   # push one point ~0.04 mm out radially
    c = check_no_penetration(b, f, dev)
    assert not c.passed and c.value > 0.02

def test_floating_wire_detected(cyl):
    b, f, dev, labels = cyl
    b.wires[5][:, :2] *= 0.85                          # whole wire pulled 0.3 mm inward
    assert not check_apposition(b, f, dev, labels).passed

def test_stretched_wire_detected(cyl):
    b, f, dev, _ = cyl
    b.wires[0] = b.wires[0] * np.array([1, 1, 1.05])
    assert not check_wire_lengths(b, dev).passed

def test_coverage_rated_cylinder(cyl_all_opening):   # same braid, every cell labelled ANEURYSM_OPENING
    b, points, labels, dev = cyl_all_opening
    assert metal_coverage(b, points, labels, dev) == pytest.approx(0.309, abs=0.03)
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_checks.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `checks.py`.
- [ ] **Step 4:** Run the same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat: deployment checks and metal coverage`.

---

### Task 9: One-vessel pipeline and `vsw deploy`

**Files:**
- Create: `src/vsw/pipeline.py`, `src/vsw/cli.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: everything above; `run_doctor` for `vsw doctor`.
- Produces:
  - `@dataclass class RunResult: case_id: str; run_dir: Path | None; category: str; passed: bool; metrics: dict`.
  - `deploy_case(surface_path: Path, aneurysm_point: np.ndarray, out_root: Path, case_id: str | None = None, inlet_near: np.ndarray | None = None, path_index: int | None = None, device: BraidedDevice | None = None, scale: float = 1.0, seeds=None) -> RunResult`. `case_id` defaults to the file stem; `run_id` = UTC `YYYYmmdd-HHMMSS`. Flow: load → prepare → place → envelope → expand → classify openings → braid → stent mesh → fluid (catch `FluidError`) → checks → coverage → write all outputs. `OutOfDeviceRange` → category `out_of_device_range` (metrics written, no meshes); any other exception → category `error` with message + traceback in `metrics.json`; never raises.
  - `metrics.json` keys: `case_id, run_id, category, passed, checks: [{name, passed, value, limit, detail}], openings: {aneurysm_cells, branch_cells}, device: {diameter, length, n_wires, wire_diameter, braid_angle_deg}, placement: {path_index, s_start, s_end, neck_span, aneurysm_point}, coverage, timings: {prepare, place, expand, braid, export, checks, total}, versions: {vsw, vtk, pyvista, warp, manifold3d, vmtk_env: {vtk, vmtk}, git_commit}`, plus `error`/`traceback` when relevant.
  - `frames/envelope.npz`: `frames` (F,n_u,n_v,3) float32, `state` final.
  - `cli.main(argv: list[str] | None = None) -> int` with subcommands:
    - `vsw doctor` → prints each check; exit 0 iff all ok.
    - `vsw deploy SURFACE --aneurysm X,Y,Z [--inlet-near X,Y,Z] [--inlet-point X,Y,Z --outlet-point X,Y,Z ...] [--path N] [--centre S] [--diameter D --length L] [--scale S] [--out runs]` → prints category, checks and run folder; exit 0 passed, 1 failed checks, 2 out of device range, 3 error.

- [ ] **Step 1: Write failing tests** (`vmtk`):

```python
def test_deploy_side_aneurysm_end_to_end(tmp_path):
    src = tmp_path / "side.vtp"; side_aneurysm().save(src)
    code = main(["deploy", str(src), "--aneurysm", "0,7,0", "--inlet-near", "0,0,-18", "--out", str(tmp_path / "runs")])
    assert code == 0
    run = next((tmp_path / "runs" / "side").iterdir())
    for f in ["combined.vtm", "fluid.stl", "centreline.vtp", "placement.json", "metrics.json", "frames/envelope.npz"]:
        assert (run / f).exists()
    m = json.loads((run / "metrics.json").read_text())
    assert m["category"] == "passed" and 0.2 < m["coverage"] < 0.4
    assert pv.read(run / "fluid.stl").n_open_edges == 0

def test_deploy_across_side_branch_passes(tmp_path):
    src = tmp_path / "sab.vtp"; side_aneurysm_with_branch().save(src)
    code = main(["deploy", str(src), "--aneurysm", "0,7,0", "--inlet-near", "0,0,-18",
                 "--length", "14", "--diameter", "4.0", "--out", str(tmp_path / "runs")])
    assert code == 0
    m = json.loads(next((tmp_path / "runs" / "sab").glob("*/metrics.json")).read_text())
    assert all(c["passed"] for c in m["checks"]) and m["openings"]["branch_cells"] > 0

def test_out_of_range_category(tmp_path):
    src = tmp_path / "wide.vtp"; side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0).save(src)
    assert main(["deploy", str(src), "--aneurysm", "0,10,0", "--inlet-near", "0,0,-18", "--out", str(tmp_path)]) == 2

def test_error_never_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("VSW_VMTK_PYTHON", "/nonexistent/python")
    src = tmp_path / "s.vtp"; side_aneurysm().save(src)
    r = deploy_case(src, np.array([0, 7.0, 0]), tmp_path)
    assert r.category == "error" and "setup_envs.sh" in r.metrics["error"]
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_pipeline.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `pipeline.py` and `cli.py` (and `side_aneurysm_with_branch` in `tests/shapes.py`).
- [ ] **Step 4:** Run the same command. Expected: PASS. Then run the whole suite: `conda run -n vsw pytest -v`. Expected: all PASS.
- [ ] **Step 5: Commit** `feat: deploy_case pipeline and vsw deploy/doctor CLI`.

---

### Task 10: Aneurysm points, `vsw points`, `vsw batch` and the report

**Files:**
- Create: `src/vsw/aneurysm.py`, `src/vsw/batch.py`; modify `src/vsw/cli.py`
- Test: `tests/test_aneurysm.py`, `tests/test_batch.py`

**Interfaces:**
- Consumes: `Vessel`, `deploy_case`, `RunResult`.
- Produces:
  - `class NoAneurysmFound(ValueError)`.
  - `guess_aneurysm_point(vessel: Vessel) -> np.ndarray`: for each surface point, `excess = (distance to nearest centreline point − that point's inscribed radius) / inscribed radius`; ignore points within 2 × radius of any open end; smooth `excess` over 1-ring neighbours twice; return the surface point of max smoothed excess; raise `NoAneurysmFound` if the max is < 0.5.
  - Points CSV columns: `case_id,x,y,z,source,inlet_x,inlet_y,inlet_z` (`source` ∈ `guess|checked|override`; inlet columns optional/empty).
  - `vsw points MODELS_DIR --out DIR` → `DIR/guesses.csv` and `DIR/<case>.png` (off-screen render: vessel, red sphere at the guess, labelled case id) for a human/agent to review.
  - `@dataclass class BatchReport: total: int; counts: dict[str, int]; pass_rate: float; rows: list[dict]` (`case_id, category, failing_checks, coverage, seconds, run_dir`).
  - `run_batch(models_dir: Path, points_csv: Path, out_root: Path) -> BatchReport`: every `*.vtp|*.stl|*.obj|*.vtk` in `models_dir` is a case; a case missing from the CSV → `error` ("no aneurysm point"); writes `out_root/report.json` and `out_root/report.md` (summary line `passed N / total T (P%)`, counts per category, table sorted failures first). `pass_rate = counts["passed"] / total`.
  - `vsw batch MODELS_DIR --points CSV --out runs` → exit 0 unless the batch itself crashed.

- [ ] **Step 1: Write failing tests:**

```python
@pytest.mark.vmtk
def test_guess_side_aneurysm():
    v = prepare_vessel(side_aneurysm(), inlet_near=np.array([0, 0, -18]))
    assert np.linalg.norm(guess_aneurysm_point(v) - [0, 7.0, 0]) < 1.0

@pytest.mark.vmtk
def test_no_aneurysm_in_straight_tube():
    with pytest.raises(NoAneurysmFound):
        guess_aneurysm_point(prepare_vessel(straight_tube(), inlet_near=np.array([0, 0, -30])))

@pytest.mark.vmtk
def test_batch_counts_everything(tmp_path):
    models = tmp_path / "models"; models.mkdir()
    side_aneurysm().save(models / "a_side.vtp")
    side_aneurysm(r=3.0, sac_r=4.0, sac_offset=6.0).save(models / "b_wide.vtp")
    straight_tube().save(models / "c_nopoint.vtp")
    csv = tmp_path / "points.csv"
    csv.write_text("case_id,x,y,z,source,inlet_x,inlet_y,inlet_z\n"
                   "a_side,0,7,0,checked,0,0,-18\n"
                   "b_wide,0,10,0,checked,0,0,-18\n")
    r = run_batch(models, csv, tmp_path / "runs")
    assert r.total == 3
    assert r.counts == {"passed": 1, "failed": 0, "out_of_device_range": 1, "error": 1}
    assert r.pass_rate == pytest.approx(1 / 3)
    assert "passed 1 / total 3" in (tmp_path / "runs" / "report.md").read_text()
```
- [ ] **Step 2:** Run `conda run -n vsw pytest tests/test_aneurysm.py tests/test_batch.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `aneurysm.py`, `batch.py`, CLI subcommands.
- [ ] **Step 4:** Run the same command. Expected: PASS. Full suite `conda run -n vsw pytest -v`: all PASS.
- [ ] **Step 5: Commit** `feat: aneurysm point guesses, batch runner and pass-rate report`.

---

### Task 11: Run on the Aneurisk set and publish the numbers in the README

**Files:**
- Create: `data/aneurisk_points.csv` (coordinates only; no Aneurisk geometry)
- Modify: `README.md`

- [ ] **Step 1:** Run `conda run -n vsw vsw points "$VSW_DATA/models" --out runs/points`. Expected: `runs/points/guesses.csv` with one row per model (103) and one PNG each; cases where the guess failed are listed with the error.
- [ ] **Step 2:** Review every PNG. For each wrong or missing guess, pick the dome point (e.g. by loading the model in PyVista and reading a surface point on the sac) and record it with `source=override`; correct guesses get `source=checked`. Save as `data/aneurisk_points.csv`. Record in the commit message how many guesses were right.
- [ ] **Step 3:** Run `conda run -n vsw vsw batch "$VSW_DATA/models" --points data/aneurisk_points.csv --out runs/aneurisk`. Expected: `runs/aneurisk/report.md` exists and `total` = number of model files (103).
- [ ] **Step 4:** For each `failed` or `error` case, read its `metrics.json`; group failures by failing check. Do not change thresholds to raise the pass rate; fixes to code go through their owning task's tests (add a regression test reproducing the failure on a synthetic shape where possible, otherwise a `data`-marked test on that case).
- [ ] **Step 5:** Update `README.md`: what the project does, both-environment setup (`bash scripts/setup_envs.sh`, `vsw doctor`), `vsw deploy` example, the pass-rate line and category counts copied from `report.md`, median deployment time, the research-only disclaimer, and credits (Paliwal 2016 VSW; VMTK; Aneurisk).
- [ ] **Step 6:** Run the full suite once more: `conda run -n vsw pytest -v`. Expected: all PASS.
- [ ] **Step 7: Commit** `docs: Aneurisk batch results and README`.
