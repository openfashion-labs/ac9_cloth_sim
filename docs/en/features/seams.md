---
title: Add and Edit Seams
sidebar_position: 6
---

# Add and Edit Seams

A seam joins a section of a piece's outline or internal line to another section. The sides are called A and B. Whether checking imported seams or adding your own, first identify the corresponding sections.

| What you want to do | Where or which tool |
|---|---|
| Review the seam list | Lists > Seams |
| Change sections or partners | Edit Seams |
| Sew two sections | Add Seam |
| Join multiple edges or sections | Add M:N |

## Check imported seams

Open **Lists > Seams** in the sidebar. Each row is one seam, with the lengths of both sides.

![The seam list and the lengths of both sides](../img/fg_lists_seams.png)

The numbers on the right are lengths: one when both sides match, two separated by a slash, such as 9.2/8.9, when they differ.

| List icon | Meaning |
|---|---|
| Warning | Needs checking |
| Pencil | Added by you |
| Chain | Imported from BOM |
| Empty square | Off; not sewn |

Select a row to open **AC9 Seam** in the Properties editor. Check the piece names, A/B lengths, and warning reasons against the labels on the pattern. The arrow at the top right of the list filters to seams of selected pieces.

For a warned seam, check its partner and section before pressing **Confirm** to mark it reviewed. Confirm does not automatically repair the sewing partner.

## Sew one seam at a time with Add Seam {#add-seam}

1. In the toolbar, press and hold **Edit Seams** and choose **Add Seam** (it is also under **Tools** in the **Pattern** panel).
2. Choose a selection mode in the tool settings in the header at the top of the view.

| Mode | How to select |
|---|---|
| One Edge | Click the highlighted edge |
| Two Points | Click a start and end on the same line, including positions partway along an edge |

3. Select side A, then side B. Start both from matching ends: for a shoulder, neckline end to armhole end on each side.
4. Check both lengths and their difference, then press **Enter** or click again to confirm.

**F** reverses a section that goes the wrong way around an outline. **Backspace** takes back one edge or point; **Esc/right-click** cancels before confirmation.

With the magnet button (snapping) in the header on, corners and notches snap. Holding Ctrl temporarily inverts snapping while continuing to pick the line itself. Outlines and internal rectangles use the same selection modes; their corners can snap too. If an individual edge cannot be identified, use Two Points.

## Join multiple sections with Add M:N {#many-to-many}

Use **Add M:N** when one or both sides need multiple edges or sections. Selection and snapping work as for a single seam.

1. Add the required edges or sections on side A.
2. Finish selecting the sections, then press **Enter** to proceed to B.
3. Add B's edges or sections and press **Enter** to confirm.

The joined lengths are divided proportionally into a group of one-to-one seams.

[![Join two edges on side A to three on side B, creating four seam pairs](../../ja/img/many-seam.gif)](../../ja/img/many-seam.gif)

Select two edges on side A and press Enter, then select three on side B and press Enter to confirm.

## Edit a section or partner with Edit Seams {#edit-seam}

Choose **Edit Seams** and click a seam on the pattern. Clicking the same place again cycles through overlapping seams. Shift+click adds/removes; click empty space to deselect.

| What you want to do | Operation |
|---|---|
| Move a section end | Drag the white endpoint along the outline/internal line. It snaps to corners, notches, and other seam ends; Ctrl disables snapping |
| Reattach one side elsewhere | Point at that side, press **M**, and click its destination. **F** changes direction |
| Add paired notches | **N**; **Ctrl+N** adds one side only |
| Delete the selected seam | **X/Delete**, or the **Delete** button |
| Undo | **Ctrl+Z** |

A reattached section is treated as newly sewn during continued simulation. Check both lengths and their difference on the pattern, and the two sewing edges and correspondence lines in 3D. Connections to hidden pieces are not displayed.

With multiple seams selected, the Properties editor's on/off and delete actions affect them all. Edit Seams also shows internal lines as section-selection guides. Double-click selects a whole piece.

## Settings for the selected seam

Use **AC9 Seam** in the Properties editor or the right-click menu. Reattachment and notch operations that need a pointer location use right-click or keys.

![The seam between the front and a sleeve selected in the pattern view, and AC9 Seam](../img/d_seam_panel.png)

| Action | Effect |
|---|---|
| Turn Off / Turn On | Keeps the seam definition while toggling whether it is sewn |
| Match Length (Change A / Change B) | Fits the chosen side to the other side and ease. Check the pattern because corners or section ends move |
| Reverse Direction | Reverses one side; check this if sewing twists |
| Delete | Removes the seam definition |

Length matching opens an input window in the pattern view. A corner endpoint moves along an edge; an endpoint within an edge slides. Duplicate sewing of the same two sections produces a warning.

## Check lengths, ease, and notches

Open **Lengths & Notches** for A/B lengths, ease, and notches. Ease is the difference between the lengths being joined. The table shows lengths and ease per notch-delimited section, plus running totals. Unpaired notches appear red.

[![Matching pattern notches and the section lengths in Lengths & Notches](../img/notch_lengths.png)](../img/notch_lengths.png)

Here A is 180 mm and B is 198 mm, with one notch on each side. The sections are 72.0/79.2 mm and 108.0/118.8 mm; the total ease is shown as −18.0 mm.

| Action | Use |
|---|---|
| From the other end | Count lengths from the opposite end |
| A/B under Lay the notches of | Place that side's notches at the partner's fractional positions, distributing ease across sections |
| Notches from BOM | Add BOM notches while retaining existing ones; available for BOM garments |

## Fold across a seam

Fold Angle, Direction, and Turns control the fold between two connected pieces. Folding the adjusted shape and keeping a crease during simulation are separate. See [Folds](fold-roles.md) and [when settings apply](fold-roles.md#when-settings-apply).

## Experimental settings

These settings appear with **Experimental Features** enabled in preferences.

- **Pull:** choose Straight or Round. Round passes around a body part; choose the part with Part.
- **Blend:** use this when the outlines of two pieces lined up along a seam form a corner at a seam end. Check the kink at each end. Blend curves 30 mm of outline from that end, split between the two pieces, to connect them smoothly. Mirror partners follow too. Unavailable cases show a reason.
