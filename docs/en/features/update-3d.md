---
title: Carry 2D edits to the 3D garment
sidebar_position: 7.1
---

# Carry 2D edits to the 3D garment

This page explains when and how the garment in 3D changes after you edit the pattern. It covers what happens before you press **Simulate**. For how the cloth moves after that, see [Run a simulation](run.md).

## Carry edits over with Update 3D {#update-3d}

1. After editing the pattern, press **Update 3D** in **AC9 Run**. If there are edits waiting, this button turns red and "3D not updated" appears in the header's operation hints.
2. Press **Simulate** to recalculate the garment shape for the edited pattern. The [simulation](run.md) continues from the current shape.

If you press Simulate without Update 3D, the edits are carried over first. Carrying them over does no physics calculation.

![Update 3D, red because edits are waiting](../img/d_update_3d.png)

## Choose when edits reach 3D with 3D Follows Edits {#timing}

Choose with **3D Follows Edits**, below the run buttons.

![3D Follows Edits, on the row below Simulate](../img/d_run_follow.png)

| Setting | When edits reach 3D | Good for |
|---|---|---|
| Off (default) | When you press Update 3D or the next Simulate. Until then the adjusted and dressed shapes do not change | Several edits in a row, without waiting for 3D updates |
| On | On every edit. Each update takes a moment, but the cloth starts moving sooner after you press Simulate | Simulating after each edit |

**Cut Along Line** and outline extensions update 3D immediately even when the setting is off. Any pending edits are applied at the same time.

## How the dressed garment changes with each edit {#what-changes}

The dressed garment keeps its shape where the pattern did not change. Edited parts are laid as in the table below and settle at the next Simulate.

| Edit on the pattern | The dressed garment |
|---|---|
| Lengthen the garment, or move an outline outward | The added cloth continues straight on from the old edge, in the direction the cloth there already runs (down, for a hem) |
| Shorten an edge that is not sewn (a hem, a sleeve end) | Only the part no longer in the pattern disappears |
| Move a sewn edge (a side seam) to change the width | The edge is laid on the old seam line, and the cloth near it is drawn there. The next Simulate settles it to the new width |
| Change the length of a hem that has a cuff or turn-up | The cuff or turn-up moves along whole, keeping its shape |
| Edit a piece that has a pocket or the like sewn on its internal lines | The pocket moves along with the cloth under it. If it would move 2 mm or less, the pocket stays where it was, and the next Simulate closes the seam |
| Move or rotate a piece with Whole Pieces | Its 3D position, shape and orientation stay the same. Rotating it changes the warp and weft directions |

After the update, the screen names the pieces that moved along and those that could not.

After a large lengthening, use [Diagnosis](diagnosis.md) to check that the cloth, such as the front and back, does not intersect.

## When an edit cannot be carried over {#cannot-update}

If the result could not exist in 3D (the cloth flips over, or an area becomes 0), the update stops and shows the reason. Undo the pattern edit with **Ctrl+Z**, or remove the dressed shape with [Back to Adjusted Shape](placement.md#restore-shapes) and try again.

- A failed update remains pending. If a fold angle was saved but could not be shown, that is also checked before Simulate starts.
- A shape whose vertices you only moved by hand in 3D is kept as far as its match with the pattern and its faces stay valid. If it cannot be told where a split piece came from on the original pattern, or if you changed the number of vertices or the faces directly, the update is kept pending with a reason.

## How edits are carried over {#rules}

- Pressing **3D Follows Edits** again also carries over all pending edits.
- Confirming a fold angle or turning side that acts on a placed shape first applies the pattern changes that target needs.
- For pieces shown only in the dressed result, the fold angle remains a simulation setting; folding does not make a placed shape again.

To move the dressed garment directly in 3D, see [Hand edits after simulation](placement.md#after-simulation).
