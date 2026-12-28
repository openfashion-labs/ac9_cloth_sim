---
title: AC9 Cloth Sim Docs
sidebar_position: 1
slug: /
---

# AC9 Cloth Sim

A Blender add-on for making garments while moving between 2D patterns and 3D clothes.
Draw patterns, sew them together, dress an avatar, and check the silhouette and drape with a physics simulation.
You can also start from existing patterns (BOM.xml, DXF) or a mesh with UV seams.

## Where to start

| Your situation | Read in this order |
|---|---|
| New to the add-on | [Installation and Requirements](install.md) → [Before you start](before-start.md) → [Your first garment](first-garment.md) |
| You have a pattern to use | [Installation and Requirements](install.md) → [Import a pattern](features/setup.md) → [Workflow](features/flow.md) |
| You updated to a new version | [Changelog](changelog.md) |

The [workflow](features/flow.md) shows the order from preparing a pattern to dressing the avatar. Find a guide for each operation in the sidebar.

<!-- The owner will add the entry image or video -->

## Requirements

Windows 64-bit / Blender 5.2 / NVIDIA GeForce RTX 20, 30, 40 or 50 series. Mac is not supported.
This is an **alpha version**. Screens and steps will keep changing, and saved .blend files may not open in a later version.

Install by dragging the button on the [Installation links](installation.md) page into Blender. The steps are in [Installation and Requirements](install.md).

Some screenshots use the Japanese UI. The English captions and surrounding text explain the corresponding controls.

## Development Roadmap

AC9 Cloth Sim is currently available as an alpha version. We are working toward the following additions and improvements. Development goals may change based on testing and feedback.

<details>
<summary>Main features added so far</summary>

Smaller improvements and fixes are in the [changelog](changelog.md).

**0.8.0**

- [x] AC9 Items (manage several garments in one pattern)
- [x] Item presets (save a garment or a part and use it in another pattern)
- [x] Clone and Array (edit pieces of the same shape together)
- [x] Faster simulation start, and Draft
- [x] Studio lighting

**0.7.0**

- [x] Pins (hold part of the cloth, and move it during the simulation)
- [x] Cylinder and box 3D guides, and guide editing

**0.6.0**

- [x] A work screen reduced to what garment making needs
- [x] Japanese user interface
- [x] Pairs linked separately for the pattern shape and the 3D placement

**Up to 0.5**

- [x] Drawing and editing patterns (darts, slash and spread, notches, symmetric editing)
- [x] Importing patterns (BOM.xml, DXF, SVG, meshes)
- [x] 3D placement with guides, and sewing and dressing by simulation
- [x] Fabric presets and interlining
- [x] A bundled avatar
- [x] Simulating items without a body, such as bags

</details>

### Toward Beta

- Buttons (now an [experimental feature](features/fasteners.md))
- Zippers
- UV editing and pattern matching
- Topstitching
- Piping and edge finishing
- Character animation support
- More preset features
- Automatic pattern adjustment to a body's measurements
- Sewing onto 3D meshes
- 2D CAD integration and seam allowances
- Pressure-based inflation (for padded garments, quilting, and more)
- Fit heatmaps (tightness, pressure, and more)

### Toward the Full Release

We are considering spring 2027 as a target. The release timing will depend on beta testing.

- Addressing feedback from the beta version
- Extension features and APIs for external developers

We aim to provide stable extension interfaces that external developers can use to add their own features and integrations.

### Ideas for the Future

These are under consideration; timing and delivery formats have not been decided.

- CPU simulation
- Avatars and dress forms with adjustable measurements
- PBR fabric materials

## About AC9 and Contact

[About AC9](about.md) | [Contact](about.md#contact) | [Official X account](https://x.com/AC9_official)
