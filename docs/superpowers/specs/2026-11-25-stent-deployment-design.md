# Virtual flow-diverter deployment: rebuild design

Date: 2026-11-25. Status: approved 2026-11-25; amended the same day for Qt6 + native Wayland
(two environments, owner's choice).
This file sits in `3D-Aneurysm-Segmentation` for now; it moves into the new repo when that is created.

## Intent

Finish what the FVD sim internship (Paliwal 2016 Virtual Stenting Workflow; old app in
`FVD sim/FD-Deployment_Algorithm`) never reached: a braided flow diverter deployed inside a
patient vessel, so that the vessel and the stent come out as one model that is correct and that
works on any vessel, not only the one it was tuned on.

Why: something to show employers (the owner targets graduate software / AI / cloud roles), and to
finish the work for its own sake. It is a full rebuild on a new core, not a patch of the old code.

The old work stalled at fitting the stent to the wall. Its expansion loop
(`FVD sim/simplex_mesh.py:678`) measured each point's distance to the wall one at a time in Python
and only knew the distance, not which side of the wall a point was on, so points could pass through
the wall.

## Goals

1. Load a vessel surface, including vessels from outside the Aneurisk set (STL, VTP, OBJ, VTK).
2. Find its centrelines automatically with VMTK.
3. Place a braided flow diverter (Pipeline-like) across the aneurysm opening automatically; the user
   can move it.
4. Expand it on the GPU until it sits against the wall, then lay the braid onto the expanded shape.
5. Save, per deployment, both:
   - vessel and stent as two clean meshes in one file;
   - one sealed solid: the inside of the vessel with the wires cut out (the fluid domain a flow
     simulation would need later).
6. Measure and check each result automatically (checks below), and run on all ~100 Aneurisk vessels
   to report a pass rate.
7. A desktop app (Qt6 via PySide6) to do all of this interactively, with a matching command-line tool.

## Non-goals (for now)

- Blood-flow simulation, and the owner's dissertation solver. The sealed solid exists so this can be
  added later; nothing uses it yet.
- Laser-cut stents (Enterprise) and Silk: after the braided one works.
- A website: a static results site may come later (see Later phases); the output layout must allow it.
- Clinical use. Research/educational disclaimer as in the old README.

## Anti-goals (a failure even if it "works")

- Any wire passing through the vessel wall.
- Wires floating in the middle of the vessel away from the wall (outside the aneurysm opening).
- A braid that is visibly stretched or bunched up (wire lengths not preserved).
- Tuned to a handful of vessels: a pass rate that is quietly computed on a hand-picked subset.
- An install with manual steps or pins that are not written down and scripted. (Two environments are
  accepted, see Constraints, but one script must create both and a `doctor` command must check them.)
- Loose file handoffs between programs: the VMTK side is reached only through one tested interface.

## Constraints

- **Licence:** GPLv3 (old internship code is GPLv3; the owner wrote 37 of its 39 commits, so carrying
  pieces over is fine).
- **Repo:** new repo on the owner's own GitHub account.
- **Machine:** Linux, GNOME on Wayland, NVIDIA RTX 5090 (32 GB, sm_120), conda installed.
- **Desktop:** Ubuntu 26.04, GNOME on **native Wayland**. The app must run as a native Wayland window
  (owner's requirement), not through XWayland.
- **Two conda environments, conda-forge only except `manifold3d`** (PyPI only; `pip install --no-deps`,
  its only dependency is numpy). Never install VTK or PyVista from pip. All of the below was verified
  by throwaway tests on 2026-11-25 (envs `vsw-spike`, `vsw-wl`; scripts in the session scratchpad):
  - **Main env `vsw`** (app + all stent code): Python 3.12, VTK 9.7.2, PyVista 0.49, pyvistaqt 0.14,
    **PySide6 6.12 (Qt6)**, Warp 1.19, SciPy, manifold3d 3.5. Tested: a pyvistaqt window opens as a
    native Wayland window on the NVIDIA GPU and exits cleanly; Warp runs on the 5090; manifold3d
    subtracts a 48-wire, 30 µm braid from a 4 mm tube in ~3 s, removing exactly the expected volume,
    watertight, manifold, one body (it prints harmless nanobind "leaked" warnings at exit).
  - **VMTK env `vsw-vmtk`** (VMTK only): Python 3.11, VMTK 1.5.0, VTK 9.2.6, numpy < 2. VMTK is only
    built for VTK 9.2.6, which cannot draw into a native Wayland window (fails with an X `BadWindow`
    error) and clashes with PyVista ≥ 0.45 (needs VTK ≥ 9.3.1; conda does not catch it, PyVista
    fails at import: the "environment collision" the old project hit). Hence the split. The VMTK env
    has no Qt, PyVista or GUI code.
  - **The bridge:** the main env runs the VMTK env's Python as a child process with a request folder
    (input `.vtp` files + `request.json`) and gets a response folder back (output `.vtp` files +
    `response.json`, including errors). Tested: VTK 9.7 files read in VTK 9.2 and back with arrays
    intact; capping + centrelines on Aneurisk 0001 took 2.4 s for the whole round trip, and the
    centrelines matched Aneurisk's to 0.029 mm mean.
  - One script creates both environments; `vsw doctor` checks both (versions, VMTK import, GPU,
    Wayland window) and prints what is wrong.
  - Each environment file records its pins with the reason next to them.
- **Inside/outside on the GPU must use winding numbers.** On the VMTK-capped vessel, Warp's
  normal-based sign (`mesh_query_point_sign_normal`) called 86–107 of 9,601 centreline points
  "outside", even after making normals consistent, because the caps meet the wall at a sharp edge.
  `mesh_query_point_sign_winding_number` got all 9,601 right. This is exactly the failure that let
  wires through the wall in the old code.
- **Data:** Aneurisk models (103 surfaces) and centrelines live in
  `3D-Aneurysm-Segmentation/data/{models,centerlines}`. Do not commit them to the repo; point to them
  by a configured path.
- **Units:** millimetres throughout.

## Approaches considered

### How people see and use it
- A. Pipeline plus a static results website. Lowest risk; visitors can only look.
- B. Interactive web app with a GPU server. Most impressive; needs paid hosting; ~40% more work.
- **C. Rebuilt desktop app on the new core: chosen by the owner**, because they want to load and work
  on their own vessels. Static site (A) kept possible for later by writing every run to a fixed
  output layout.

### How VMTK fits in
- 1. One environment, VMTK imported directly. Works (tested), but ties the whole project to VTK
  9.2.6 / PyVista 0.44 / Python 3.11, and the 3D view only runs through XWayland.
- **2. VMTK in its own environment behind one tested bridge: chosen by the owner** for native
  Wayland. Only capping, centrelines, branch split (and later the parent-vessel rebuild) live there;
  everything else gets current libraries. Costs a second environment and ~0.5–1 s of process start
  per call; the old app's fragility came from loose temp-file handoffs, which the single bridge with
  its own tests replaces.
- 3. Replace VMTK with own code. Too much risk for the main goal (parent-vessel rebuild especially).

### How the aneurysm is handled
- **First version: the user clicks the aneurysm once, and nothing is rebuilt: chosen.** The click
  tells the app where to place the stent. The stent cannot bulge into the sac because it will not
  open past its rated diameter (as with real devices). The aneurysm opening is taken to be where the
  wires do not touch the wall, and metal coverage is measured over that area.
- **Second phase: a separate parent-vessel rebuild module** (below). Chosen order: after deployment
  works, so deployment is never blocked on the riskiest part. In the test, the old VMTK-tutorial
  scripts failed on all three vessels tried: a crash on 0040 (index error in
  `paralleltransportvoronoidiagram.py`), a rebuild that lost the whole downstream vessel on 0001,
  and an automatic aneurysm guess that landed on a vessel bend on 0076.

## Design

### Package layout (single repo, Python package, placeholder name `vsw`)

| Part | Does |
|---|---|
| `vsw.vessel` | Load any surface PyVista/meshio reads; clean and triangulate; find open ends (boundary loops); asks the VMTK bridge for capping, centrelines (seeds from the open ends) and branch split. |
| `vsw.bridge` | Main-env side of the bridge: writes requests, runs the VMTK env's Python, reads responses, raises clear errors (missing env, VMTK failure, timeout). |
| `vsw_vmtk` | Separate small package that runs **only in the VMTK env**: one command per VMTK job (`cap`, `centrelines`, `branches`; later `parentvessel`). Imports only VTK 9.2, VMTK, numpy, stdlib. |
| `vsw.field` | Signed distance to the vessel wall (negative inside) for many points at once on the GPU, from the capped vessel, with winding-number inside/outside. |
| `vsw.stent` | Braided device definitions (wire count, wire diameter, braid angle, rated diameters and lengths) and sizing from the vessel. |
| `vsw.deploy` | Placement along the centreline and the GPU expansion. |
| `vsw.braid` | Lays the wires onto the expanded surface. |
| `vsw.export` | The two outputs plus measurements. |
| `vsw.checks` | The automatic checks and pass/fail per run. |
| `vsw.batch` | Runs everything over a folder of vessels and writes the pass-rate report. |
| `vsw.cli` | Command-line tool for one vessel or a batch. |
| `vsw.app` | PySide6 (Qt6) + pyvistaqt desktop app. Only calls the library; no algorithm code in the GUI. |
| `vsw.parentvessel` | Phase 2 (below). |

The library never imports Qt, so it runs headless for the batch and CI.

### Vessel preparation (verified in the test)
- Open ends = connected boundary loops of the surface. Inlet = the largest opening; the rest are
  outlets. The user can change this in the app. On 3 Aneurisk vessels the largest opening matched
  Aneurisk's inlet.
- Cap with `vmtkSurfaceCapper` (centerpoint), then `vmtkCenterlines` with `pointlist` seeds at the
  opening centres, resampled at 0.1 mm. In the test this ran in 2–3 s per vessel and matched
  Aneurisk's centrelines to ~0.05 mm mean / p95 on ~1.6 mm-radius vessels.
- A surface with no open ends (already capped) needs the user to click inlet/outlets; the CLI takes
  them as arguments.
- Gotcha found in the test: PyVista `connectivity()` on the boundary-edge lines grouped points
  wrongly (seen on 0.44). Group boundary loops by graph connected components on the edge lines.

### Placement
- Input: the aneurysm point (clicked in the app, or given to the CLI). Phase 1 ships no automatic
  aneurysm finder; the batch over Aneurisk needs one point per vessel, so the builder provides a
  simple heuristic plus a small hand-checked list of points for the Aneurisk set (see Left to the
  builder).
- Parent path = the centreline path passing closest to the aneurysm point. For an aneurysm at a
  branch point, that picks the path into one daughter vessel (default: the wider one; my call); the
  user can switch to another path in the app or with a CLI option.
- The stent is centred on the opening along that path, and long enough to cover the opening plus a
  landing zone on each side (default 3 mm each side, my call).
- Sizing: nominal diameter = the next rated size at or above the largest parent-vessel diameter in
  the two landing zones (my call; rated sizes 2.5–5.0 mm in 0.25 mm steps, lengths 10–35 mm, close to
  the Pipeline range).
- The app shows the planned stent along the centreline before deploying; the user can slide it along
  the path and change the size.

### Expansion (the core that failed before)
- Start from a crimped cylinder (deformable surface mesh, in the spirit of Paliwal's simplex mesh)
  around the parent-vessel centreline segment.
- Each step, for every point at once on the GPU (Warp; JAX acceptable):
  outward expansion force, plus smoothing that keeps the surface regular, plus a wall constraint from
  the signed distance field: a point may never reach the wall side of the field (distance clamped at
  wire radius from the wall), and it stops pushing once in contact.
- Each point also stops at the stent's rated radius from the centreline, which is what keeps it from
  bulging into the sac in phase 1.
- Ends when movement falls below a tolerance or a step limit is hit (a run that hits the limit fails
  its checks rather than being silently accepted).
- Record frames so the app can replay the expansion.
- Because the distance field knows inside from outside, penetration is detectable and preventable,
  unlike the old loop.

### Laying the braid
- Wires follow helices on the expanded surface, half clockwise and half counter-clockwise, defined in
  the surface's (along-centreline, around) coordinates.
- Wire length is conserved: a braid that opens less than its rated diameter gets longer, as real
  braided devices do (foreshortening in reverse). The builder chooses the mapping; the check below
  holds it to account.
- Wires are offset outward so their surface touches the wall rather than their centre line.
- Default device (my call, Pipeline-like): 48 wires, 0.030 mm diameter.

### Outputs (fixed layout so a static site can be built later)
```
runs/<vessel-id>/<run-id>/
  combined.vtm        # two blocks: "vessel", "stent" (clean, closed wire tubes)
  fluid.stl           # sealed solid: vessel interior minus wires, watertight
  centreline.vtp, placement.json
  metrics.json        # measurements + check results + timings + versions
  frames/             # expansion replay
runs/report.json, runs/report.md   # batch pass rate and per-vessel table
```
- The sealed solid uses `manifold3d` (verified above). The builder builds wire tubes and the capped
  vessel as manifold meshes and subtracts the union of the wires; a narrow-band voxel route is only a
  fallback. The result must pass the watertight check below.

### Checks (pass/fail per run)
- **No penetration:** every wire surface point is inside the vessel (signed distance ≤ small
  tolerance, default 5 µm).
- **Apposition:** wherever the wall is within the stent's rated radius, wires sit within 0.1 mm of
  it (default; my call). Places where the wall is out of reach are *openings*: the aneurysm opening
  (the opening region connected to the aneurysm point) and any side-branch openings the stent
  crosses. Openings are excluded from apposition and reported separately; coverage is measured over
  the aneurysm opening only.
- **Braid not distorted:** each wire's length within 1% of its design length; spacing between
  neighbouring wires has no outliers beyond a set factor.
- **Expansion converged** within the step limit, no NaNs.
- **Outputs valid:** stent tubes closed; `fluid.stl` watertight and manifold, one connected solid.
- **Metal coverage** over the opening is measured and reported (not pass/fail).
- The batch pass rate counts every vessel in the folder; vessels that fail are listed with the
  failing check, never dropped. A vessel whose landing zones are outside the rated sizes
  (2.5–5.0 mm) is reported as "out of device range": it stays in the denominator and is shown as its
  own category (my call).

### Desktop app (PySide6 + pyvistaqt)
Workflow, one panel per step:
```
[Load vessel] -> [Ends & centrelines] -> [Click aneurysm] -> [Plan stent: slide / size]
   -> [Deploy: live expansion] -> [Inspect: show/hide vessel, stent, gaps; metrics; checks]
   -> [Export]
```
Long steps run off the GUI thread with progress. Every action has a CLI equivalent with the same
library call underneath.

### Testing
- Unit tests per module on synthetic shapes (straight tube, bent tube, tube with a spherical side
  aneurysm) where the right answer is known.
- Golden tests on the three test vessels (0001, 0040, 0076).
- The full Aneurisk batch as a script, run on the owner's GPU; its report is part of the README.

## Later phases

1. **Parent-vessel rebuild module (`vsw.parentvessel`).**
   - In: capped surface, centrelines, aneurysm point (confirmed by the user). Out: rebuilt parent
     vessel, sac mask on the original surface, neck curve, report.
   - Port the VMTK aneurysm-removal tutorial scripts from the old repo into in-memory functions
     inside `vsw_vmtk` (no `sys.argv`, ad-hoc temp folders or nested subprocesses), exposed as one
     `parentvessel` bridge command. Better automatic aneurysm guess (where the vessel is
     much wider than its centreline radius predicts), confirmed by the user. Detect side-wall
     vs. branch-point type (the scripts support both; the old app only used side-wall).
   - Splice: replace only the segment around the aneurysm with the rebuilt shape and keep the rest of
     the original (fixes the lost downstream vessel seen on 0001).
   - Its own CLI and checks over the Aneurisk set: no crashes; matches the original within 0.1 mm away
     from the aneurysm; sac is one piece containing the aneurysm point; neck is one closed loop.
     Reported as its own pass rate.
   - Deployment uses it when it passes (rebuilt wall across the opening, exact neck for coverage) and
     falls back to the phase-1 behaviour when it fails.
2. **Static results site** built from `runs/`.
3. Laser-cut stent (Enterprise); blood flow using `fluid.stl`.

## Left to the builder

- Expansion force/smoothing formulation and step sizes; whether wall queries go straight to Warp's
  mesh BVH each step or through a cached grid (either way, winding-number sign).
- Braid mapping method, within the wire-length check.
- Sealed-solid method, within the watertight check.
- Aneurysm points for the Aneurisk batch: a simple automatic heuristic, with a hand-checked list as
  fallback (the "furthest from the centreline" guess failed on 0076).
- Package/repo name (placeholder `vsw`), CLI shape, file naming inside `runs/`.
- Performance: measure and report deployment time per vessel; no target fixed yet.
