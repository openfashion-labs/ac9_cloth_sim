---
title: Workflow, Shapes and Storage References
sidebar_position: 5
unlisted: true
---

# Workflow, Shapes and Storage References

Choose the task page for what you want to understand.

## Distinguish the pattern from the garment in 3D
Prepare flat pieces, place in 3D and simulate sewing. See [Workflow](features/flow.md).

<a id="a-pieces-four-shapes-and-the-three-go-back-buttons"></a>

## Four shapes and four ways to restore a piece
Distinguish the flat pattern, Placed Shape, Adjusted Shape, and dressed garment. The Placed Shape is the guide or flat-placement reference; the Adjusted Shape includes manual adjustments to position, vertex edits and folds. See [Shapes and restore operations](features/placement.md#shape-stages).

## Garments and pieces
A scene has one pattern, and the garments in it are laid out as [AC9 Items](features/items.md). Importing or drawing adds an item. Files from older versions with a separate pattern per garment can be combined with **Merge Patterns**. See [Import](features/setup.md) and [Visibility, states and layering](features/pieces.md).

## A piece's three states
Active moves, Freeze stays still but other cloth contacts it, and Off excludes a piece and its sewing from calculation. Hiding is separate. See [Visibility and States](features/pieces.md).

## The run button
Start with Simulate and stop manually with Stop or Esc. Enable intermediate recording before starting if needed. See [Simulation](features/run.md).

### Continuing from the current shape
Later runs continue from the current shape. Check the displayed frame before operations that use it. See [Simulation and frame editing](features/run.md).

## What gets saved
Patterns, settings and the final shape are in the .blend; intermediate frames are in the adjacent AC9_ClothSim_jobs folder. Save the .blend before running and check [Storage and Backup](saving.md#storage) before deleting or moving files.

## Reading the results
Use [Diagnosis](features/diagnosis.md) for the current shape and distinguish confirmed, candidate and unchecked results. No red marks is not a quality guarantee. For internal data see [Technical Notes](internals/index.md).
