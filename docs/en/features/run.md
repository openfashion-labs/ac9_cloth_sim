---
title: Set Up and Run Simulation
sidebar_position: 11
---

# Set Up and Run Simulation

Open **AC9 Run** in the Properties editor on the right. Use **Simulate** to dress the garment or continue calculating from an edited shape. See [Placement](placement.md#restore-shapes) for Back to Adjusted Shape.

## Sew and dress the garment with Simulate {#simulate}

The steps are the same the first time you dress the avatar and when you continue after editing the pattern or the garment shape.

1. To dress a body, select it in the **Body** panel and [place the pieces in 3D](placement.md).
2. Press **Simulate** and wait while preparation is displayed. How long it takes before the cloth moves depends on the garment and the computer.
3. Watch the cloth move and its seams close. To adjust the cloth by hand, [pinch it](#grab-and-smooth-cloth) after it starts moving.
4. When the garment has settled, press the button again (it has changed to **Stop**) or press **Esc**. **It does not stop automatically.** The shape where it stopped is the result.
5. Save the .blend with **Ctrl+S** to keep the shape.

If you need intermediate frames, turn on **Keep Simulate Frames** **before starting**, using the [recording settings](#recording-progress). It is off by default; after a normal stop, only the stopped shape is kept. [Mesh resolution](#particle-distance) is also decided before starting. The defaults are fine for a first run.

![the AC9 Run panel with Settings open](../img/d_run_settings.png)

### Gravity, floor and other settings

| Setting | Location and default | What it does | When to change it |
|---|---|---|---|
| **Gravity** | On the same row as Simulate. On | Lets the cloth hang. Turn it off to check only the seams | Also while Simulate runs |
| **Floor (Z = 0)** | Inside **Settings**. Off | The cloth rests on a floor at height 0 (nothing is added to the scene) | Before you run |
| **Freeze Garment While Sewing** | Inside **Settings**. On | Holds a sewn garment still until a piece you placed again is sewn on | Before you run |
| **Solver** | Inside **Settings**. Chebyshev | How the cloth is solved. **Original** runs the usual iterations; **Fewer GPU Steps** makes the same calculation in fewer steps; **Chebyshev** also needs fewer iterations | Before you run |
| **Iterations** | Inside **Settings**. 10 with Chebyshev, 20 with the others | How many times the cloth is solved in each step. More is stiffer and slower. Each keeps its own number | Before you run |

**When gravity comes on**

- The first time you dress, the seams are closed without gravity even when it is on, and gravity comes on by itself once they have closed.
- A piece placed again on a dressed garment also has no gravity until it is sewn on.
- If the seams cannot close completely, gravity still comes on after a while.

**What Freeze Garment While Sewing does**

- It acts when you place one piece again (a collar, a band) on a garment already sewn and then press Simulate. The stitches bring the piece to the garment instead of lifting the garment.
- Meanwhile the garment is tinted like **Freeze** and cannot be grabbed, and a line under the run buttons says so. Once the piece is sewn on, the garment moves and can be grabbed again.
- If the piece cannot reach its seams, the garment is let go after a while and comes to meet it.
- When pieces placed again are sewn to each other (two plackets, for example), the garment is not held.
- With it off, the garment and the piece pull on each other, and the garment rises toward the piece.

### How a run works

**Pieces that are calculated**

- Only pieces already placed in 3D are calculated. Unplaced pieces and the seams connected to them are left out of that run. The pattern on/off settings do not change.
- Placement around a body needs the body and its guides (otherwise the button is grayed out). Pieces laid flat run even without a body.
- Pieces set to **Freeze** stay as they are.

**The shape a run starts from**

- The first time you dress, it pulls the seams together from the adjusted shape and lets the cloth hang.
- Once dressed, it continues from the **currently displayed shape**. If an intermediate frame is displayed, that shape is used. Move the timeline to the last frame first (Shift+Right Arrow) when you want the final shape.
- If you have edited the pattern, the edits are first carried onto the garment before it runs.

**Settings you can change while it runs**

- The line below the run button lists what takes effect now: gravity, seam on/off, active/freeze, piece elastic, Strengthen on/off and multiplier, and eligible fold angles, directions and Taper. See [fold timing](fold-roles.md#when-settings-apply) and [Strengthen](fabric.md).
- Settings not listed there, such as material properties and particle distance, take effect on the next run.
- To move a pinned part of the garment, see [Move a pin while Simulate runs](pins.md#move-in-simulate).

**Status**

- While it runs, the status appears below the button. When you stop it, "done: …" appears (one line; the whole of it is inside **Settings**).
- If it does not start, `… did not start: <reason>` stays in the status display.
- There is no frame limit on running time. Retained frames have a separate setting and a recording limit; see [Keeping frames](#recording-progress).

## Choose mesh resolution {#particle-distance}

Particle Distance (mm) is the spacing between points used to triangulate cloth. It ranges from 2 to 30 mm and defaults to 6 mm. Smaller values can show finer wrinkles but take longer; runtime also depends on the garment and computer.

| Scope | Location |
|---|---|
| Garment default | With nothing selected, AC9 Garment > Simulation in the Properties editor |
| Selected pieces | AC9 Piece > Simulation; the left arrow restores the garment value |

![Simulation in AC9 Piece, with Particle Distance at the top](../img/d_piece_sim.png)

Use individual values for small parts if needed. With multiple selection, check the displayed target and differing-value indicators before editing. Decide particle distance before starting. For stiffness use [Fabric and Interlining](fabric.md); for appearance use [Color and Thickness](appearance.md).

### Simulate faster with Draft while you edit the pattern {#draft}

**Draft** simulates at a coarser particle distance, so you can check the shape sooner while you edit the pattern. It is beside Gravity, on the same row as Simulate. It is off by default.

![Draft at the right end of the Simulate row](../img/d_run_draft.png)

1. With Particle Distance at 6 mm, turn **Draft** on. "Draft 12 mm" shows at the bottom of the 3D view while it is on. Press **Simulate** to simulate at 12 mm.
2. Edit the pattern, press **Simulate** and check the shape.
3. When the shape is right, turn **Draft** off and press **Simulate** again to finish at the original particle distance.

- The distance Simulate uses now is also shown under Particle Distance (mm) in AC9 Garment > Simulation.
- It works only when Particle Distance is 6 mm. It is grayed out at other values.
- Small pieces that would get too few vertices at 12 mm keep the finer distance.
- A draft does not show fine wrinkles. Check wrinkles and overlapping cloth on the shape simulated with Draft off.

## Grab and smooth cloth

### Grab and move

While it runs, you can pinch and pull the cloth with **Ctrl + left drag** (radius 2 cm). If cloth has pushed through other cloth, press **Alt** during the drag and the cloth you hold passes through other cloth (only while you hold it). If you start grabbing while holding Alt, you grab only the single piece under the mouse.

### Press down raised cloth and wrinkles with Smooth {#smooth}

**Ctrl + Shift + left drag** is the **Smooth** brush. It holds down the floating cloth inside the brush circle and carries it in the direction you drag. Wrinkles are carried along and leave through the hem or loose areas (the cloth length stays the same; this differs from Sculpt's Smooth, which erases wrinkles in place).

Where a piece inside the circle has pushed through itself and flipped over, it is returned to its original orientation as you stroke (areas near fold lines, such as overlapping box pleats, are overlapped on purpose, so they are left alone. Fix crossings with a different piece using Ctrl + Alt pass-through).

You can change the radius and strength with **Smooth** and **Strength** in **Settings**. Pieces set to **Freeze** and pieces set to **Off** cannot be grabbed (if you try, it tells you so).


## Return to the shape before dressing with Back to Adjusted Shape {#back-to-adjusted-shape}

- Returns to the adjusted shape (the amount you moved by hand is kept). It does not run a simulation. With pieces selected, it is in their right-click menu and **AC9 Piece > Actions (3D Placement)**; with nothing selected, under **AC9 Garment > Actions** in the Properties editor. To dress again, press **Simulate** after **Back to Adjusted Shape**.
- If you select pieces and then press it, at that moment only those pieces in the dressed garment (both sides of a left/right pair) return to the adjusted shape. The panel shows "Next: 2 piece(s) from placed". The next **Simulate** sews those pieces in from their current shape and continues the others from the result. You may also move the returned pieces with the gizmo before pressing **Simulate**.
- If you press it with nothing selected, it discards the result for the whole garment and returns to the adjusted shape (a confirmation appears). The next **Simulate** dresses from the start.
- How to undo: Ctrl+Z undoes it (the job folder remains).

## Edit the shape of a frame by hand with Fix This Frame {#fix-this-frame}

- **While frames are playing, press this before fixing in Sculpt or Edit Mode.** It makes the frame shown on screen the garment's actual shape, stops playback, and goes straight into Sculpt Mode (the small button on the right goes to Edit Mode). After you fix it, press **Simulate** and it continues from the shape you fixed.
- When to use it: when a collar flipped over in the simulation, cloth sank into the body, or cloth got tangled, and fixing it yourself is faster. Choose the frame you want to fix on the timeline.
- Pressing it stops the playback of the frames (Ctrl+Z returns to playback).
- It appears only while frames are playing (after a run with **Keep Simulate Frames** on, or after a failed run). When there are no frames, the garment's shape is the mesh itself, so you can select the garment and sculpt without pressing it.
- If you forget to press it and sculpt while frames are playing, a red warning appears in the viewport ("Playing frames: hand edits are not visible / Press "Fix This Frame" first (Ctrl+Z returns to playback) / If you do not need the frames, press "Delete Frames""). While frames are playing, edits do not show in the shape.
- As simulation continues, the seams, body and fabric affect the shape you edited. Stop soon after restarting to retain as much of the edit as possible.

## Keep the motion with Keep Simulate Frames {#recording-progress}

- **Keep Simulate Frames**, at the top of **AC9 Run > Settings** or in the add-on preferences. It is a setting of this PC, not of the file. Off by default.
  - Off: after a normal finish or a stop by you, only the shape where it stopped is kept (no frames).
  - On: up to 1,500 frames are recorded from the start of the simulation for playback on the timeline. Longer recordings use more disk space. Calculation continues after the limit and the last shape is kept.
  - A failed run keeps its frames either way (even when off), so you can see where it broke. The status line then says "The run failed, so the frames were kept (press "Delete Frames" if not needed)".
- **Delete Frames**, inside **Settings** right below the switch: deletes the frames now there and their files. The garment stays in the shape you see now. It cannot be undone. It is grayed out when there are no frames, and asks for confirmation when pressed.
- **Delete Old Runs**, in **Settings > Log and Saved Runs**: **Saved Runs: n MB** is the size of the old simulation result folders beside the .blend. Pressing the button cleans them up. The latest run of each garment stays, and the garment's shape and frames do not change. **Keep Old Runs** in the add-on preferences keeps them from being cleaned up.
- Press Ctrl+S to save the garment shape in the .blend. Saving under another name does not duplicate frame files. To keep them, [back up the result folder](../saving.md#backup) before deletion.

## Result and status display

When you stop the simulation, **Result** in **AC9 Garment** on the Properties editor shows what the result is (if you stopped it, `(stopped)`), the date and time, the frame count, and the time taken.

![The AC9 Garment panel, with Result at the bottom](../img/d_result.png)

- `Shape: Ctrl+S to keep it` is a sign that the result shape has not yet been saved in the .blend (after saving it becomes `Shape: saved in the blend`). For a file that has never been saved, `Shape: file never saved`.
- `Frames: on the timeline` is a sign that the frames can be played back. After **Fix This Frame**, it is `Frames: off (shape kept)`; after the frames were deleted (after a run that did not keep frames, or after **Delete Frames**), it is `Frames: dropped (shape kept)`.
- The last line is the job folder name; open it with **Open**. If it cannot be found (for example, you passed along only the .blend), `Result: folder gone` and `Shape stays in garment` appear. The shape remains in the garment and you can continue from it.
- Opening **Log and Saved Runs** in **Settings** below the status display shows the whole status of the last run and **Log** (the whole previous log). If something looks wrong, please include the contents of **Log**.

## Experimental Features

When you turn on **Experimental Features** in the add-on preferences (Edit -> Preferences -> Add-ons -> AC9 Cloth Sim), features that are still being tried appear. It is off by default, and this manual is written for the screen with it off.

- **Phase Sim**: sews step by step and stops by itself once all the set steps are done. To keep frames after successful completion, turn **Keep Simulate Frames** on. When off, only the last shape remains.
- How the seams pull together, and a piece's **Layer**.

[Piece Roles (Experimental)](roles.md) explains roles and Phase Sim. Roles are not required for normal Simulate.

## Record runtime anomaly candidates (experimental) {#anomaly-recording}

Enable Experimental Features to show Record Run Anomalies under Settings. It is off by default; enable it before starting Simulate.

It records candidates such as movement, opposing seam pulls, and flip-overs, and normally continues running. Read stage, frame, and target under Settings > Log. Recording off, recording with no candidates, and recorded candidates are different states. A good garment can also produce candidates.

These are historical run records, separate from current-shape diagnosis; they do not repaint past locations red. The normal crossing guard remains independent. Recording may use a one-shot start rather than a prepared fast session.

Disabling Experimental Features ignores a saved checkbox in normal UI runs while retaining the saved value.
