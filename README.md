# vsw — virtual flow-diverter deployment

A research tool for looking into stent deployments in patient vessels.
- **What it handles:** the tedious geometry. It finds the open ends, caps them, computes centrelines, and
  suggests a best-fit stent.
- **What you decide:** you place the stent where you want it, deploy it on the GPU, and read what happened.
- **What comes out:** the vessel and stent together, plus a CFD-ready fluid domain with named boundary
  patches.

It is a rebuild of the FVD sim internship's virtual stenting work (Paliwal 2016 Virtual Stenting
Workflow), which stalled at fitting the stent to the wall.

**Research and educational use only. Not for clinical use or diagnosis.**

## How it works

1. **Vessel:** any STL, VTP, OBJ or VTK surface in millimetres. Open ends are found and capped.
   - You label each end Inlet or Outlet (several inlets are allowed).
   - Centrelines run from every inlet to every outlet (VMTK, in its own environment, see Setup), so each
     path runs from its own inlet.
2. **Placement is yours.** You choose a path (from which inlet, to which outlet), where the stent's far
   (downstream) end lands, and a device: a rated diameter × length, or Auto.
   - The near end follows from the braid: a braided stent gets longer when it opens less than its rated
     size, so the near end is found by walking the wire length back through the vessel.
   - **Mark an aneurysm** and vsw suggests a stent, for you to adjust:
     - the parent vessel is the widest centreline that can see the point;
     - the opening is found by rays;
     - the stent covers the opening plus 3 mm either side, sliding if needed.
   - **It never refuses for anatomy.** A vessel too wide for any device, an end squeezed more than 30%,
     or an opening left uncovered is a **warning**. Only a stent that would run past an end of the vessel
     is blocked.
3. **Unsheathing (GPU, NVIDIA Warp):** the stent leaves a microcatheter far end first.
   - Each ring is released in turn and opens until it touches the wall (one wire radius inside, by a
     winding-number test) or reaches the device's rated radius.
   - Openings (the aneurysm neck, branch mouths) are bridged smoothly.
4. **Braid:** laid ring by ring from the far end, with a shared twist, so the wires stay evenly spaced and
   each keeps its design length.
5. **Outputs** in `runs/<case>/<run>/`:
   - `combined.vtm`: vessel + stent;
   - `fluid.stl`: the sealed fluid domain as a multi-solid STL with patches `wall`, `stent`, `inlet_<k>`,
     `outlet_<k>`, as OpenFOAM's snappyHexMesh reads it;
   - `fluid/<patch>.stl`: one file per patch;
   - `fluid_patches.json`: each patch's area and triangle count, and each cap's centre, outward normal and
     radius, for setting inflow profiles;
   - `metrics.json`: findings, plan warnings, coverage per opening, timings, versions;
   - `centreline.vtp`, `placement.json`, and `frames/` (the unsheathing replay).
6. **Findings and tool faults.** Each check is one of two kinds:
   - **Tool faults** mean vsw did something wrong: a wire through the wall (sampled every 2 µm), a wire not
     at its design length, an expansion that did not finish, or outputs that are not watertight.
   - **Findings** describe what happened in this anatomy, against the usual limit: wires off the wall
     (≤ 0.1 mm outside openings), even spacing, kinks, squeeze at the ends, metal coverage of each
     opening crossed.
   - Results are *within limits*, *with findings* (deployed, but something is outside the device's usual
     limits), *failed* (a tool fault), *could not deploy* or *error*.

## The Aneurisk set

The Aneurisk repository is a collection of aneurysm geometries, not stenting candidates, so many of them
would never get a flow diverter. The batch run is a regression check on the suggestions, not a measure
of the tool:

| result | count | what it means |
|---|---|---|
| within limits | 31 | every finding inside its usual limit, no plan warnings |
| with findings | 67 | deployed; the anatomy is outside the device's usual limits somewhere |
| failed | 4 | a tool fault: the input surface is not a closed manifold, so no fluid domain |
| could not deploy | 1 | the suggested stent would run past the vessel start (0096) |
| error | 0 | |

