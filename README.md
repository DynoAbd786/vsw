# vsw — virtual flow-diverter deployment

Deploys a braided flow diverter (Pipeline-like: 48 wires, 30 µm) into a patient vessel surface on the
GPU, then writes the vessel and stent together, a sealed fluid solid (vessel interior minus the wires),
and automatic checks. A rebuild of the FVD sim internship's virtual stenting work (Paliwal 2016 Virtual
Stenting Workflow), which stalled at fitting the stent to the wall.

**Research and educational use only. Not for clinical use or diagnosis.**

## How it works

1. **Vessel:** any STL/VTP/OBJ/VTK surface in millimetres. Open ends are found, the surface is capped and
   centrelines are computed with VMTK (in its own environment, see Setup).
2. **Placement:** from one point on the aneurysm, the parent vessel is the widest centreline that can see
   that point through the lumen; the opening (neck) is found by casting rays towards it. The rated
   diameter is the next size up from the vessel at the landing zones (3 mm each side); the length covers
   the opening plus landing zones at the deployed (lengthened) size.
3. **Expansion (GPU, NVIDIA Warp):** a surface through the wire centres expands from a crimped tube until
   every point touches the wall (one wire radius inside, winding-number inside/outside test) or reaches
   the device's rated radius — which is what keeps it from bulging into the aneurysm.
4. **Braid:** laid ring by ring with a shared twist, so wires stay evenly spaced as a real braid's
   interlacing keeps them; each wire keeps its design length, so the braid lengthens in narrower vessels.
5. **Outputs** in `runs/<case>/<run>/`: `combined.vtm` (vessel + stent), `fluid.stl` (sealed solid,
   manifold3d), `metrics.json` (checks, metal coverage over the opening, timings, versions),
   `centreline.vtp`, `placement.json`, `frames/envelope.npz` (expansion replay).
6. **Checks:** no part of any wire through the wall (≤ 5 µm, sampled every 2 µm), wires against the
   wall outside openings (≤ 0.1 mm; rings floating in a too-wide vessel count as not touching), each
   wire within 1% of its design length, even spacing (largest / median gap ≤ 1.5), the stent crosses
   the aneurysm opening, expansion converged, outputs watertight and manifold with one solid.

## Results on the Aneurisk set (103 files)

**passed 19 / total 103 (18%)** — every file in the folder counts; none are dropped. No deployed
stent fails a check; the rest are vessels no single rated device fits, or placement errors.

| category | count | what it means |
|---|---|---|
| passed | 19 | all checks pass |
| failed | 0 | deployed, but a check fails |
| out of device range | 64 | a stent end is more than 1.0 mm narrower than the device the widest part needs (37), parent vessel outside 2.5–5.0 mm (20), aneurysm too close to a vessel end (7) |
| error | 20 | placement failed: no opening beside the aneurysm point (14), point more than 10 mm from any centreline (6) |

- **Sizing:** the device covers the widest vessel under the whole stent (excluding the neck, where the
  inscribed sphere grows into the aneurysm). A stent end may be at most 1.0 mm narrower than the device
  (`MAX_OVERSIZE`, an assumption, not a clinical figure); 37 vessels exceed it by 1.0–3.0 mm.
- **Wall contact** is scored outside a 0.5 mm band around each opening's rim; rings left fully open
  away from the neck count as floating. Visual checks: `docs/results/visual-check/` (before) and
  `docs/results/visual-check/after/`.
- Median time per vessel, whole pipeline including VMTK: **6.9 s** (max 12.3 s) on an RTX 5090.
- Metal coverage over the aneurysm opening (passed cases): median **28.6%**, range 22.0–44.7%.
- **The aneurysm points are unreviewed automatic guesses** (`data/aneurisk_points.csv`, `source=guess`):
  the wall point that bulges furthest beyond the local centreline radius. Some are on the wrong place,
  which explains most of the placement errors, and a passed case means the stent deployed correctly
  where it was placed, not that the guess was right. `vsw points` renders a picture per vessel for
  review; corrected rows should be marked `checked` or `override`.
- **Duplicates:** four Aneurisk pairs are byte-identical files (0028a/b, 0057a/b, 0074a/b, 0088a/b) with
  the same guessed point, so those geometries count twice (0088a and 0088b are both among the passes).

Full table: [docs/results/aneurisk-report.md](docs/results/aneurisk-report.md).

## Setup

Two conda environments: VMTK is only built against VTK 9.2.6, which cannot draw native Wayland windows
and clashes with current PyVista, so it lives in its own environment behind one tested bridge.

```bash
bash scripts/setup_envs.sh
conda run -n vsw vsw doctor
```

## Desktop app

```bash
conda run -n vsw vsw-app
```

A Qt6 window (native on Wayland, dark by default; View → Dark mode) laid out like the original FVD sim
app: a **Controls** dock with tabs **Vessel · Stent · Display · Results · Simulation**, a **Properties**
dock and a **Console** dock around the 3D view. Docks can be moved, floated or closed (View menu brings
them back); the layout and folders are remembered.

- The toolbar always shows **the next thing to do** ("Next: click the aneurysm") and highlights it.
- Controls that cannot be used yet stay visible, greyed out, with the reason ("Load a vessel first").
- No pop-ups: problems appear in a banner and in the Console, in the library's own words.
- Changing an earlier step clears later results and the Console says what was cleared.
- Drag a mesh file onto the view to open it. Shortcuts: Ctrl+O open · Ctrl+D deploy · Ctrl+E export ·
  Esc cancel picking · F frame the stent.
- Every step has a `vsw deploy` option behind it; the app contains no algorithm code.

![vsw-app on Aneurisk 0065](docs/results/app-screenshot.png)

## Use

```bash
conda run -n vsw vsw deploy vessel.stl --aneurysm X,Y,Z --out runs
conda run -n vsw vsw points path/to/models --out runs/points
conda run -n vsw vsw batch path/to/models --points points.csv --out runs/batch
conda run -n vsw pytest   # about 1 min; VMTK results are cached in .pytest_cache (VSW_NO_VMTK_CACHE=1 skips it)
VSW_GUI=1 conda run -n vsw pytest -n 0 tests/app   # also the tests that open real windows, one at a time
python scripts/view.py runs/try/0065          # open the newest result in a 3D window
```

`vsw deploy` exits 0 when every check passes, 1 when a check fails, 2 when the vessel is out of device
range and 3 on an error. Options: `--inlet-near`, `--path`, `--centre`, `--diameter/--length`,
`--scale 1000` for surfaces in metres, `--inlet-point/--outlet-point` for surfaces with no open ends.

## Credits

Paliwal et al. 2016 (Virtual Stenting Workflow); VMTK; the Aneurisk repository (data not included);
NVIDIA Warp; manifold3d; PyVista/VTK. Design: `docs/superpowers/specs/2026-11-25-stent-deployment-design.md`.
