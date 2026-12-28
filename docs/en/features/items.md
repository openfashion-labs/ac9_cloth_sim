---
title: AC9 Items
sidebar_position: 19
---

# AC9 Items

An **AC9 Item** is the group of pieces of one garment, such as a top or pants. A scene has one pattern, and the items are laid out in it.

![One pattern holding two AC9 Items, each with its own pieces](../img/item_concept.svg)

**Simulate** calculates all Active pieces together, whichever item they are in. The cloth of different items collides, and you can sew across items.

| To do this | See |
|---|---|
| See the items and their pieces | [The list of items](#list) |
| Add a garment | [Add an item](#new) |
| Correct how pieces are grouped | [Move pieces to another item](#move) |
| Simulate only one garment | [Simulate only one item](#one-item) |
| Use an item in another file | [Item presets](presets.md) |

## The list of items {#list}

**Lists > Items** in the N sidebar lists the pieces under their items.

![Two AC9 Items, a T-shirt and a skirt. In Lists on the right, the star marks the item that the next drawn piece joins](../img/changelog_080_list.png)

An item's row has these controls:

| On the row | What it does |
|---|---|
| Triangle at the left | Collapses and expands the piece rows |
| Eye | Hides and shows all the item's pieces in the 3D view. Hidden pieces stay in the simulation |
| Name | Shows **AC9 Item** in the Properties editor's **Tool** tab, where you can rename the item. The selected pieces stay selected |
| Arrow | Selects all the item's pieces. Shift adds them to the selection |
| Three icons at the right | Set the [state](pieces.md#states) (Active, Freeze, Off) of all its pieces at once. Pieces set to Off do not change, unless every piece of the item is Off |

- Items with a single piece are gathered into one row, "Pieces alone".
- The row of an item with no piece says **Empty**. To delete it, press **Delete** in **AC9 Item**.

## Add an item {#new}

The first item is made when you draw a piece or import a pattern. Add more in one of these ways.

**When you draw it yourself**

1. Press **New** in **Lists > Items**. This makes an empty item.
2. Name it in **AC9 Item** of the Properties editor's **Tool** tab.
3. Draw with **Draw Piece**. The pieces join the item marked with a **star** in the list.

To add pieces to an item you already have, press its name in the list first. The star moves to that row.

**When you import a file or a mesh**

Use [Import](setup.md) in **Setup**. The garment is added to the right of the pattern as a new item. The garments already there keep their dressed shape and placement.

## Move pieces to another item {#move}

Select the pieces and use the **AC9 Item** field of **AC9 Piece** in the Properties editor.

- **To an item you have:** pick it in the field (the same as right-click > **Move to AC9 Item**).
- **To a new item:** press **+** beside the field (the same as right-click > **New AC9 Item from Selection**), for example when a skirt came in as one item with the top.

When you move pieces read from a BOM, the seams of the items they leave and join are found again, and one line reports how many were added or removed.

### When a name is red {#check}

A BOM that holds several garments is split into items when it is read. A row with a red name was split by where the pieces lie on the pattern, so it may be wrong.

- **If it is right:** press the name, then **This Split Is Right** in **AC9 Item**. The red goes.
- **If it is wrong:** move the pieces as described above.
- **If seams also land on another garment:** first read the FBX exported with the BOM with [Add FBX](setup.md#add-fbx). Correcting the items alone does not decide the seams' partners.

## Simulate only one item {#one-item}

Switch the state of the other items with the icons at the right end of their rows.

- **Off:** leaves them out of the simulation.
- **Freeze:** holds them where they are, and the cloth of the moving item collides with them.

With many items, these steps are quicker:

1. Press the arrow on the row of the item you want to use, which selects all its pieces.
2. Press **Invert Selection** in the **State** row of **AC9 Piece** in the Properties editor.
3. Press **Off**.

To layer garments, also see [Layer separate garments](pieces.md#layering).

<a id="preset"></a>

You can save items and pieces to a file and use them in other patterns. See [Item Presets](presets.md).

## Older files with a pattern per garment {#merge-patterns}

Files from older versions can hold a separate pattern per garment. In such a file, **Merge Patterns** appears under **Import** in **Setup**. It brings the other patterns into the current one as items.

The garments you had dressed are hidden and no longer collide with other garments, so dress the merged garments again.
