---
title: Alter a pattern
sidebar_position: 4.2
---

# Alter a pattern

This page covers notches, darts, Cut Along Line, Slash and Spread, Parallel Line and Extend Outline. Each of these adds lines or cuts to the pattern, or rebuilds its outline, for you. To move points and edges yourself, see [Edit the pattern's shape](edit-shape.md).

All of them are used with the **Edit Pieces** tool. For the window where you enter values, see [Enter numbers in the input window](edit-shape.md#input-window). For how the altered pattern reaches the garment, see [Carry 2D edits to the 3D garment](update-3d.md). Making an internal shape a hole, or a new piece from it, is in [Draw pieces and internal lines](pattern.md#draw-pieces-and-lines).

## Mark where to sew with notches {#notches}

[![Press N to add one notch, then drag it along the outline edge](../../ja/img/notch-edit.gif)](../../ja/img/notch-edit.gif)

Point at an outline edge and press N, then drag the notch to reposition it. The short yellow line is the notch.

With Edit Pieces, point at an outline edge or an internal line and press N to add a sewing alignment mark. **Add Notch** in the right-click menu adds one too. Drag a notch to reposition it. Mark the matching edge as well and inspect **Lengths & Notches** for the seam. A seam sewn along an internal line is matched notch to notch, as on the outline.

A notch on an internal line is drawn as a short line across it. When you move the line, add points, scale it or join it, the notch stays at the same place on the line. Cutting along a line turns its notches into outline notches on both pieces. The notches on a line you slash and spread are removed with it. A grain line, and the first and last 2 mm of an open line, cannot take a notch.

## Shape the cloth with darts {#darts}

A dart takes up a wedge of fabric to form volume. Use **Move Dart** to reposition it.

- Add a dart in **Edit Pieces**: right-click an outline edge and choose **Add Dart**. The mouth runs along the outline, and the apex goes straight inward. The seam that sews the legs together is created at the same time.
- When you select a dart's seam in **Seams**, the dart's angle and leg length appear below it. **Move** moves the selected dart to the outline point you click (the outline in between rotates around the apex, and the angle does not change). **Fold** shows the outline of the shape with the dart closed as a dotted line. If the outline would have a kink when sewn, **True Mouth** appears, and pressing it makes the mouth a shape that connects smoothly when sewn.

[![Add a dart during symmetric editing, preview its width and length, and apply](../../ja/img/dart.gif)](../../ja/img/dart.gif)

With symmetric editing enabled, right-click the side-seam edge on one side to add a dart. Preview its width and length, then apply to create darts and seams on both sides.

## Three commands for internal lines {#line-tools}

1. In Edit Pieces, right-click the **middle of an internal-line segment**. Endpoints and intermediate vertices have their own point menus.
2. Choose Cut Along Line, Slash and Spread, or Parallel Line.
3. For Slash and Spread and Parallel Line, enter the values in the window and apply.

| Command | What it does | Line it needs |
|---|---|---|
| [**Cut Along Line**](#cut) | Splits a piece into two | An open internal line from outline to outline |
| [**Slash and Spread**](#spread) | Opens the pattern to add room for flare or gathers | A line from outline to outline |
| [**Parallel Line**](#parallel) | Makes internal lines parallel to the whole source line | An internal line or an outline edge |

### Which line a command uses

- Each command targets the **entire internal line containing the clicked segment**. Selecting contiguous or separate segments, or multiple lines, does not batch these commands.
- Lines drawn separately are not joined when their endpoints touch.
- Whole Pieces has the move, rotate, scale, and delete operations rather than these three commands.

## Split a piece with Cut Along Line {#cut}

This splits a piece into two and adds a seam along the cut. For a front opening, delete that new seam with Edit Seams.

![A piece before the cut, and the two pieces after it with a seam along the cut](../img/d_cut_line.png)

Left: before the cut. Right: after it. The line in the middle is the seam added along the cut.

- A cut crossing another ordinary internal line is refused without changing the pattern.
- When you cut a dressed piece, both resulting pieces retain the original drape.
- Undo and Redo of a 3D move or rotation restore the garment and gizmo together, including the displayed frame and cache state.

## Make flare or gathers with Slash and Spread {#spread}

Flare opens like a fan around one end of the line. Gathers open in parallel, perpendicular to the line. In the window, set the amount, the way it opens, the hinge end and the side that moves (A / B).

[![Increase the flare opening, check the preview, and apply Slash and Spread](../img/slash-spread.gif)](../img/slash-spread.gif)

Starting with the input window already open, this example keeps Flare, Start, and Auto selected while increasing Spread from 30 mm to 50 mm. The light blue line is the outline before applying.

## Add internal lines with Parallel Line {#parallel}

This makes internal lines parallel to the whole source line. **To the Outline** in the window controls whether the ends are extended or trimmed to the outline.

![One internal line, and the same piece with two parallel lines added on each side](../img/d_parallel_line.png)

Left: the original line. Right: two parallel lines added on each side.

- When To the Outline is off and an offset would leave the piece, the preview explains why and blocks Apply. Turning it on extends or trims the ends to the outline.
- During symmetric editing, a source endpoint connected to the center axis stays connected there instead of extending through the opposite half. Distances that cannot connect the outline and axis within the source half are refused.
- New lines keep the source's divisions as editable points. Curved spans have editable handles immediately; drag the vertices or handles to adjust the result. No C conversion is needed.
- Extra editable points may be added to reproduce the curve, but not every fine drawing point becomes an editable point.
- At outside corners, required extensions are straight segments rather than stretching a curve backward. An offset that reverses direction because its distance is too large is refused.
- Older parallel lines are not reconstructed automatically: recreate them from their source.

## Add cloth outside the outline with Extend Outline {#extend}

1. In **Edit Pieces**, select outline edges. Disconnected edges and the full outline are supported.
2. Right-click an edge and choose **Extend Outline...**. The same button is under **AC9 Edges → Actions** in the Properties editor. The input window opens in the pattern view.
3. Enter the width to add fabric outside each selected edge. To use another method, choose it from the table below.
4. Check the preview and apply. The pattern data stays unchanged until confirmation. Cancel leaves it untouched; one Undo reverses a confirmed extension. The original edges remain as internal lines.

[![Preview a 40 mm outline extension, then check the applied 2D and 3D shapes](../img/outline-extension.gif)](../img/outline-extension.gif)

Starting with Extend Outline open, this example sets Width to 40 mm and applies it. The 3D view is on the left and the pattern is on the right. The original edge remains as an internal line. Move seams to new outline is off in this example.

| Method | Direction |
|---|---|
| **Width from outline** (default) | Extends each selected edge outward by a perpendicular width, without choosing an axis |
| **X/Y displacement** | Extends every selected run in the same direction. Positive X is right; positive Y is up |

### Move seams to the new outline

- **Move seams to new outline** starts off for each operation. Off keeps sewing at the original positions and leaves the new outline unsewn. On moves sewing to the new outline at the same fractions along the edges, and may include the added side edges.
- Pink lines preview the sewing paths. Existing internal lines stay in place.

### Choose the corner treatment

| Corner treatment | Shape | Internal lines that remain |
|---|---|---|
| **Connect corners** (default) | Adjacent sloped edges also move outward and meet at the intersection of their parallel offsets | The original edges. For the full outline, one closed line |
| **Each edge** | Extends separate bands without filling the outer corners. Three selected edges of a rectangle produce three bands attached to the original piece | One independent line per original outline edge: three edges produce three lines, and all four edges produce four open lines. Set fold angles separately for each line |

### How extending by width works

- Sharp corners keep their pointed shape, so a tip can travel farther than the entered width.
- New curved boundaries use a finely sampled polyline; the retained internal line preserves the original curve controls. Use the existing C operation to fit an editable Bezier curve to the new boundary if needed.
- With **Each edge**, smoothly joined edges do not gain a gap, and curve samples do not create extra lines. Previously saved internal lines are not split automatically.
- With **Each edge**, a sewn interval crossing a corner follows the new outline, including the side edges of the cut-in at the corner.

### When an extension is refused

To extend the edge of a linked clone, including a piece in an array, select the piece and press **Unlink Clone** first. Shape edits to that piece then become independent of the other clones.

The whole operation is rejected, and the pattern data is not changed, if it removes original material, leaves an original path outside the interior, creates intersecting or overlapping boundary edges, or uses a width that erases or reverses a segment. Check the reason and correct the values.
