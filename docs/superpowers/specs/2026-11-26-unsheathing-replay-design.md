# Unsheathing deployment and a proper replay

Date: 2026-11-26. Status: approach chosen by the owner ("do whatever is best" after options A/B); design is
the builder's.

## Intent

The owner wants "Replay expansion" to be a proper replay: the real wires, deployed the way the procedure
works (out of a microcatheter, far end first), with player controls. The replay must show the process
that actually produced the stent on screen, not an animation laid over a different calculation.

## What changes, and why

1. **The expansion becomes an unsheathing.** Today every ring of the envelope is released at once and
   swells together. A flow diverter is pushed out of a microcatheter far (distal, downstream) end first;
   each section opens as it leaves the catheter, within about one to two vessel diameters of the tip.
   New behaviour: rings start sheathed (held at the crimped radius) and are released one by one from the
   downstream end towards the upstream end. Released rings expand exactly as today (outward step,
   smoothing, wall and rated-radius limits); sheathed rings do not move, so next to the catheter tip the
   smoothing forms the cone a real device has there.
2. **The braid is anchored at the far end.** Today it is laid from the upstream end (`s_start`) downstream
   until the wire length runs out, so foreshortening lands downstream. In the procedure the far end grips
   first and the length change shows at the near end. The braid is laid from the planned `s_end` upstream;
   the near end lands where the wire length runs out. The envelope therefore extends upstream far enough
   for a fully stretched wire (`s_end - wire_length`), mirroring today's downstream extension.
3. **The replay shows wires.** The braid is laid onto every recorded frame (about 14 ms each), stopping
   where the envelope ends. A wire that runs out of envelope is still inside the catheter. A
   microcatheter is drawn from the vessel inlet side up to the current release front.
4. **Player controls** replace the single "Replay expansion" button: play/pause, step back and forward,
   a timeline to scrub, speed (0.5×, 1×, 2×, 4×), loop, and "frame i / n". The last frame shows the final
   stent mesh, as today.

## Parameters (builder's calls, each one line in code)

- Release speed: one ring every K steps, with K chosen so the opening cone is about 1.5 vessel diameters
  long: K = ceil(free-expansion steps / cone rows), where free-expansion steps = (rated radius - crimped
  radius) / STEP and cone rows = 1.5 x rated diameter / du. Convergence is only tested after every ring is
  released.
- Microcatheter for drawing: 0.027" inner diameter (0.69 mm), 0.95 mm outer (Phenom 27 class, the usual
  catheter for a Pipeline). It is drawn, not simulated: the crimped radius (0.3 mm) already fits inside.
- Frames: one every 25 steps (about 100 frames), plus the final and bridged frames.

## Approaches considered

- **A. Real unsheathing (chosen):** the replay is the calculation. Costs a longer expansion (about 1 s ->
  5-8 s per vessel) and a batch rerun; final stents move slightly (distal anchoring).
- B. Animation only: reveal today's result far end first. Cheap, but shows a process that did not produce
  the stent, and leaves the anchoring at the wrong end.

## Non-goals

- Wire mechanics during deployment (push/pull technique, friction, catheter forces): still geometric.
- Recording a video file of the replay.

## Tests that prove it

- Straight tube: in an early frame the downstream rings are open while the upstream rings are still at
  the crimped radius; the final shape is unchanged (every ring touches the wall).
- The braid's downstream end is at the planned `s_end`; the envelope reaches `s_end - wire_length`.
- Replay braids: one per frame, the last matches the final braid, early ones stop at the envelope.
- Player: play advances, pause stops, scrub draws frame i, speed changes the interval, loop restarts,
  steps move one frame, the last frame shows the result.
- Real window: a frame draws wires and the catheter.
- Batch rerun with the change; differences reported.
