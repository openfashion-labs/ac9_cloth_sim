---
title: Workflow
sidebar_position: 1
---

# Workflow

Create a garment from patterns and adjust its shape and appearance in Blender. Start with prepared patterns or draw your own.

## Work in the dedicated Work Screen {#work-screen}

You make garments in a dedicated workspace, the **Work Screen**. The 3D garment is on the left, the flat pattern in the center, and the settings and run panels on the right, so you can edit the pattern while watching the garment.

[![Work Screen: 1 3D view, 2 pattern view, 3 toolbar, 4 sidebar, 5 Properties editor](../img/d_screen_guide.svg)](../img/d_screen_guide.svg)

To open it, press **Work Screen** in the Setup panel ([how to open it](../blender-basics.md#open-work-screen)). If you switch to another workspace, return with the **AC9 Cloth Sim** tab at the top of the window. For what is where, see [Work Screen](screen.md).

## From patterns to a garment

| Stage | What you make or inspect |
|---|---|
| [Import](setup.md) or [draw](pattern.md) | Prepare flat pieces |
| [Edit the shape](edit-shape.md) or [alter](alter-pattern.md) | Move corners and edges; add darts or slash and spread. Works on imported patterns too |
| [Add or check sewing](seams.md) | Decide which sections connect; check existing sewing rather than adding it again |
| [Prepare the body and guides](body-and-guides.md) | To place pieces around a body, select the body and check the guide positions |
| [Place in 3D 🎦](placement.md) | Prepare the starting location and shape, around a body or on a flat surface |
| [Simulate](run.md) | Sew and dress the cloth, adjust while watching, then stop manually |
| [Carry 2D edits to the 3D garment](update-3d.md) | When and how the garment changes after you edit the pattern of a dressed garment |

You do not need to learn every setting first. Try [Your First Garment](../first-garment.md) for one complete pass. [Save](../before-start.md#save-first) during your work too. To retain intermediate frames, check [recording settings](run.md#recording-progress) before running.

<a id="items"></a>

To make several garments, such as a top and pants, lay them out in one pattern as **AC9 Items**. See [AC9 Items](items.md).

## Ideas to know before you start {#ideas}

- **The pattern comes first; the 3D garment is made from it.** To change sizes or seams, edit the pattern and [carry the change to the 3D garment](update-3d.md). Adjusting in 3D is for refining the placement and the dressed shape.
- **A piece goes through four shapes.** They are the flat pattern, the placed shape, the adjusted shape and the simulated shape, in that order. To redo something, choose [which shape to go back to](placement.md#restore-shapes).
- **Fabric decides how the cloth moves; the material decides how it looks.** Change weight and stiffness with [fabric](fabric.md), and color and surface with [materials](appearance.md). Changing a material's color does not change how the cloth moves.
- **You stop Simulate yourself.** It does not stop automatically. When the shape has settled, press **Stop** or **Esc**; the shape at that moment is the result.

<a id="enjoy-the-garment-you-made"></a>

## Use the simulation result

- **Style its appearance:** adjust [materials, color and display thickness](appearance.md).
- **Explore lighting and rendering:** use Blender lights, cameras and backgrounds to create your presentation.
- **Build a scene:** combine the garment with characters and props.
- **Continue modeling:** optionally [send to AC9 Cloth Retopo](retopo.md). This is one possible next step, not a required simulation stage.

## Refine your design

Edit patterns or sewing, change the starting shape, or grab the current garment to refine it. Move between tasks as needed.

Use [pins](pins.md) to hold part of the garment in place. Use [Measurements](measure.md), [Pairs and Symmetry](pairs.md), [Folds](fold-roles.md), [Fabric and Interlining](fabric.md), and [Visibility and States](pieces.md) when useful. For inspecting a placed or simulated shape, use [Diagnosis](diagnosis.md).
