---
title: Set Color and Display Thickness
sidebar_position: 17
---

# Set Color and Display Thickness

Materials control appearance separately from fabric physics. Displaying thickness does not change simulation collision thickness.

## Assign a material

1. Select pieces and open AC9 Piece in the Properties editor on the right.
2. Open Fabric & Material, then choose Material. An empty assignment uses the garment's Default Material.
3. Edit Base Color. **Every other piece sharing that material changes too.** Assign a different material first for a separate color.

![A blue material on the front: the garment in 3D on the left, Fabric & Material in AC9 Piece on the right with Material and Base Color framed](../img/d_piece_material.png)

To choose the garment default, deselect everything and use Default Material in AC9 Garment. This simple color control is unavailable for node-driven colors or a selection with different materials.

## Display thickness

Thickness in AC9 Piece controls whether placed and simulated pieces show thickness. An internal fold appears as two layers. The fabric's Thickness value is also for drawing; the simulation does not use it.

Open the dropdown beside Show in 3D in the 3D view header. Toggle Show Fabric Thickness and choose Inside, Center or Outside. Check both the overall display setting and the individual piece setting.

## Switch color displays

Use [Overlays](screen.md#overlays) for pattern and cloth color displays. Fabric identification, selection and state colors, and diagnosis surface colors have different purposes from material colors. See [Diagnosis](diagnosis.md) for marks and surface colors.

## Adjust the display

Display Settings in the N sidebar controls piece-name size, reference-silhouette strength and ordering, and 3D seam width and cross-line spacing. Set spacing to 0 to show every line. Selected seams always show every cross-line. These controls do not change sewing calculations.

In the pattern view header, open Overlays and choose Auto or All under Piece Names > Display. Auto is the default and reduces names based on the on-screen piece size and overlap with other names. While editing or drawing pieces, point at a piece to read its name. Choose All to restore every name. This display mode is saved with the scene and does not change names, shapes, selection or simulation states.

The five Display Settings controls belong to the add-on preferences and are shared across files. Reset Display Settings resets these five controls only. Dark and Light under Blender Theme apply Blender's standard themes, replacing the current theme colors. Theme changes do not change scene lighting or materials. Save Blender's preferences manually if Auto-Save Preferences is off.

## Inspect the garment with studio lighting {#studio-lighting}

Use the existing spheres in the left 3D view header for Solid, Material Preview and Rendered shading. The pattern view in the center stays available for drafting.

![The left 3D view, and the Studio panel in the N sidebar of the center pattern view, with the studio prepared and the lights turned 90°. 1: Prepare and Show Studio Lighting, 2: Light Rotation, 3: Restore Scene Lighting](../img/d_studio_panel.png)

1. In the N sidebar of the center pattern view, open AC9 Cloth Sim > Studio and choose **Prepare and Show Studio Lighting** (1).
2. The left 3D view switches to Rendered shading. The setup uses three lights, a floor, a studio World and EEVEE settings. Existing lights are temporarily disabled in both the viewport and renders.
3. Adjust **Light Rotation** (2) to turn the three lights together. The garment, floor and background stay fixed.
4. Choose **Restore Scene Lighting** (3) in the same Studio panel when finished. The original World, lights and display settings return. Studio objects stay hidden for reuse.

If you manually switch to Solid or another shading mode, the add-on leaves that choice in place. To see the lighting again, choose Rendered shading in the left 3D header and enable Scene Lights and Scene World. A saved file may also reopen in Solid while the studio remains prepared.

![The usual display on the left, Rendered shading with the studio lighting on the right](../img/changelog_080_studio.png)

**Garment and body materials and colors stay unchanged.** Use the assigned materials to edit their appearance. The World, exposure and EEVEE settings affect the scene, not only the current viewport. Preparation state and restoration data are saved in the file. Changing shading modes or themes alone does not prepare studio lighting.

Later edits to the shading mode, exposure or World are kept during restoration. If a light is shared with another scene or a studio object has moved, unsafe restoration is skipped and its restoration data is kept with a notice. Make shared lights single-user, or linked lights local, before preparation.

After several prepare/restore cycles, undoing across older cycles may not restore the earlier viewport display. Choose the shading mode again in the left 3D header.

Viewport shadow jitter is disabled to reduce coarse grain during interaction. This can change the appearance of soft shadows at rest. Blender's standard EEVEE settings remain available for adjustment.

The studio floor is excluded from the pattern view so its background keeps the Dark or Light palette. In EEVEE, the nearby floor remains while the distance blends smoothly into a neutral background, reducing the visible floor boundary. The underside of the floor is hidden so you can inspect the garment from below. Blender's grid and axis lines are separate overlays.

Preparation temporarily hides Blender's native camera, light and Empty outlines (Extras) in the AC9 3D view. The Extras setting changes line drawing only; it does not change lighting calculations or AC9 seam/guide settings. Restore brings back the original Extras value unless you changed it manually. Ambiguous layouts, including split views without a unique 3D role, are left alone.

For an older prepared studio, use **Restore Scene Lighting**, then **Prepare and Show Studio Lighting**. Only untouched legacy floor/World defaults are upgraded; edited or shared resources are preserved.