- **Most common findings:**
  - an end squeezed more than 30% (52);
  - wire bends sharper than the assumed 8% wire strain allows (42);
  - wires off the wall outside openings (13).
- **Plan warnings:** taper (55), diameter (20), opening not covered (16), opening not found by the rays (7),
  aneurysm more than 10 mm from every centreline (6).
- **Time:** median 14.7 s per vessel, whole pipeline including VMTK and the unsheathing (max 21.9 s), on an
  RTX 5090.
- **Aneurysm points:** reviewed by eye (`data/aneurisk_points.csv`, `source=reviewed`; 0070 has no clear sac
  and is marked `unsure`).
- **Duplicate files:** the a/b pairs (0028, 0057, 0074, 0088) are one vessel with two aneurysms, and each
  file uses its own sac.

Full table: [docs/results/aneurisk-report-user-led.md](docs/results/aneurisk-report-user-led.md).

Earlier reports in `docs/results/` trace the history.

## Setup

There are two conda environments. VMTK is built only against VTK 9.2.6, which cannot draw native Wayland
windows and clashes with current PyVista, so it lives in its own environment behind one tested bridge.

```bash
bash scripts/setup_envs.sh
conda run -n vsw vsw doctor
```

## Desktop app

```bash
conda run -n vsw vsw-app
```

A Qt6 window, native on Wayland and dark by default, laid out like the original FVD sim app:
- a **Controls** dock with the tabs **Vessel · Stent · Display · Results · Simulation**;
- **Properties** and **Console** docks around the 3D view.

**Vessel tab**
- Open a file, or drag it onto the view.
- Label each end Inlet or Outlet, then Find centrelines. A default stent is planned straight away.
- Optionally click the aneurysm. **Suggest a stent** replaces the plan with a best fit, and the controls
  then hold it.

**Stent tab**
- **From inlet** and **To outlet** choose the path.
- The **Far end** slider moves the stent live, with the fit re-checked as you drag. **Set far end** lands
  it where you click.
- The device is Auto or a rated size.
- Deploy, then watch the **replay**: the real wires leaving the catheter, with play/pause, scrubbing,
  speed, step and loop controls.

**Results tab**
- Findings and tool faults, coverage per opening and the plan warnings.
- Export.

**Throughout**
- The toolbar shows the next step, and the tab follows it.
- Warnings appear in an amber banner. A plan that cannot be deployed is drawn red, with the reason.
- Click the vessel (without dragging) to rotate about that point.
- Shortcuts: Ctrl+O open · Ctrl+D deploy · Ctrl+E export · Esc cancel picking · F frame the stent.

![vsw-app on Aneurisk 0065](docs/results/app-screenshot.png)

## Command line

```bash
conda run -n vsw vsw deploy vessel.stl --aneurysm X,Y,Z --out runs              # a suggested stent
conda run -n vsw vsw deploy vessel.stl --far-end 42 --path 0 --out runs         # placed where you say
conda run -n vsw vsw deploy vessel.stl --far-end 42 --from-inlet 0 --to-outlet 3 --inlet-near=X,Y,Z --inlet-near=X,Y,Z
conda run -n vsw vsw batch path/to/models --points points.csv --out runs/batch
conda run -n vsw pytest   # about 4 min; VMTK results are cached in .pytest_cache (VSW_NO_VMTK_CACHE=1 skips it)
VSW_GUI=1 conda run -n vsw pytest -n 0 tests/app   # the tests that open real windows, one at a time
```

**Exit codes for `vsw deploy`:**
- 0: within limits;
- 1: with findings or warnings;
- 2: could not deploy;
- 3: a tool fault or an error.

**Options:**
- `--diameter/--length`: a rated device;
- `--inlet-near` (repeatable): label the nearest end an inlet;
- `--scale 1000`: for surfaces in metres;
- `--inlet-point/--outlet-point`: for surfaces with no open ends.

Write a negative coordinate with `=`, for example `--inlet-near=-6,0,-15`.

## Credits

Paliwal et al. 2016 (Virtual Stenting Workflow); VMTK; the Aneurisk repository (data not included);
NVIDIA Warp; manifold3d; PyVista/VTK. Designs and plans: `docs/superpowers/`.
