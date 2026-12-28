---
title: Place Pieces in 3D 🎦
sidebar_position: 10
---

# Place Pieces in 3D 🎦

Place the flat pattern around the body and prepare its starting shape for sewing. Placement does not run a cloth simulation. Check the arrangement before simulating, and use Diagnose when you need to investigate penetration or intersections.

<iframe class="manual-video" width="640" height="360" src="https://www.youtube.com/embed/iIVDpzvoz5w?cc_load_policy=1&amp;cc_lang_pref=en&amp;hl=en&amp;playsinline=1" title="AC9 Cloth Sim: placing pieces in 3D" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen></iframe>

※ Button locations changed in 0.7.0 and 0.8.0. On the Work Screen, **3D Placement** is in the toolbar on the right side of the 3D view. Actions for selected pieces are available in the right-click menu or the **Tool** tab on the right. See [Find Your Way Around the Work Screen](screen.md) for details.

[Watch on YouTube](https://www.youtube.com/watch?v=iIVDpzvoz5w)

If the video plays in Japanese, choose **Settings → Audio track → English** in the player.

| What you want to do | Where to start |
|---|---|
| Place pieces around a body for the first time | [Body and guides](body-and-guides.md), then [placing pieces](#place-pieces) |
| Check penetration or overlapping cloth | [Diagnosis](diagnosis.md) |
| Move a piece toward its sewing partner or tidy its shape | [Preparing the shape](#prepare-shape) |
| Return to a previous placement or flatten a piece | [Restore operations](#restore-shapes) |
| Change how paired pieces follow each other | [Pair placement](pairs.md#pair-placement) |


## Placed and adjusted shapes {#shape-stages}

The same piece has different shapes at different stages.

| Shape | After |
|---|---|
| Flat pattern | Drawing or import |
| Placed shape | Wrapping onto a guide or laying flat, before hand movement or vertex edits |
| Adjusted shape | Movement, rotation, vertex edits and folds that prepare the start shape |
| Simulated shape | Sewing and simulation |

![The same sleeve as pattern, placed, adjusted and simulated shapes](../img/concept_shapes.png)

The diagram compares four shapes of the same sleeve. Without further adjustments the placed and adjusted shapes coincide. Before [restoring](#restore-shapes), decide which hand adjustments to retain.


## Place pieces around the body with 3D Placement {#place-pieces}

1. Choose **3D Placement** in the toolbar on the right side of the 3D view.
2. Click a piece in the pattern view. **Shift+click** adds pieces to the selection.
3. In the 3D view, point at the desired guide. Before you click, the area the pieces would go on and their outline show faintly. When they snap to a center line, that line shows in white.
4. **Click** where you want them. To set the position before letting go, press and move (on a cylinder, moving along its axis changes the height and moving across it goes around). Hold **Ctrl** to turn snapping off.
5. Placing deselects the pieces. **Esc** deselects them without placing; so does a **right-click** while they follow the cursor (otherwise a right-click opens the menu).

![Pieces placed around the front, back, arms, and neck](../img/d_placed.png)

The shape visible when you release is the starting shape for simulation. Check front/back, left/right, and that sleeve caps point toward the shoulders. Placement bends a piece around a guide; it does not stretch it to follow body detail or automatically push penetration out.

### Reposition and adjust

[![Click to place a piece, select it again, and drag to adjust it](../../ja/img/placement-adjust-labeled.gif)](../../ja/img/placement-adjust-labeled.gif)

This example places a piece with a click, selects it again, then drags and releases to confirm its new position.

- To reposition a piece, click it in 3D, then click its new location.
- Press on a placed piece and drag to slide it from where it is. Placing it on a guide resets free movement and rotation made with G, R, or the gizmo, while retaining placement tilt and fold settings. Selecting alone or cancelling does not reset them.
- Switch to **Whole Pieces** to adjust in 3D with the gizmo, **G**, or **R**. **W** switches the gizmo between movement and rotation.
- For height or tilt adjustments, open **3D Placement** in the selected piece's Properties editor. Enter free movement and rotation under **Location & Rotation** after placement.
- Multiple pieces are placed as a group, preserving their pattern arrangement. Box-select with Whole Pieces by dragging from empty space; Shift adds and Ctrl subtracts.
- A linked partner is placed as a mirror image. Starting the drag on the mirrored member still places the member you touched at the location you choose.

To place a simulated piece again, first use **Back to Adjusted Shape**. For moving it while keeping the simulated shape, see [hand edits after simulation](#after-simulation).

See the [3D Placement settings table](placement.md#piece-placement-settings) for ends, wrap, height and related controls.

<a id="inside"></a>

### Place inside a guide or turn a piece over with Inside and Flip Over {#place-inside-a-guide}

Use **Inside** to place a piece on the inside of a guide with the face of the cloth turned in, as for a lining.

![The 3D view. 1: the 3D Placement tool, 2: Inside, at the top](../img/d_place_inside.png)

1. Choose **3D Placement** (1). **Inside** (2) appears at the top of the 3D view. It is not shown while another tool is active.
2. Turn **Inside** on and place the piece. It passes through the near face and goes on the inside of the far face.
3. Press it again to go back to placing on the outside. It is off by default.

To change a piece after placing it, select it and press **Flip Over**. A piece wrapped round a guide goes to the inside of it with its face turned in, and back out when you press it again. A piece laid flat turns over where it lies; one on the face of a box guide also goes to the other side of that face. Its pair follows. Flip Over is under **3D Placement** in **AC9 Piece**.

[![Switch between outside and inside placement on a cylinder guide](../../ja/img/inside.gif)](../../ja/img/inside.gif)

This example uses a cylinder guide without a body and compares the outside and inside previews before confirming.

## Place pieces flat {#flat-placement}

To place on the ground, **placement guides must be unavailable**. When the body and its guides are available, starting a drag in empty space does not place a piece on the ground.

### Place on the ground at Z = 0

1. Choose 3D Placement, then select the pieces in the pattern view.
2. If no body is needed, clear the Body field in the N sidebar. To keep the body, hide it in that 3D view **after selecting the tool**; selecting a body-using tool can show it again.
3. In the **3D view**, look down toward the ground from above at an angle. Start dragging at an empty ground location, rather than over a pattern or a supported placement object, then release at the destination.
4. Check that the piece is face-up at Z = 0.

A visible avatar not assigned as Body does not by itself enable cylindrical placement. Hiding only the guide drawing is different from hiding the body.

![The front and the back laid flat side by side on the ground in the 3D view](../img/d_flat_placed.png)

### Lay flat on a surface

Supported surfaces are the **Body, registered Collision objects and AC9 simulated garments**. Other unregistered meshes are passed through. See [Visibility and States](pieces.md) to register collision objects.

With 3D Placement, drag from the target surface and release. The piece aligns to the surface and is lifted 2 mm. Its up direction is world up projected onto the surface. This does not deform cloth to follow bumps, so adjust any penetrating parts. A piece already laid flat can be dragged along its surface.

Use **Orientation** in the Properties editor to rotate on that surface. At 0°, the pattern's top points up the surface (+Y on the ground); 90° turns it counterclockwise. Its location stays the same. The adjacent rotate button adds 90°.

On the ground, pieces snap near the center. Left/right pairs snap to Y = 0, front/back pairs to X = 0, and individual pieces to both. Holding **Ctrl** disables snapping.

Placed flat pieces can be simulated without a body. Turn **Floor (Z = 0)** on in AC9 Run to provide a floor for the cloth; this does not add an object to the scene. With no body, collision object, or floor, it sews without gravity, stops, and displays a reason.

## Adjust a piece's 3D Placement settings {#piece-placement-settings}

Select a placed piece and open **AC9 Piece > 3D Placement** in the Properties editor. These controls adjust its placed shape; an experimental role is not required.

![The front placed around the body, and 3D Placement in AC9 Piece](../img/d_piece_placement.png)

| Control | Purpose |
|---|---|
| Around (deg) / Height | Changes the position around a guide or along its height |
| Tilt (deg) | Tilts the piece relative to the guide; Flip Up/Down rotates it by 180 degrees |
| Ends | Chooses open, meeting or overlapping left/right ends. Sewing partners are specified separately by seams |
| Wrap / Wrap, Bottom | Curvature for open-ended pieces: 100% follows the cylinder and 0% is flat at the placement location. 100% does not mean one complete revolution. Lower bottom wrap opens the hem |
| Fit to Pattern | Determines bottom wrap from the pattern shape |
| Overlap / Stretch (x) | Overlap amount when one end covers the other, or circumferential scale for a closed placement. 1.00 is the original length |
| Location & Rotation | Numerically moves or rotates the placed object. This differs from guide-relative height/angle. With multiple selections, check the piece name shown |

Flat placement shows an in-plane direction instead of guide-relative angle, height and tilt. Available controls depend on the placement method and Ends choice.

### Choose how the ends meet with Ends {#ends-examples}

Use **Ends** to choose how to place the left and right ends. From left to right: **Open**, **Closed**, **Left on Top**, and **Right on Top**. Left and right refer to the pattern's width direction.

[![End placement examples: Open, Closed, Left on Top and Right on Top, from left to right](../img/placement_ends.jpg)](../img/placement_ends.jpg)

### Open the hem side with Wrap, Bottom {#wrap-examples}

Reducing **Wrap, Bottom** opens the hem in the placed shape. The left example follows the cylinder; the right uses **Wrap: 100%** and **Wrap, Bottom: 75%**.

[![Wrap comparison: cylindrical placement on the left; Wrap 100% and Wrap, Bottom 75% on the right](../img/placement_wrap.jpg)](../img/placement_wrap.jpg)

## Prepare the shape before simulation {#prepare-shape}

These tools prepare a starting shape without physics calculation. Select the pieces first. The buttons are in a placed piece's right-click menu and in the Properties editor's **Tool** tab, **AC9 Piece > Actions (3D Placement)** (grayed when they cannot run; hover for the reason). If a simulated piece asks for Back to Adjusted Shape, return it before using the tool.

| What you want to do | Tool | Check afterward |
|---|---|---|
| Bring a piece toward its sewing partner | Part to Seam | Resulting shape, reported gap, and stretch |
| Move overlapping cloth outward | Move Outside | Destination and reported movement distance |
| Move out of the body and restore edge lengths | Settle | Diagnose remaining penetration and intersections |

### Bring a piece to its sewing partner with Part to Seam {#part-to-seam}

1. Select the piece and press **Part to Seam**.
2. Click a target. **Shift+click** adds/removes targets; **A** selects all partners.
3. **Enter** applies; **Esc** cancels.

![A hem band before and after Part to Seam](../img/d_move_to_seam.png)

Left: before. Right: after. The band below the bodice moves up close to the edge it is sewn to.

The tool applies folds, brings sewing points to the selected partners, moves out of the body, and restores edge lengths. Last, it moves the whole piece 8 mm outward with its shape kept, so it does not look like the same cloth as its partner; Simulate closes the seams. Partners can be placed or simulated. Press Move Outside to move it farther out.

**The target selection applies to this placement operation only. Other seams remain enabled for the next simulation.**

If reaching the partner would require excessive stretch, such as more than 1.5 times, the tool keeps the shape and moves it near the selected targets, reporting the remaining gap. Simulate closes that seam. Collapsed triangles prevent application. Earlier hand placement, vertex edits, and folds are kept separately; repeating the tool does not overwrite that reference shape. After changing Fold Angle, run Part to Seam again.

### Bring cloth outward with Move Outside and Settle {#move-outside-and-settle}

**Move Outside** keeps the selected cloth's current shape and moves it 8 mm outward; press it again to move another 8 mm. Outward is the way the cloth faces, away from the body; for cloth wrapping the body, the way the body's nearest surface faces. Cloth that lands in the body or through other cloth is moved anyway, and a line at the upper left says so. It needs no sewing and works with placed or simulated shapes. A linked pair moves with its mirrored partner.

**Settle** moves out of the body and restores edge lengths. Diagnose afterward to check remaining penetration or intersections.


## Choose a restore operation {#restore-shapes}

Check which hand adjustments you need to retain before restoring. Off is a simulation state, not a way to remove placement. The buttons for the selected pieces are in their right-click menu and **AC9 Piece > Actions (3D Placement)**; the ones for the whole garment are under **AC9 Garment > Actions**, shown with nothing selected.

| Operation | Destination and retained information | What is removed; targets |
|---|---|---|
| Back to Adjusted Shape | After simulation, the adjusted starting shape including Part to Seam adjustments; before a simulation result exists, the shape before Part to Seam | Simulated result or the Part to Seam move. Earlier hand placement, vertex edits, and folds stay |
| Back to Placed Shape | Shape rebuilt from current placement settings, on guides or flat | Hand movement and shape edits. Return simulated pieces to the adjusted shape first |
| Back to Flat | Flattens at the current 3D location and orientation without moving the center | Curvature and hand adjustments. A simulated piece becomes a flat placed piece |
| Return to Unplaced | Keeps pattern, internal lines, fold settings, notches, sewing, and fabric so you can place from 2D again | Selected pieces' 3D placement, movement, hand edits, and stored shapes |

With nothing selected, all four operations target the whole eligible set after confirmation (Return to Unplaced: every placed piece). Linked partners return together. Return to Unplaced is unavailable during calculation and can be undone with **Ctrl+Z**.

If restoration records are missing, or topology or pairing changed after Part to Seam, an unsafe restore shows a reason. Undo the changes or use Back to Placed Shape to place again. See [shape stages](#shape-stages) for the different shapes.

The diagram below shows three ways to restore a shape. For what **Return to Unplaced** keeps and removes, see the last row of the table above.

![Shapes retained and adjustments removed by restore operations](../img/concept_restore.png)

## Hand edits after simulation {#after-simulation}

1. Choose **Whole Pieces**, **3D Placement**, or **Edit Pieces**, then click a simulated piece. A gizmo appears at its center. **Shift+click** adds pieces.
2. Move or rotate the gizmo with **G/R** to fix penetration and the like.
3. Press **Simulate** to continue from the current shape. Large moves of a sewn piece can be pulled back by its seams.

Post-simulation edits affect the selected side, unlike linked placement. Newly added pieces appear in their placed shape and are sewn in the next simulation.

A clicked location in 3D is marked by a red dot at the matching pattern location, and vice versa. Click empty space to clear the dots. Adding to selection or box-selecting leaves them in place.

Selection clicks alone do not enter Undo history. **Ctrl+Z** undoes the preceding move or placement instead.


## Experimental: lay a band along a sewn edge with Band on Edge {#experimental-band-on-edge}

**Band on Edge** is experimental. It places a band along a partner's sewn edge, including its width. Target selection is the same as Part to Seam.

## If "Resolve saved shape" appears {#saved-shape-warning}

A red notice can appear when the selected piece's saved-shape basis cannot be identified. Its presence in an example image does not add a step everyone must perform. If it appears on your screen and you need to move that shape, choose what to retain.

- **Back to Adjusted Shape** removes a dressed result and returns to the shape at simulation start, keeping hand moves, shape edits and folds. Before simulation, if Part to Seam has been used, it returns to the shape before that operation.
- **Back to Placed Shape** rebuilds the shape from current guide/flat-placement settings and discards hand moves and shape edits. For a dressed garment, first use Back to Adjusted Shape.

Save a separate copy if you need the current shape, and compare the [restore operations](#restore-shapes) first.

If placement or diagnostic marks are hidden, check the view's **Overlays**. **Diagnosis Display** chooses which diagnostic marks or surface colors appear. These settings affect display, not the garment's shape or calculation.

## Related pages

- <a id="body-and-guides"></a>[Body and guides](body-and-guides.md): choosing the body, the automatic guides, editing guides.
- <a id="add-guides"></a>[Add cylinder and box guides](body-and-guides.md#add-guides): adding and removing guides.
- <a id="diagnosis"></a><a id="read-the-result"></a><a id="switch-the-display"></a><a id="when-to-diagnose-again"></a><a id="scope-and-limits-of-diagnosis"></a>[Diagnosis](diagnosis.md): check an adjusted or dressed shape for penetration and intersections without moving it.
- <a id="diagnosis-examples"></a>[Diagnosis examples](diagnosis.md#diagnosis-examples): marks, surface colors, candidates and unchecked results.
- <a id="pair-placement"></a><a id="the-mirror-center-for-flat-placement"></a>[Change pair placement](pairs.md#pair-placement): linking, one-time copies and the mirror center for flat pairs.
