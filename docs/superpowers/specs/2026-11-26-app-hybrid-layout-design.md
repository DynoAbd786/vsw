# Desktop app: hybrid layout design

Date: 2026-11-26. Status: approved 2026-11-26. Replaces the step-list window from plan 2; the engine,
the `Session` controller, the 3D viewer and their tests stay.

## Intent

The owner wants the app to feel like the original FVD sim app (`FD-Deployment_Algorithm`: a tabbed
Controls dock, a Properties dock and a Console dock around a 3D view) and to be **intuitive to use**.
The current `vsw-app` walks a fixed list of seven steps: safe, but unlike the original and rigid for
exploring. The hybrid keeps the original's layout and freedom, and adds what the step list did well:
steps that depend on earlier ones cannot be used out of order, and changing an earlier input clears
later results.

## What "intuitive" means here (the design rules)

1. **One obvious next action.** The toolbar always shows what to do next ("Next: click the aneurysm"),
   and that action's button is highlighted. A first-time user can follow the highlights to a deployed
   stent without reading anything else.
2. **Nothing hidden, nothing silently disabled.** Every control is always visible. A control that
   cannot be used yet is greyed out with a one-line reason beside it ("Load a vessel first").
3. **No surprise dialogs.** Errors and warnings appear in a banner at the top of the Controls dock and
   in the Console, never as pop-ups that block the window. The banner says what went wrong in the
   library's own words and what to try (e.g. "the file looks like it is in metres: set Scale to 1000").
4. **Say what changed.** When an earlier change clears later results (a new aneurysm point clears the
   deployed stent), the Console says so and the next-action hint updates.
5. **The 3D view explains itself.** Empty view: "Drop a vessel file here or press Ctrl+O". While
   picking: "Click the aneurysm wall · Esc to cancel" over the view. Colour scales carry their units.
6. **Familiar shortcuts.** Ctrl+O open, Ctrl+D deploy, Ctrl+E export, Esc cancel picking, F frame the
   stent (or the vessel), Ctrl+Z is not offered (no undo; see Non-goals).
7. **Never freeze.** Long steps run in the background with a progress label in the toolbar; their
   buttons are disabled until they finish; closing waits for the running step without blocking.

## Layout

```
┌ File  View  Help ────────────────────────────────────────────────────────────────────────┐
│ [Open] [Find centrelines] [Pick aneurysm] [Deploy] [Export]   Next: click the aneurysm  ⟳ │
├─ Controls ───────────────┬───────────────────── 3D view ──────────────────┬─ Properties ─┤
│ ⚠ banner (when needed)    │                                                 │ Vessel        │
│ [Vessel|Stent|Display|    │                                                 │  0065.vtp     │
│  Results|Simulation]      │                                                 │  8 open ends  │
│                           │                                                 │  7 paths      │
│  ▸ Load                   │                                                 │ Device        │
│  ▸ Ends & centrelines     │                                                 │  3.0 × 10 mm  │
│  ▸ Aneurysm               │                                                 │  48 × 30 µm   │
│                           │                                                 │ Deployment    │
│                           │                                                 │  all checks ok│
├─ Console ────────────────────────────────────────────────────────────────────────────────┤
│ 14:02:11  Loaded 0065.vtp (23 542 points, 8 open ends)                                      │
│ 14:02:14  Centrelines found in 2.4 s (7 paths)                                              │
│ 14:02:30  Aneurysm point set; planned 3.00 × 10 mm device, 24.7 mm deployed                 │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

All three docks can be moved, detached or closed (View menu brings them back). Window and dock
positions, and the last folder used, are remembered between sessions.

## The tabs

**Vessel**
- *Load:* Open (and drag-and-drop onto the view), Scale (with "1000 if the file is in metres"), file
  summary.
- *Ends & centrelines:* table of open ends with a radio for the inlet (largest preselected); for a
  surface with no open ends, "Pick inlet" / "Pick outlets" instead; "Find centrelines".
- *Aneurysm:* "Click the aneurysm" and "Suggest", with the point's coordinates.

**Stent**
- *Device:* Diameter and Length (Auto or a rated size); a read-only line with wires, wire diameter,
  braid angle and maximum wire strain from the device parameters (an "Advanced" expander may later
  make these editable).
- *Placement:* path selector, position slider along the vessel, summary (deployed length, span, neck),
  and the reason in the banner when no device fits.
- *Deploy:* Deploy, Replay expansion, result line (all checks pass / which failed).

**Display**
- Layer check boxes: vessel, centrelines, open ends, aneurysm marker, planned stent, stent, colour
  stent by gap to wall. They stay in sync with what is drawn (new results respect the boxes).
- Vessel opacity slider; camera buttons: reset, frame the aneurysm, frame the stent; save screenshot.

**Results**
- Checks table (ok / FAIL, value, limit; tooltip = what the check measures), metal coverage, timings.
- *Export:* folder (remembered), Export, "Open folder"; the same files as `vsw deploy`.

**Simulation**
- Placeholder: "Blood-flow simulation will use the sealed solid (fluid.stl)." Kept so the layout
  matches the original app and has a place for the later phase.

**Properties dock** shows the vessel, the device and the deployment summary as they exist; sections
that do not exist yet read "—". **Console dock** logs every step with time and duration, every library
message, and errors in red with an expandable traceback.

## Approaches considered

- A. The original app's layout as it was: familiar, but steps could be used out of order and leave
  stale results.
- B. The current step list: safe and simple, but unlike the original and rigid.
- **C. Hybrid (chosen by the owner):** A's layout with B's ordering rules and the design rules above.

## How it is built (for the plan)

- Keep `Session`, `Viewer`, the worker and their tests. Replace `MainWindow`'s step list with a
  `QMainWindow` holding the toolbar, the three docks and the tabs; the existing panels become groups
  inside tabs.
- A single `Session` change notification drives everything: the next-action hint, which groups are
  enabled (and their reasons), the Properties dock, and Console messages for cleared results.
- Errors go to the banner and Console; `QMessageBox` is no longer used.
- Tests: the fake-viewer widget tests move to the new window; new tests for the next-action hint at
  each stage, the disabled-with-reason text, "no modal dialog on error", Console lines for cleared
  results, layer boxes respected by new results, and Esc cancelling a pick. Desktop (`VSW_GUI=1`)
  tests keep the full workflow and add drag-and-drop of a file.

## Non-goals

- Undo/redo; several vessels open at once; a dark theme of our own (the app follows the system
  theme); the Simulation tab's contents.

## Left to the builder

- Icons, spacing and exact wording of hints (within the rules above); which dock edges to start on.
