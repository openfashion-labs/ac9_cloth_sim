---
title: Choose and Adjust Fabric and Interlining
sidebar_position: 12
---

# Choose and Adjust Fabric and Interlining

Use fabrics and interlinings for weight and stiffness. Use [Color and Thickness](appearance.md) for appearance and [Particle Distance](run.md#particle-distance) for mesh resolution.

<a id="ac9-garment-in-the-tool-tab"></a>

<a id="ac9-piece-in-the-tool-tab"></a>

## Assign a fabric to pieces

1. Select pieces and open AC9 Piece in the Properties editor on the right.
2. Choose Fabric and, if needed, Interlining. The pencil opens the material values for editing.
3. Simulate to inspect the shape.

With multiple selection, one piece supplies the displayed value; differing values appear red with (mixed). Check the selection before editing. Editing a shared fabric or interlining changes every piece using that fabric or interlining.

## Choose the garment default

Deselect everything and choose Default Fabric in AC9 Garment. Pieces without an individual assignment use it. New garments default to Cotton Jersey.

<a id="fabric-list"></a>

## The fabrics and interlinings list (Fabrics)

The **Fabrics** tab in **Lists** shows that garment's fabrics. One of them is the default (marked with a star), and every piece always has exactly one fabric.

![the Fabrics tab of Lists](../img/d_lists_fabrics.png)

- One row is one fabric: the color, the name, and the number of pieces using it. Press a row and **AC9 Fabric** appears in the Properties editor; the selected pieces stay selected. The arrow button at the right end of the row selects the pieces on that fabric (Shift adds). **New** at the bottom adds a new fabric with the same numbers as the default fabric.
- **AC9 Fabric**: the name, **Preset** (pick from the prepared fabrics), the numbers (weight, bending, thickness, stretch, shear, hysteresis), **Edit...** (edit the numbers), **Make Default**, **Assign to Selected Pieces**, and **Delete** (the default fabric can't be deleted).
- To give several pieces one fabric, select the pieces, press the fabric's row, then **Assign to Selected Pieces**.
- The lower half is the interlining list; press a row to get **AC9 Interlining** (**Preset**, **Edit...**, **Assign to Selected Pieces**, **Delete**; the button that selects its pieces is at the right end of the row). Editing it affects every piece with that interlining. Add one with **New** and attach it with **Assign to Selected Pieces** or with **Interlining** in **AC9 Piece**.
- **Color by Fabric** at the very bottom shows each fabric's color on the pattern.

## What the fabric numbers mean (Edit Fabric)

![AC9 Fabric for a selected fabric: the preset, the numbers and Edit…](../img/d_fabric_panel.png)

The presets in **Edit Fabric** (opened with **Edit...**) include both measured and estimated values; see the sources below. Start from the closest preset and change only what is missing, a little at a time.

**Stretch warp is the value along the pattern's left-right direction (X), and Stretch weft the value along its up-down direction (Y).** Check the direction on the pattern, so you do not confuse them with the garment's up and down or with the usual warp and weft.

| Field | What it is | Higher | Lower | Scale (presets) |
|---|---|---|---|---|
| **Weight** g/m² | How heavy the cloth is (grams per square meter) | Heavier, sags under its own weight | Lighter, keeps its shape more easily | Jersey about 125, poplin 140, wool suiting 276, canvas 390, leather 706 |
| **Bending** µN·m | How hard it is to bend. It affects wrinkles and crispness | Stiffer, fewer and rounder folds | Softer, fine wrinkles | Jersey 0.65, poplin 6, wool suiting 18, canvas 245, leather 262 |
| **Stretch warp** (left-right on the pattern) N/m | How hard it is to stretch along the pattern's x (side to side) | Barely stretches | Stretches like a knit | Woven cloth about 3000, jersey 280, rib knit 15, leather 11900 |
| **Stretch weft** (up-down on the pattern) N/m | The same along the pattern's y (up and down) | Same | Same | Same |
| **Shear** N/m | How hard it is to skew diagonally (a square pulled into a diamond) | Keeps its weave square, stands away from curves | Follows round shapes, more diagonal wrinkles | Most cloth 15-30, canvas 150, leather 704 |
| **Hysteresis** /m | How much a bend stays once the pull is gone | Creases and the draped shape stay, comes to rest sooner | Springs back, keeps moving longer | Most cloth about 40, jersey 61 |
| **Thickness** mm | How thick the cloth is drawn | Display only (the simulation does not use it) | Same | 0.6-1.2 |

### The fabrics provided (presets)

| Fabric | Weight g/m² | Bending µN·m | Where the numbers come from |
|---|---|---|---|
| Cotton Poplin | 140 | 6 | Measured (published) |
| Wool Suiting | 276 | 18 | Measured (published) |
| Denim | 354 | 27 | Measured (published; a washed commercial denim, raw denim is stiffer) |
| Satin | 120 | 4 | Estimate |
| Chiffon | 50 | 2 | Estimate |
| Nylon Taffeta | 82 | 3.3 | Weight a measured mean, bending an estimate (a windbreaker's cloth) |
| Cotton Jersey | 125.5 | 0.65 | Measured (published) |
| French Terry | 250 | 2.5 | Estimate |
| Rib Knit | 220 | 6 | Estimate |
| Leather | 706 | 262 | Measured (published) |
| Synthetic Leather | 440 | 112 | Measured (published) |
| Canvas | 390 | 245 | Bending an estimate |

An estimated fabric is a starting point: change it in Edit Fabric to match a real cloth.

### To make a cloth stiffer, or to make it drape

- **Whether a cloth stands or droops depends on Bending against Weight.** Raising Bending alone does little if the cloth is heavy.
  - To make it stand: raise Bending and lower Weight.
  - To make it drape: lower Bending (raise Weight too if it should feel heavy).
- Bending acts gently: doubling it changes little, and multiplying it by ten about doubles the length the cloth can stick out. Change it by factors of ten, not a little at a time (for example 6 → 60 → 600).
- Bending goes up to 10000, about as stiff as thick paper. Sheets of metal or plastic are beyond it.
- To stiffen just one piece, an **Interlining** (it adds weight and bending, like a real one) or **Strengthen** (below) is easier than changing the fabric.
- Stretch and Shear do little to how a cloth drapes. Change them when the cloth should stretch, or follow the body's curves.




## Shrink with Elastic

Select pieces and set Elastic under Simulation in AC9 Piece. It shrinks along the piece's long axis; 100% means no shrinkage. This is a piece setting, separate from editing the fabric. See [Simulation](run.md) for settings that can change while running and when they take effect.

![Simulation in AC9 Piece: Particle Distance, Elastic and Strengthen](../img/d_piece_sim.png)

## Stiffen cloth and keep its shape with Strengthen {#strengthen}

1. Select pieces and enable Strengthen under AC9 Piece > Simulation. Strength Factor defaults to 5 and ranges from 1 to 100.
2. It multiplies stretch, shear and bending stiffness equally without changing mass or thickness. Large multipliers resist sewing and bending.
3. It retains the shape at the moment of enabling it. Toggle off and on to retain a new shape. It can also change during simulation. Interlining instead adds a physical material's mass and bending.

Check the selection: selected pieces and their pairs change together. Purple marking is visible with Overlays > Piece Colors; Freeze and Off colors take priority.
