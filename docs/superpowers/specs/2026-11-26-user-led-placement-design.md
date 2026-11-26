# User-led placement: suggestions, not verdicts

Date: 2026-11-26. Status: draft for the owner's approval.

## Intent

vsw is a research and clinical tool for people who want to look into stent deployments using their own
judgement. It should be a good approximation of deploying a stent into a vascular region. The person
decides what a deployment is for: covering an aneurysm neck, deliberately covering a branch's mouth to cut
its flow, or anything else they are studying. The original purpose is CFD: the stented fluid domain is
meshed and solved for blood flow, so the open ends are boundary patches whose roles the user sets.

The tool automates the tedious geometry: finding the open ends, capping, computing centrelines, and a
best-fit suggestion. It never decides for the user. Today it does decide:

- It refuses to plan or deploy when the anatomy is outside the device's labelled range.
- It needs an aneurysm point before it plans anything.
- It assumes exactly one inlet.

The Aneurisk set is aneurysms, not stenting candidates, so its batch "pass rate" measures how often the
anatomy suits a Pipeline. It does not measure the tool. The batch stays as a regression check on the
suggestions, nothing more.

## Goals

1. **Label the open ends.** Each open end gets a role: Inlet or Outlet. Every end needs one: in CFD each cap
   is a boundary where flow enters or leaves.
   - Several inlets are allowed, for example in a region with more than one feeding artery.
   - Defaults: the largest end is the Inlet and the others are Outlets, as today.
   - Centrelines run from the inlets (several VMTK source points) to the outlets.
   - Surfaces with no open ends keep "Pick inlet / Pick outlet", which can now be repeated for several
     inlets.
2. **Place by far end plus device** (the owner's choice of approach 1).
   - The user chooses a path, where the stent's far (downstream) end lands, and a device (rated diameter ×
     length, or Auto).
   - The near end follows from the braid's physics (lengthening when it opens less than rated) and moves
     live as the far end or device changes.
   - This matches the procedure and the unsheathing deployment, which already anchors at the far end.
   - The far end is set with a slider along the path, and by clicking a point on the vessel while
     "Set far end" is armed: the nearest point on the chosen path.
3. **The aneurysm point is optional.**
   - When it is marked, the tool offers a best-fit suggestion: today's plan_placement (path, far end,
     device). Applying it fills the controls, and the user adjusts from there.
   - Without it, the user places a stent anywhere. The default is the chosen path's midpoint and an Auto
     device sized to the vessel there.
   - The point also tells the findings which opening is the aneurysm. Otherwise every uncovered opening is
     a branch.
4. **Never refuse.** Anything that can physically be deployed can be deployed.
   - Out-of-range conditions become warnings on the plan, shown in the banner (amber) and the Console:
     diameter outside 2.0–5.0 mm, a stent end squeezed more than 30%, no device length covering the
     opening, an aneurysm too large for the 10 mm sanity check, or no neck opening found by the rays.
   - Only geometric impossibilities block Deploy, with a reason: the stent would run past the end of the
     path, or the braid runs past the vessel start.
   - Auto sizing picks the nearest rated size even when out of range, for example 5.0 mm for a 5.3 mm
     vessel, and warns.
5. **A CFD-ready fluid domain.** The sealed fluid solid (vessel interior minus the wires) is exported with
   named boundary patches:
   - `wall`: the vessel wall;
   - `stent`: the wire surfaces;
   - one `inlet_<k>` or `outlet_<k>` per cap, from the end roles and the end's index.

   Files:
   - `fluid.stl` is a multi-solid ASCII STL (`solid wall` ... `endsolid wall`, and so on), which
     OpenFOAM's snappyHexMesh and surfaceFeatureExtract read.
   - `fluid/<patch>.stl` gives one file per patch.
   - `fluid_patches.json` lists each patch with its area, triangle count and, for caps, the centre, normal
     (pointing out of the domain) and radius, so a solver can set inflow profiles.

   Every triangle belongs to exactly one patch, and together the patches are the closed solid.
6. **Findings, not pass/fail.**
   - The checks keep their numbers and limits, but the Results tab presents them as findings: what happened
     and whether it is within the usual limit.
   - New findings: the coverage of each opening the stent crosses (aneurysm and branches, metal coverage
     per opening), and the squeeze at each end.
   - `metrics.json` keeps every value.
   - The batch report gains "deployed with warnings". Categories become: within device limits / deployed
     with warnings / could not deploy (reason).

## Non-goals

- A catalogue of real device specs: a separate issue, built only with cited sources.
- Wire stiffness (bridging sharp wall creases): a separate change. The kink finding remains meanwhile.
- Telescoping, Y-stenting, balloon stents: issues #1 to #3.

## Constraints

- Everything stays in the library: the app only calls Session and placement, as now.
- The CLI keeps working. `vsw deploy` gains `--far-end S` (mm along the path). `--aneurysm` becomes
  optional when `--far-end` and `--path` are given. Exit codes:
  - 0: deployed within limits;
  - 1: deployed with warnings or failing findings;
  - 2: could not deploy;
  - 3: error.
- The live slider (re-plan within about 40 ms), the replay and unsheathing behave as now.

## Approaches considered

1. **Far end plus device (chosen):** faithful to the procedure and to the unsheathing, which anchors at the
   far end. The near end is a result.
