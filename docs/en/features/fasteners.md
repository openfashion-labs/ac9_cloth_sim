---
title: Buttons (experimental)
sidebar_position: 7.2
---

# Buttons (experimental)

This page covers parts that fasten the cloth. For now there are only buttons, and they are experimental. Zippers and other parts are planned for later versions.

## What works and what does not yet {#limits}

Buttons go on the pattern. While you simulate, the cloth at the button and the cloth at its hole are pulled together. This is not a seam: unfasten the button and run **Simulate**, and it opens.

| | Details |
|---|---|
| What works | Placing buttons and holes one pair at a time; placing a row along an internal line or an outline edge; fastening and unfastening; choosing a style, or using a mesh you made |
| Not yet | The button's shape and thickness are not used in the calculation. Buttons have no collision, so they can look sunk into the garment. The fronts do not overlap where they are fastened, and a button does not come through its buttonhole |

## Turn on buttons with Experimental Features {#turn-on}

Turn on **Experimental Features** in the add-on's preferences. While it is off, the button tools, the list and **AC9 Button** are hidden. The buttons in the file stay and are still fastened in the simulation (the **Pattern** panel shows one line with their number).

## Place buttons and holes with Add Buttons {#add}

1. Choose **Add Buttons** in the toolbar on the left, or under **Tools** in the **Pattern** panel.
2. In the tool settings at the top, choose the style, **Placing** (**One** / **Line**) and **Hole** (**Click** / **None**).
3. Click where the button goes.
4. Click where its hole goes. Enter leaves it without a hole (for show).

On a left/right pair, a click near the mirror point snaps the hole there (Ctrl: no snapping).

### Place a row with Line {#row}

Set Placing to **Line** and bring the cursor near an internal line or an outline edge; the row's shadow appears. Click to place the row, then click where the first hole goes and the holes are placed in the same row.

**Count**, **From Top**, **From Bottom**, **Spacing** (0: spread evenly from top to bottom) and **Inset** (on an edge, the distance from it) are in the tool settings.

### Place buttons at the BOM's seams with From BOM {#from-bom}

**From BOM** in the **Pattern** panel places buttons at the button-attaching seams in the BOM.

## Move, fasten and unfasten with Edit Buttons {#edit}

- Click buttons (circles) and holes (squares) to select them. Shift adds; a drag on nothing box-selects.
- Drag to move them. A snapped hole follows its button.
- X / Delete removes, and right-click fastens or unfastens.

The selected button's settings are in **AC9 Button** in the Properties editor. The list is in the **Fasteners** tab of **Lists**.

![Five buttons and their holes on two front pieces, and AC9 Button](../img/d_buttons.png)

Circles are buttons, squares are holes, and the lines join each button to its hole. The thick orange marks are the selected button and its hole.

## Use a button you made {#own-button}

Give your button mesh to the **Your own button** field in the **Pattern** panel. Click it with the eyedropper at the right of the field or pick it by name, and it is added as a style. Model it with its origin at the middle of its back, +Z out of the cloth, in meters.
