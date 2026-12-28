---
title: Import and Update Patterns
sidebar_position: 3
---

# Import and Update Patterns

Choose how to bring in a pattern. You can also draw one by following [Your first garment](../first-garment.md).

What you do in the **Setup** panel of the N sidebar: bring a pattern into Blender, write the pattern out, and open the Work Screen. From the top: **Work Screen**, **Import** (presets, DXF, SVG, BOM, mesh), and **Export** (DXF, AC9 Cloth Retopo). The AC9 Items (the pieces of each garment) are listed, and made with **New**, in **Lists > Items**.

## Choose how lengths are shown with Units {#units}

- **Units** (**mm**, **cm**, **m**, **in**): the unit every length is shown in: the labels on the pattern, the measurement tables, and the fields such as a dart's width or a line's distance. You can type a length in any of these fields with its unit (for example `5cm`), and a number typed while dragging is read in this unit. Only **Particle Distance (mm)** stays in mm.
- This only changes how lengths are shown. The pattern's sizes do not change.
- The unit you press is remembered. **New** in **Lists > Items** and the imports switch a scene whose units were never changed (Blender's default meters) to that unit (mm at first). A scene whose units you set is left as it is.

## Import a BOM from CLO {#clo-bom}

Use a matching BOM and FBX exported from the same CLO garment.

### Export from CLO

In CLO, choose **File → Export → BOM(XML)** and specify a location and name. There is no export settings dialog. Import the XML inside the folder that is created.

Export the FBX with **Single Object**, **Unweld**, and **Thin**. The UV data needed for import is included even with **Unified UV Coordinates (PNG)** switched off.

These export steps and settings were checked in CLO 2026.1.224.

### Prepare the matching files

Keep BOM.xml and the garment FBX together. If exactly one FBX is in the BOM's folder, AC9 reads it automatically. With no FBX or more than one, use Add FBX after import. Do not substitute an FBX from a different garment.

**Import BOM** adds a garment; **Update Seams** re-reads only the seams of an imported garment and keeps its dressed shape.

### Import BOM

1. Put the garment's FBX, exported together with it, in the same folder as `BOM.xml`, as **the only FBX there**.
2. Press **Import BOM** in Setup and choose the `BOM.xml`.
3. Check that the pattern is laid out flat on the floor and the screen shows "○ pieces, ○ seams". The seams appear in the **Seams** list.

![the Setup panel (Work Screen and Import BOM numbered)](../img/d_setup_panel.png)

1 is **Work Screen** and 2 is **Import BOM**.

With a pattern in the scene it is added on its right as AC9 Items; the garments already there keep their dressed shape and placement. Reading the same BOM twice gives two garments.

#### When seams come in off or crossed

- **A marked seam that is off**: when no FBX was read, a seam whose sides differ in length by 1.43 times or more may be a false pair, so it **comes in switched off and marked**. If it is intended (gathered or eased), select the seam and switch it on.
- **A crossed seam** (right end to left end instead of right to right): this can happen if a piece was flipped front-to-back in the 3D garment software, because its 2D pattern is also mirrored left-to-right in the exported `BOM.xml`. Flip the piece back before you export. If you can't, delete the crossed seams in **Edit Seams** after import and sew them again with **Add Seam**.

#### How the import works

**FBX**

- With an FBX, the seams' partners and the garment groups are decided by where the pieces are sewn together in 3D. Seams whose sides differ a lot in length (a gather) come in switched on as they are.
- With no FBX or with two or more in the folder, none is read, and the BOM box says why in one line (no FBX, two or more, the pattern does not match). To read one afterwards, or one kept somewhere else, use [Add FBX](#add-fbx).
- Any UV export setting works: the UV left as the pattern layout, packed into a square, or each piece at its own origin. Each piece is found on the UV by its size and outline.
- If the FBX is of another garment, "The FBX's UV does not hold this pattern" is shown and the BOM is read alone.

**Pieces and seams**

- When one BOM contains several garments, the pieces are split into an AC9 Item per garment at import, and the partners of seams are decided within each item (a piece is never sewn to a piece of another garment). When the split of an item is not certain, one line in the BOM box says so.
- Hole shapes in the BOM (such as the diamond of a dart) are cut out of the piece (there is no cloth there).
- False seams that sew a piece to itself using a shared line are not imported. Seams that close the two ends of a band into a ring are kept.

### Reload only the seams with Update Seams {#update-seams}

Re-reads only the seams and keeps the dressed shape (after changing seams in the 3D garment software, for example).

1. Press **Update Seams** in the BOM box. The seams and automatic classification are updated from the BOM that was loaded.
2. Press **Simulate** to recalculate the garment shape with the updated seams.

#### How Update Seams works

- Kept: the dressed shape, placement, piece On/Off and Freeze, fabrics, roles, folds, and manually made seams, garment classification and names.
- It updates only when the shapes and references of all pieces match. A parallel shift of the BOM's 2D layout is tolerated, and the current pattern arrangement is kept.
- If the IDs of pieces, shapes, edges, or internal lines changed, or if a seam that you set by hand or that has references would disappear, nothing is changed and the reason is shown.
- For a garment with no FBX read yet, the only FBX in the BOM's folder decides the seams.

### Keep seams off the wrong pieces with Add FBX {#add-fbx}

Keeps BOM seams from landing on another piece or on a piece of another garment. Use it for a garment already imported, when the folder holds several FBX files, or when the FBX is in another folder.

1. Export the garment as FBX from the 3D garment software in the same state as the BOM (dressed as it is; any UV setting).
2. Press **Add FBX** in the BOM box and choose the FBX (**Replace FBX** once one has been read). The dressed shape and placement are kept.
3. Check that the BOM box shows "FBX: ○ / ○ seams". Pieces sewn together in 3D become the seams' partners, and pieces sewn to each other become one garment group.

When no FBX is used, the BOM box says so. Hover over the info mark at the right end of that line for the reason and what to do.

#### How an FBX decides the seams

- Why an FBX is needed: a `BOM.xml` names a seam's partner by a shape number and a line number. In a project that gathers several garments, or uses parts brought in from other files, several pieces can carry the same numbers, and the BOM alone cannot tell which one is meant.
- Seams of pieces that are not in the FBX (other garments, when the FBX holds only one) are decided from the BOM's numbers as before.
- A seam whose two sides lie a little apart on the FBX (a pocket sitting off the garment's body panel, up to 10 mm) comes in **switched off**, marked with the gap. If it is sewn, switch it on.
- A seam of pieces in the FBX that is not found in 3D comes in marked. Check it.
- If you choose the FBX of another garment, nothing changes and "The FBX does not hold this pattern" is shown.

<a id="move-to-item"></a>

### When one BOM contains several garments

The pieces come in split into an AC9 Item per garment. A red name in **Lists > Items** marks a split that may be wrong. To check and correct it, see [When a name is red](items.md#check). To use only one of the garments, see [Move only one item](items.md#one-item).

### Issues under investigation

If you import the BOM alone and add the FBX afterwards, seams that were automatically switched off may stay off. For a BOM containing several garments, the import order may also change the garment groups or the number of seams.

## Use other formats

### Import DXF and Export DXF

**Import**

1. Press **Import DXF** and choose a pattern in DXF-AAMA format. With a pattern in the scene it is added beside it as an AC9 Item.
2. Seams are not included in DXF, so sew the pieces together with **Edit Seams** and **Add Seam**.

**Export**

**Export DXF** writes the pattern in DXF-AAMA. Seams are not written to DXF; they stay on the AC9 side.

#### What DXF holds

- Read and written: the outline, corners (turn points), internal lines, notches, and piece names. If you read back a DXF written by AC9, the piece names, edge numbers, and notch numbers come back unchanged.
- The outline is taken from the outline of the DXF (layers 1 and 84). Seam allowance lines (layer 14) are not read. If a file's outline is the cutting line, the piece comes in at its size with the seam allowance.
- Not loaded (the counts appear in the report after loading): grainlines, inner cutouts (such as dart holes), and other sizes (for a graded DXF, only the base size).
- For now this only loads as a new garment. There is no way to swap in the pieces of the current garment while keeping its seams.

### Import SVG

Loads a pattern drawn in a drawing app, or an SVG written by a pattern generator.

1. Press **Import SVG** and choose the file. With a pattern in the scene it is added beside it as an AC9 Item.
2. Check the size with "1 unit = ○ mm" in the report after loading. If it is wrong, choose again with "Units" on the screen where you pick the file.
3. Seams are not included in SVG, so sew the pieces together with **Edit Seams** and **Add Seam**.

#### How an SVG is read

- Read: the outline, corners, internal lines, notches, and piece names.
- Pieces are separated by the drawn lines, not by layers. A closed line that is not inside any other line is one piece, and the lines and marks inside it belong to that piece. The piece name is the name of the layer or group that contains only that one piece; if there is none, it is the text inside the piece.
- If there is a cutting line that surrounds the finished line at the width of a seam allowance (roughly 2 to 40 mm), the finished line becomes the outline and the cutting line is not loaded. For a piece that has only one closed line, that line is read as the finished line.
- Notches are short lines of 15 mm or less that touch the outline or the cutting line, small circles on the outline, and symbols with "notch" in their name.
- Not loaded (the counts appear in the report after loading): lines with arrowheads (such as grainlines), small marks such as buttons and holes, construction lines, and lines that do not belong to any piece.
- Units: if the width and height have mm, cm, in, or pt, they are used as they are. For px or no units, the file is treated as 1 unit = 1 pt if it came from a drawing app that draws in points, and as 1/96 inch otherwise.

### Rebuild Read-in Points as Curves {#rebuild-as-curves}

An outline or internal line read from DXF or SVG comes in as the file's points in a row (a curve becomes a run of many small points). To shape it with handles, rebuild it.

![The points read from an SVG on the left, the same piece rebuilt as curves on the right (drawing)](../img/changelog_080_curves.png)

1. Select the pieces to rebuild. With nothing selected, every piece that has read-in points is rebuilt.
2. Press **Rebuild as Curves** at the bottom of Import in the Setup panel. With nothing selected, it asks first. The outline and internal lines become curves.

You can also rebuild the selected pieces from a piece's right-click menu. From an internal line's right-click menu, it rebuilds that line only. Undo with Ctrl+Z.

#### How the rebuild works

- Where the points lie nearly on a line it makes a straight line; where they bend, a curve with handles. When a curve does not stay within 0.1 mm of the points, it is split at one of them and fitted again. A split becomes a smooth corner.
- The corners stay. A point where the run turns sharply (5° or more, clearly more than the points either side) becomes a corner too, and so does a point where the points are too far apart to round off within 0.5 mm.
- An edge or line that curves cannot fit within 0.1 mm (jittering points, for example) is left as its points, and you are told how many. An internal line of 12 points or fewer, and one that is its own mirror image, is left as its points too.
- Seams, notches and measure points stay where they were. For a left and right pair, the other piece is rebuilt as its mirror image.
- Pieces read from a BOM can be rebuilt too. When you add the FBX afterwards, the seams go where they were before the rebuild. **Update Seams** no longer works after a rebuild: update first, then rebuild.
- Pressing it again changes nothing.

### Turn a modeled garment into a pattern with From Mesh {#from-mesh}

Turns a garment you modeled directly in Blender (a garment without a BOM) into a sewable pattern and seams so you can simulate it.

1. Put **UV seams** where you want to split the pattern (sides, shoulders, and so on) and unwrap. One UV island becomes one pattern piece, and an edge where two islands touch becomes a seam.
2. Choose the body in the **Body** panel (the button cannot be pressed if no body is chosen).
3. Put the garment mesh in the **Mesh** field (an object separate from the body): click it in a 3D view with the eyedropper at the right of the field, or pick it by name.
4. Press **From Mesh**. Flat patterns are laid out on the floor and a dressed garment `AC9_Garment_<name>` is created on the body in the shape you modeled. The original mesh is hidden.
5. The garment still has its modeled shape. Press **Simulate** to calculate how the cloth moves.

#### What the mesh needs

- Make the garment mesh from a single sheet of faces with no thickness, and leave the cuffs and hem open. For modifiers, the visible shape is used as it is.
- With the **Mesh** field empty, the active object is used.
- The screen shows "○ pieces, ○ seams" and the number of points that are inside the body. The places that are inside are painted red.
- If you have not unwrapped the UVs, the operation stops with a missing UV error.

<a id="add-avatar"></a>Choose the body to dress in the **Body** panel, just below **Setup**. If you have none, use the [bundled avatar](body-and-guides.md#add-avatar).

## New AC9 Item

To add a garment by drawing it instead of importing, see [Add an item](items.md#new).

## Choose the pieces to simulate by their state {#the-pieces-to-use}

- **Lists > Items** counts the pieces of each garment by state: Active, Freeze and Off.
- Active and Freeze pieces are sewn in the simulation. Off pieces are shown gray and translucent.
- If the pattern data (text JSON) is broken, the panel shows "The spec text is not valid JSON" and where the problem is. When it is fixed, press **Reload Spec** under it.
- To turn every piece back on, select all pieces in 2D and press **Active** under State on the Properties editor. The button turns red while the states are mixed.

## Show or hide lines, marks and thickness {#display}

See [Work Screen](screen.md) for controls, [Color and Thickness](appearance.md) for appearance, and [Diagnosis](diagnosis.md) for diagnostic marks and surface colors.

Use each view's **Overlays** to switch lines and marks. **Diagnosis Display** selects how diagnostic results appear. **Show Fabric Thickness** is under Show in 3D in the 3D header and controls the garment's visible surface thickness. These display settings do not change the cloth calculation.