2. Both ends free, with the device length picked to match: more direct, but lengths are discrete, so the
   ends would not land where they were put.
3. Keep the centre slider and remove the refusals: the least work, but "centre" is not how a stent is
   landed.

## Shape of the change (for the plan)

- **`placement.py`:**
  - `Placement` gains `warnings: list[Warning]` (reason code plus message).
  - A new `place(vessel, path_index, far_end_s, device=None, aneurysm_point=None) -> Placement` places
    from the far end. It computes the near end from the device's deployed length, sizes Auto by the
    vessel under the stent, and attaches warnings instead of raising.
  - `plan_placement` becomes `suggest(...)`. It returns a Placement (with warnings) or raises only when it
    cannot find the vessel at all.
  - Neck span and aneurysm metadata are optional on Placement.
- **`vessel.py` and `vsw_vmtk`:** seeds as several sources and several targets; end roles drive them.
- **App:**
  - The Vessel tab's ends table gets a role column (Inlet / Outlet).
  - The Aneurysm group gets "Suggest a stent".
  - The Stent tab's Placement group gets path, a far-end slider, "Set far end" by click, and a live
    near-end readout.
  - Deploy is enabled whenever a plan exists, except for geometric impossibility.
  - The banner shows warnings in amber.
  - Results shows findings.
- **Pipeline:** opening coverage per opening, and end squeeze, become findings.
- **Export:** label the fluid solid's triangles. Wire triangles come from manifold3d's per-triangle origin
  (`MeshGL.run_original_id`), or failing that from distance to the wire tubes. Cap triangles lie on each
  end's cap plane within its radius. The rest is wall.

## Tests that prove it

- Two inlets on a synthetic H-shaped vessel: centrelines from both, and every outlet reached.
- Fluid patches on a straight stented tube: `inlet_0` and `outlet_1` are flat discs at the two ends with
  outward normals. `stent` touches no cap. The patches' triangles add up to the whole solid, and each patch
  file is valid STL.
- Placing by far end on a straight tube: the far end is exactly where it was put, and the near end
  matches the deployed length for the device.
- Moving the far end moves the near end by the same amount on a uniform tube.
- No aneurysm point: placing and deploying still work, and every opening is labelled branch.
- Out-of-range anatomy, for example a tapered tube: a Placement with a taper warning and Deploy enabled.
- Running past the path end: blocked, with a reason.
- Stent across a side branch: a finding reports that branch's coverage.
- App: the warning appears in amber and Deploy is enabled; the role column changes the centrelines;
  "Set far end" by click; "Suggest a stent" fills the controls.
- CLI: `--far-end` without `--aneurysm`, and the exit codes above.

## Decisions after the builder check (the designer's calls; the owner may overrule)

1. **Several inlets:** one VMTK centreline run per inlet, merged. There is a path for every inlet ×
   outlet pair, each running from its own inlet, so `Path.s`, "downstream", the far end and the replay's
   catheter keep their meaning. `--path` indexes the merged list.
   - In the app, the path is chosen as two menus: **From inlet** (where the catheter enters) and **To
     outlet**. They default to the suggestion's path, or to the first inlet and the widest outlet path.
   - With one inlet the first menu has one entry.
   - The CLI gains `--from-inlet I --to-outlet J` as an alternative to `--path`. This was the owner's
     request: choose which inlet to deploy from. A single multi-source run was rejected: each outlet traces back to one inlet only, so
   some inlets would get no path.
2. **Two kinds of check:**
   - *Tool faults* stay failures, shown red, with the batch category "failed": `no_penetration`,
     `converged`, `wire_lengths`, `outputs`. They mean vsw did something wrong, and the batch must keep
     catching them.
   - *Anatomy findings* are reported with their usual limit and shown amber, never as failures:
     apposition, kinks, spacing, end squeeze and opening coverage.
   - `aneurysm_opening` is "not applicable" when no aneurysm point is marked.
   - Batch categories: within limits / deployed with findings or warnings / failed (tool fault) / could
     not deploy.
   - CLI exit codes: 0 within limits, 1 findings or warnings, 2 could not deploy, 3 error or tool fault.
3. **Near end and Auto:**
   - The near end is found by walking the device's wire length upstream from the far end through the
     vessel's actual radius profile, ring by ring, the same rule `lay_braid` uses, with each ring opened
     to the smaller of the rated and vessel radius. The preview then matches the deployment, including
     in tapering vessels.
   - Auto works per dimension. Auto diameter is the smallest rated size at or above the widest vessel
     under the stent. Auto length is the shortest rated length that covers the opening plus landing zones
     when an aneurysm is marked, else the shortest rated length (10 mm).
4. **`suggest` never fails while the vessel exists:**
   - A point more than 10 mm from every centreline, or no neck found by the rays, gives a warning, not an
     error.
   - The suggestion is then centred at the point's projection onto the anchor path (or the nearest path
     if nothing sees the point), with a 3 mm landing either side.
5. **Surfaces with no open ends** export `wall` and `stent` patches only, plus a warning that CFD needs
   open ends. Cutting surfaces open at the seeds is out of scope.

## Left to the builder

- Exact warning wording.
- The layout of the findings table.
- The default far end when there is no aneurysm point.
- The click tolerance for "Set far end".
