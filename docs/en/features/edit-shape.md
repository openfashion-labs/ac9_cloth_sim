---
title: Edit the pattern's shape
sidebar_position: 4.1
---

# Edit the pattern's shape

This page covers changing a pattern by moving its pieces, corners, edges and internal points yourself. Imported and hand-drawn patterns use the same tools. For commands that add lines or cuts for you, such as darts and slash and spread, see [Alter a pattern](alter-pattern.md). For how edits reach the garment, see [Carry 2D edits to the 3D garment](update-3d.md).

## Choose a tool {#choose-tool}

Choose tools in the toolbar at the left of the pattern view (they are also under **Tools** in the sidebar's **Pattern** panel).

| What you want to do | Tool |
|---|---|
| Move, rotate, or resize a whole piece | Whole Pieces |
| Change its shape by moving corners, edges, or internal points | Edit Pieces |

Select a tool and move the pointer over the pattern; targets the tool can work on are highlighted.

![The pattern view toolbar, where you choose drawing and editing tools](../img/d_toolbar.png)

### Try moving a corner

1. Choose **Edit Pieces**.
2. Move the pointer over a corner and drag it when it is highlighted.
3. Release to confirm. **Esc** cancels while dragging; **Ctrl+Z** undoes a confirmed change.

First check that the outline has changed in the pattern view. [Update 3D](update-3d.md#update-3d) or the next **Simulate** carries the edit to placed pieces and the dressed garment. Update 3D only carries the shape over. Press **Simulate** to recalculate the garment for the edited pattern.

## Move pieces and internal lines as a whole with Whole Pieces {#whole-pieces}

Click what you want to move, then drag inside its dashed frame.

![A sleeve selected with Whole Pieces, with the dashed selection frame in the pattern view](../img/d_whole_piece.png)

| Action | What it does |
|---|---|
| Click | Selects a piece or an internal line. Shift+click adds or removes. |
| Drag | Inside the selection frame, moves the selection. Everywhere else, starts box selection. |
| Drag from empty space | A box appears and selects the pieces it encloses (also internal lines on top of other pieces). |
| G / R / S | Move / rotate around the center / scale the selected items. For G, X/Y sets the axis, a number sets mm, Shift holds 0/45/90°, and whole pieces line up with the other pieces (Ctrl: no snapping). For R, a number sets the angle and Shift snaps to 15° steps. For S, X/Y scales in one direction only and a number sets the factor. |
| Shift+D | Copies the selected pieces (not a mirror image, and not made into a left/right pair). The copies follow the mouse until you click. Before confirmation, right-click or Esc cancels the entire copy. After confirmation, one Undo removes it. |
| F2 | Names the piece (for display). |
| X or Delete | Deletes the selected items. |

### How the selection frame works

- A two-tone dashed frame surrounds the selection. Dragging inside it and G/R/S act on the selection only; dragging from an unselected target or outside the frame starts box selection.
- While a selection frame exists, G/R/S transforms that selection even when the cursor is over another piece or empty space. Hovering alone never changes the target. Click to select a different target first. With nothing selected, G/R/S does nothing.
- Shift adds and Ctrl subtracts with box selection, including when starting inside a frame.
- While the selection stays the same, its frame rotates with the contents about the same pivot, including the next R. Esc cancels; Undo/Redo restores the matching frame. A changed selection or file load starts a new frame. Its orientation is not written into the grainline or 3D placement.

### 3D and the fabric direction when you move a piece in 2D

Moving or rotating a whole pattern piece in 2D preserves its current 3D position, shape and orientation. Rotation changes the warp and weft directions relative to the pattern; fabrics with directional properties respond accordingly during simulation.

## Move corners, edges and internal points with Edit Pieces {#edit-pieces}

Move the pointer over a corner or edge and drag it when it is highlighted.

![One corner of the front selected with Edit Pieces, and AC9 Edges in the Properties editor](../img/d_edit_piece.png)

| Action | What it does |
|---|---|
| Click | Selects a corner, one outline edge, or one internal-line span. Shift+click adds or removes (any number, across pieces). Clicking empty space clears the selection. |
| Click a face / Double-click | Shows the piece's attributes and its corresponding position in 3D; does not select the whole piece for moving. |
| Drag from empty space or from inside a piece | A box appears and selects the corners, internal nodes and spans it encloses. Shift adds, Ctrl removes. **Dragging inside a piece does not move the piece** (to move a piece as a whole, use **Whole Pieces**). |
| Drag | Moves corners, edges, curve handles, and internal nodes and individual spans. If you grab one of the selected corners, edges, or internal lines, everything selected moves together. While dragging, X/Y locks the axis, Shift locks to 0/45/90°, a number sets the length, and Ctrl turns snapping off. Right-click or Esc cancels. |
| G / R / S | Moves, rotates, or scales the selected corners, edges, and internal lines, using the center as the reference. |
| K | Adds a point to the edge or internal line under the cursor. |
| C | Turns a section of an edge or internal line into a curve, or back to a straight line. A curve gets two handles, and you can adjust its shape by dragging. |
| N | Places a notch on the outline or an internal line. You can slide a placed notch by dragging. |
| Right-click | Everything for what is under the cursor. Besides the keys above: **Add Dart** on an outline edge, **Move Dart** on a dart, **Parallel Line** on an outline edge (a dialog asks the distance and how many first). |
| Shift+D | Copies the selected pieces (or the piece under the cursor); the copies follow the mouse until you click. |
| X or Delete | Deletes the corner, internal line point (an end too) or notch under the cursor, or all the picked ones. A line keeps at least 2 points. To delete a whole internal line, right-click it and choose Delete Whole Line. |

Notches, darts, parallel lines and extensions are in [Alter a pattern](alter-pattern.md); the kinds of copies (Duplicate, Clone, Array) are in [Make more pieces of the same shape](pattern.md#copies).

## Snapping, dimensions and display {#snap}

- Snapping (on by default, Ctrl turns it off): when you move something, the distance (mm) to the outline and internal lines of the same piece appears, and it snaps to the center, equal spacing, and equal distance. When you move a whole piece, it aligns with the corners of other pieces.
- Dimensions: lengths appear on the edges and lines under the cursor, and the selected items show their length and the distance to their surroundings. **Numeric Input...** in the Properties editor moves the selected line or edge by a number: X and Y from where it is, or the distance to its surroundings. On a whole piece or a closed internal shape (right-click), it also has **Width** and **Height**: type the size, and it scales about its middle. Seam numbers appear only on the edge or line under the cursor.
- The operation hints in the header show only the keys that work on the item under the cursor. All the keys are in **Keys** at the bottom of the **Pattern** panel.
- Even before you hover, Edit Pieces shows outline points as filled dots, internal-line points as rings, and overlapping points as a ring around a dot.
- The 2D seam colors, matching lines and numbers appear with Add Seam, Add M:N and Edit Seams. **Show Seams with Other Tools** in Overlays adds a reference display with other tools. It does not grant seam-editing actions or change 3D seam visibility.

### Units and dimensions

Choose the length unit in **Setup > Units**. To set a piece's width and height, use **Whole Pieces**, right-click the piece, and open **Numeric Input...**. Select a piece and press **F2** to name it.

Grid snapping works only while the grid is visible. Turning Overlays off also hides the grid. If snapping does not work, check both grid visibility and the snapping settings.

## Connect and separate vertices {#connect-vertices}

Outline corners and their connected internal vertices move together. To separate just one:

1. Right-click the vertex and choose **Separate Vertex and Move**.
2. Hover over a choice to highlight the actual line. The wheel also switches candidates.
3. Choose the vertex to separate. Only that vertex is separated. Esc cancels.

Choices avoid the toolbar and sidebar.

### How connections work

- Explicit snapping to outline corners or outline-edge interiors reconnects supported endpoints. Moving an outline corner onto a separated internal vertex also reconnects it. Merely placing a separated endpoint nearby does not reconnect it.
- A change made only with an outline curve handle is not followed.
- While drawing or editing an internal vertex, you can snap its position to a vertex or edge of another internal line. This never connects the lines: if the target is reshaped later, the snapped vertex does not follow. XY and distance alignment between internal lines is not available. Explicitly select several lines to move, rotate, or scale them together.

## Enter numbers in the input window {#input-window}

**Extend Outline...**, **Numeric Input...**, **Parallel Line**, **Add Dart**, **Slash and Spread** and **Match Length** open a floating input window in the pattern viewport. Panning, orbiting and zooming preserve the values and light-blue preview; the pattern changes only when you apply. Drag the title to move the window.

Use **Apply** to confirm, or **Cancel** or the title's X to discard. Enter and Esc also work over the canvas. Inside a number field, Enter commits only the field and Esc restores its previous value. Copy/paste, text selection, Tab between fields, and horizontal value dragging (Shift for precision) are supported. Length fields accept units, arithmetic and parentheses, such as `1cm + 2mm`; function calls are not supported. Scroll inside the window when its fields do not fit.

## Undo and Blender's keys {#undo-and-keys}

- Undo with Ctrl+Z.
- The pattern piece objects are locked, so Blender's G/R/S does not move them. To move a piece, use **Whole Pieces**.
- With an AC9 tool in use and a piece selected, Blender's object keys (Alt+D, Ctrl+J, Ctrl+P, M and Ctrl+C) do nothing and the reason is shown: Blender's object copy, join, parent and move to a collection would break the pattern. Use **Shift+D** to copy pieces.
