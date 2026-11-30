# AC9 Cloth Sim

[日本語](README.md)

A Blender add-on for making garments while moving between 2D patterns and 3D clothes.
Draw patterns, sew them together, dress an avatar, and check the silhouette and drape with a physics simulation.
You can also start from existing patterns (BOM.xml, DXF) or a mesh with UV seams.

**[User guide (English)](https://openfashion-labs.github.io/ac9_cloth_sim/) · [説明書（日本語）](https://openfashion-labs.github.io/ac9_cloth_sim/ja/)**

## Requirements and development status

Windows 64-bit / Blender 5.2 / NVIDIA GeForce RTX 20, 30, 40 or 50 series.
See the user guide for detailed requirements and the scope of GPU verification.

This is alpha software. Features and controls may change. Saved .blend files may not open in a later version.

## Installation

**[Open the Extensions installation page](https://openfashion-labs.github.io/ac9_cloth_sim/extensions/preview/)**

1. Drag the add-on's button from that page into a Blender 5.2 window.
2. The first time, confirm adding the repository, then drag the same button again. Later updates appear in Blender's extensions screen.
3. Add Newton, the physics engine used for simulation, with **Install Runtime** in the add-on preferences. Add-on updates that keep the same compatible Newton reuse it without downloading Newton again.

<details>
<summary>Manual ZIP installation</summary>

Choose the all-in-one ZIP (`ac9_cloth_sim-<version>-full.zip`) from the Assets of the [latest Release](https://github.com/openfashion-labs/ac9_cloth_sim/releases/latest) and use it without extracting it.
A manual installation does not receive updates automatically. See the user guide for installation steps.

</details>

## Help

See the user guide for usage and troubleshooting. Report bugs through [Issues](https://github.com/openfashion-labs/ac9_cloth_sim/issues).

## License

The add-on itself is free, including commercial use, under [GPL-3.0-or-later](LICENSE). Copyright (C) 2026 OpenFashion.
Modified Newton components use [Apache-2.0](ac9_cloth_sim/solver/newton_patch/LICENSE) ([NOTICE](ac9_cloth_sim/solver/newton_patch/NOTICE)).
Third-party components retain their respective terms; see [THIRD_PARTY_NOTICES.txt](ac9_cloth_sim/THIRD_PARTY_NOTICES.txt).
The bundled avatar is [CC0 1.0](ac9_cloth_sim/avatar_LICENSE.txt).
