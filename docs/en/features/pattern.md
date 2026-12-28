---
title: Draw and copy patterns
sidebar_position: 4
---

# Draw and copy patterns

This page covers drawing new pieces and internal lines, and making more pieces of the same shape. To change a pattern you drew or imported, see [Edit the pattern's shape](edit-shape.md). For darts, slash and spread, outline extensions and the like, see [Alter a pattern](alter-pattern.md). Buttons are in [Buttons (experimental)](fasteners.md).

## Draw a new pattern

Choose tools in the toolbar at the left of the pattern view (they are also under **Tools** in the sidebar's **Pattern** panel). If you have not created a garment yet, pick a tool and draw: the pattern and its AC9 Item are made for you.

| What you want to do | Tool |
|---|---|
| Draw a piece with a free outline | Draw Piece |
| Make a rectangular or elliptical piece | Rectangle Piece / Ellipse Piece |
| Draw a line inside an existing piece | Internal Line |

For a complete first exercise, follow [Your first garment](../first-garment.md).

## Draw pieces and internal lines {#draw-pieces-and-lines}

- **Draw Piece**: draws a new piece. Click the corners in order, then click the first corner again (or press Enter) to close it. Numbers set the edge length, Shift snaps to 15° steps, and Backspace goes back one step.
- **Rectangle Piece** and **Ellipse Piece**: draw a rectangular or elliptical piece by dragging or clicking two points. Shift gives a square or circle, and Alt draws from the center. To set the size by numbers, right-click the piece afterwards (with **Whole Pieces**) and use **Numeric Input...**.
- **Internal Line**: draws an internal line inside a piece (dart legs, pocket positions, fold lines, and so on). Click points one after another and press Enter to finish. If you draw 3 or more points and then click the first point, it becomes a closed shape (you cannot make a shape that crosses itself). Shift snaps to 15° steps (it keeps the angle even on the outline).
- **Internal Rectangle** and **Internal Ellipse**: draw a shaped internal line inside an existing piece. An ellipse is made of 4 curve sections, and you can adjust its shape by dragging the points.
- Later, with **Edit Pieces**, you can add points (K), move them, delete them (X), and turn them into curves (C) on a drawn internal line.
- For a closed shape: the hole and the two Clone items are in the **Actions** of Properties editor > "AC9 Internal Line" and in the right-click menu; picked with Whole Pieces, **Delete** (the whole line) is there too. A shape made into a hole reads "A hole" in the Properties editor.
  - **Convert to Hole**: makes the inside of the shape a hole (the cloth is removed). Press it again to fill it (**Fill Hole**). Shapes that touch or cross the outline, overlap other holes, or have a fold or elastic attached cannot be made into a hole. The matching shapes in a left/right pair and on the opposite side of the center line change too.
  - **Clone as Pattern**: makes a new piece with the same shape as the figure (for example, making a pocket from the position where you drew it). The fabric is the same as the original piece, and it has no seams. Move the pointer into the pattern view and click to place the copy. The figure remains in the original piece.
  - **Clone as Pattern (+Sew)**: makes it the same way, and also sews an edge of the new piece to a section of the figure.
- **Delete Piece** (a piece's right-click menu, or **AC9 Piece > Actions (Pattern)** in the Properties editor): deletes the selected pieces. Their seams, placement, and fold lines are deleted along with them.

See [Folds](fold-roles.md) for internal-line fold settings and the conditions for changes during Simulate.

## Make more pieces of the same shape {#copies}

Choose by whether the copies should keep the same shape afterwards.

| What you want | Use | Shapes linked |
|---|---|---|
| Copy a piece, then edit each one separately | **Duplicate** | No |
| Use several pieces of one shape (pockets, for example) | **Clone** | Yes. Edit one and all of them take the same shape |
| Lay pieces of one shape out at equal spacing (belt loops, for example) | **Array** | Yes. The count and spacing can be changed later |
| Make a symmetric left and right pair | **Mirror Copy** ([Pairs and Center-Line Symmetry](pairs.md)) | Yes, mirrored |

![Five pieces in an array. The leftmost one was edited, and the other four took the same shape](../img/changelog_080_clone.png)

### Make separate copies with Duplicate {#duplicate-a-piece}

1. Select the pieces and press **Duplicate** in the right-click menu, or in **AC9 Piece > Actions (Pattern)** in the Properties editor.
2. Move the pointer into the pattern view and click to place the copies.

- Seams, the elastic of internal lines, buttons (experimental) and the other parts held between the copied pieces are copied too; a seam to a piece you did not copy is not. You can edit the copies independently.
- Before the click, Esc or right click cancels the entire copy. After confirmation, one Undo removes the complete copy operation.
- Multiple copies move as one group, with the center of the copy corresponding to the active source piece at the pointer. Positioning on the pattern is separate from 3D placement.
- Mirror Copy, Clone as Pattern and Clone as Pattern (+Sew) use the same click placement from buttons, context menus and Shift+D.

With **Duplicate** and both **Clone as Pattern** options, a copy of a placed piece appears slightly outside the original, following its shape. If the original is unplaced, use **3D Placement**. Copies made during simulation appear in 3D at the next simulation start or when you press **Update 3D**.

### Keep shapes linked with Clone

**Clone** copies each selected piece and keeps the copy linked to its original: editing the shape (outline, internal lines, notches) of either one changes the other the same way. **Unlink Clone** makes it an ordinary piece.

- Each keeps its own position and rotation, and nothing is mirrored.
- Seams to other pieces are not linked; each piece has its own.
- Darts, Slash and Spread and extending an edge need the link cut first.
- A piece of a left / right pair cannot be cloned.

### Lay pieces out with Array

1. Select a piece and press **Array**. A small settings window opens, and the resulting layout is shown in light blue.
2. Type values in **Pieces per row** and **Rows**, or use the **−** and **+** buttons. Enter the distance to the next piece and to the next row in mm, from center to center, separately for horizontal (X) and vertical (Y).
3. Press **Apply** to lay out the selected piece as a group of clones. Canceling before you apply leaves the original pattern as it was.
4. To change it afterwards, select a piece of the array and open **Array Settings** from the right-click menu, or from **AC9 Piece > Actions (Pattern)** in the Properties editor. When you lower the count, the pieces to be deleted are shown in red. Press **Apply** to confirm.

- Raising the count adds pieces at the end, lowering it deletes the last ones, and pieces moved by hand stay where they are.
- When the original is sewn to an internal line of another piece, each new piece gets a copy of that line and is sewn to it. Pieces with nothing to be sewn to come out unplaced in 3D (place them with **3D Placement**).

### Use pieces in another pattern with an item preset {#use-a-piece-in-another-pattern}

<a id="item-preset"></a>

To use pieces in another pattern, save them as an [item preset](presets.md).

## Operations on other pages

These operations are explained on their own pages.

| What you want to do | Page |
|---|---|
| <a id="edit-an-imported-pattern"></a><a id="try-moving-a-corner"></a><a id="whole-pieces-and-edit-pieces-operations"></a><a id="whole-pieces-pieces-and-internal-lines-as-a-whole"></a><a id="how-the-selection-frame-works"></a><a id="3d-and-the-fabric-direction-when-you-move-a-piece-in-2d"></a><a id="edit-pieces-corners-edges-and-the-points-of-internal-lines"></a><a id="undo-and-blenders-keys"></a>Move and rotate pieces, move corners and edges | [Edit the pattern's shape](edit-shape.md) |
| <a id="snapping-dimensions-and-display"></a><a id="units-and-dimensions"></a>Set positions and sizes by snapping or numbers | [Snapping and dimensions](edit-shape.md#snap) |
| <a id="connect-vertices"></a><a id="how-connections-work"></a>Connect and separate vertices | [Vertex connections](edit-shape.md#connect-vertices) |
| <a id="navigate-while-entering-values"></a>Enter numbers in the input window | [The input window](edit-shape.md#input-window) |
| <a id="notches-darts-and-slash-and-spread"></a><a id="add-notches"></a>Add notches | [Notches](alter-pattern.md#notches) |
| <a id="add-a-dart"></a>Add a dart | [Darts](alter-pattern.md#darts) |
| <a id="cut-or-spread-along-an-internal-line"></a><a id="which-line-a-command-uses"></a><a id="how-cut-along-line-works"></a><a id="how-parallel-line-works"></a>Cut or spread along a line, add parallel lines | [Three commands for internal lines](alter-pattern.md#line-tools) |
| <a id="extending-an-outline"></a><a id="move-seams-to-the-new-outline"></a><a id="choose-the-corner-treatment"></a><a id="extend-by-width-from-the-outline"></a><a id="when-an-extension-is-refused"></a>Extend an outline | [Outline extension](alter-pattern.md#extend) |
| <a id="leftright-pairs"></a>Work on a left/right pair, or on one piece symmetrically | [Pairs and Center-Line Symmetry](pairs.md) |
| <a id="update-3d"></a><a id="choose-when-edits-reach-3d"></a><a id="how-edits-are-carried-over"></a>Carry pattern edits to the garment in 3D | [Carry 2D edits to the 3D garment](update-3d.md) |
| <a id="buttons-fasteners"></a>Add buttons | [Buttons (experimental)](fasteners.md) |
