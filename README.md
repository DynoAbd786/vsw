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
6. **Checks:** no wire through the wall (≤ 5 µm), wires against the wall outside openings (≤ 0.1 mm),
   each wire within 1% of its design length, even spacing (largest / median gap ≤ 1.5), expansion
   converged, outputs watertight and manifold with one solid.

## Results on the Aneurisk set (103 vessels)

**passed 44 / total 103 (43%)** — every vessel counts; none are dropped.

| category | count | what it means |
|---|---|---|
| passed | 44 | all checks pass |
| failed | 13 | deployed, but a check fails: wire-to-wall contact in 11, the sealed solid in 3 (one both) |
| out of device range | 26 | parent vessel outside the 2.5–5.0 mm rated sizes (19), or the aneurysm too close to a vessel end (7) |
| error | 20 | placement failed: no opening beside the aneurysm point (15), point more than 10 mm from any centreline (5) |

- Median time per vessel, whole pipeline including VMTK: **5.5 s** (max 11.2 s) on an RTX 5090.
- Metal coverage over the aneurysm opening (passed cases): median **28.6%**, range 16.6–44.4%.
- **The aneurysm points are unreviewed automatic guesses** (`data/aneurisk_points.csv`, `source=guess`):
  the wall point that bulges furthest beyond the local centreline radius. Some are on the wrong place,
  which explains most of the placement errors, and a passed case means the stent deployed correctly
  where it was placed, not that the guess was right. `vsw points` renders a picture per vessel for
  review; corrected rows should be marked `checked` or `override`.

Full table: [docs/results/aneurisk-report.md](docs/results/aneurisk-report.md).

## Setup

Two conda environments: VMTK is only built against VTK 9.2.6, which cannot draw native Wayland windows
and clashes with current PyVista, so it lives in its own environment behind one tested bridge.

```bash
bash scripts/setup_envs.sh
conda run -n vsw vsw doctor
```

## Use

```bash
conda run -n vsw vsw deploy vessel.stl --aneurysm X,Y,Z --out runs
conda run -n vsw vsw points path/to/models --out runs/points
conda run -n vsw vsw batch path/to/models --points points.csv --out runs/batch
conda run -n vsw pytest
```

`vsw deploy` exits 0 when every check passes, 1 when a check fails, 2 when the vessel is out of device
range and 3 on an error. Options: `--inlet-near`, `--path`, `--centre`, `--diameter/--length`,
`--scale 1000` for surfaces in metres, `--inlet-point/--outlet-point` for surfaces with no open ends.

## Credits

Paliwal et al. 2016 (Virtual Stenting Workflow); VMTK; the Aneurisk repository (data not included);
NVIDIA Warp; manifold3d; PyVista/VTK. Design: `docs/superpowers/specs/2026-11-25-stent-deployment-design.md`.
