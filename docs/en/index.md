---
title: AC9 Cloth Sim Manual
sidebar_position: 1
slug: /
---

# AC9 Cloth Sim

A Blender add-on for making garments while moving between 2D patterns and 3D clothes.
Draw patterns, sew them together, dress an avatar, and check the silhouette and drape with a physics simulation.
You can also start from existing patterns (BOM.xml, DXF) or a mesh with UV seams.

<!-- The owner will add the entry image or video -->

## Requirements

Windows 64-bit / Blender 5.2 / NVIDIA GeForce RTX 20, 30, 40 or 50 series. Mac is not supported.
This is an **alpha version**. Screens and steps will keep changing, and saved .blend files may not open in a later version.

Install by dragging the button on the [Installation links](installation.md) into Blender. For the steps, start from "Installation and prerequisites" in the table below.

Some screenshots use the Japanese UI. The English captions and surrounding text explain the corresponding controls.

## Reading order

🎦 marks a page with a video.

| Chapter | When to read it |
|---|---|
| [Installation and Requirements 🎦](install.md) | How to install, system requirements, what to do first |
| [Before you start](before-start.md) | AI help, saving a separate copy, initial settings, shape and frames, backups |
| [Blender basics 🎦](blender-basics.md) | You are new to Blender. How to read the screen, common keys, how modes work |
| [Your first garment 🎦](first-garment.md) | You want to dress one garment from start to finish |
| [Task Guides](features/screen.md) | You want to look up panels and buttons one by one |
| [How It Works](internals/index.md) | You want to know how the data is kept, how selection and the gizmo work, how a run goes; or to script or change the add-on |
| [Troubleshooting](troubleshooting.md) | Things are not working the way you expect |
| [Glossary](glossary.md) | You want to check what a word means |

The optional [settings reference](preferences.md) and [saving and backup guide](saving.md) are available when needed; they are not prerequisites for your first session.

## Development Roadmap

AC9 Cloth Sim is currently available as an alpha version. We are working toward the following additions and improvements. Development goals may change based on testing and feedback.

### Toward Beta

- Buttons
- Zippers
- UV editing and pattern matching for your own textures
- Topstitching
- Piping and edge finishing
- Animation support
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

[About AC9](about.md) | [Contact](about.md#contact) | [Official X account](https://x.com/AC9_official) | [Discord (server in preparation)](about.md#community)
