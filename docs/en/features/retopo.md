---
title: Send to AC9 Cloth Retopo
sidebar_position: 18
---

# Send to AC9 Cloth Retopo

Pass a simulated garment to AC9 Cloth Retopo. **An existing Guide with the same name is rebuilt; check whether you need to retain work on it first.**

This creates an `AC9_Guide_<garment name>` from the dressed garment to hand over to Cloth Retopo. The seams close exactly. The flat shape of the pattern goes into the shape key `UVMap_Flattened` (actual size). If Cloth Retopo is enabled, the add-on sets it up as that Guide automatically.

- Prerequisite: a dressed result exists.
- Steps: this uses the frame shown on screen, so normally set the timeline to the last frame first, then press **To AC9 Cloth Retopo** at the bottom of the **Setup** panel.
- Expected result: the screen shows the vertex count and how far the seams were open (before closing). If a Guide with the same name exists, it is rebuilt.

![To AC9 Cloth Retopo at the bottom of Setup](../img/d_to_retopo.png)

## After the handoff

The Guide is a shape reference for building a new mesh in Retopo, separate from the editable pattern data. If AC9 Cloth Retopo is not installed, install it and assign the Guide before starting Retopo work.

Check the Guide in AC9 Cloth Retopo and continue with its manual. You can also use the simulated garment for rendering or scene work without Retopo.
