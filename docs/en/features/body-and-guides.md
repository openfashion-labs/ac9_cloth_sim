---
title: Body and guides
sidebar_position: 8
---

# Body and guides

When you choose the body to dress, **guides** are made around it. Guides indicate where to place pieces. Automatically generated guides are cylinders. This page covers adding the bundled avatar, preparing your own avatar, making and editing the automatic guides, and adding cylinder and box guides. Placing pieces on the guides is in [Place pieces in 3D](placement.md).

## Use the bundled avatar with Add Avatar {#add-avatar}

Use the add-on's bundled avatar (CC0) when you don't have a body to dress. If your scene already has a body, skip this.

- In the **Body** panel, press **Add Avatar**. The collection "AC9 Avatar" (body, rig, eyes) is added to the current scene. It does not reopen the file, so everything else in the scene stays as it is. On the Work Screen it is not shown in the pattern view.
- The body is selected, and if the **Body** field is empty, this body is set there. When there is a garment, its placement guides are made at the same time.
- If you press it twice, a second avatar is added (with .001 after the name).
- The body follows its rig (AC9 Avatar Rig). To open the A pose wider or make a T pose, move the rig in Pose Mode before dressing (an avatar that moves while the garment is simulated, that is animation, is not supported yet).
- New avatars start unmeasured. Press **Measure Body** when you need dimensions and measurement lines. You can place and simulate garments without measuring first. Measurements of bodies and garments already in the scene are kept.

## Prepare your own avatar {#prepare-avatar}

This is for a body of your own, not the bundled avatar. Save the .blend file, then check the following before placing the first piece.

- **Choose one mesh object.** Pick the body, not its rig or a collection. Keep hair, eyes, accessories and existing clothes separate so they don't change the body's height or cross-sections. If the cloth needs to hit another mesh, register that object under [Lists → Collision](pieces.md).
- **Check the size in world space.** Open **Item → Dimensions** in the 3D Viewport sidebar. AC9 treats one Blender unit as one meter. For example, a standing avatar 170 cm tall should span about 1.70 units along Z. Changing **Units** on the Setup panel only changes how lengths are displayed.
- **Stand upright, facing −Y**, with the torso centered over X = 0. Leave space between the arms and torso and between the legs. Start with an A pose or a T pose.
- **Pose a rigged body before dressing.** AC9 reads the evaluated mesh, including active modifiers and the rig's pose, with the object's world transform. You don't have to apply transforms just to find the guides. Animation during simulation isn't supported.
- **Check the outline at each measurement.** Aim for a clean, closed section where a tape goes around the body. Holes and extra surfaces can break or distort the section. There is no fixed polygon count. Guides being found doesn't mean the whole mesh is watertight.

## Choose the body and check it {#set-body}

1. In the **Body** panel, choose the body mesh. Use the eyedropper to pick it in the 3D view, or choose its name.
2. With both a garment and a body set, the guides are made automatically. Check that there are guides around the torso, neck, arms and legs.
3. For dimensions, press **Body → Measure → Measure Body**. Check the height and where each line runs. If the size is wrong, correct the mesh scale and measure again. If a line is too high or low, move it with [Edit Measure](measure.md).

![The Body panel: the body field, Rebuild Auto Guides and Edit Guides](../img/d_body_panel.png)

## Use and rebuild the automatic guides {#auto-guides}

Six guides are made from the body's shape: the torso, the neck, both arms and both legs.

<div style="max-width:472px;overflow:hidden;">
<div style="margin-top:-52.9661016949%;">

![The six automatic guides around the body](../img/d_guides_auto.png)

</div>
</div>

- If guides are missing, or after you change the body's pose or shape, press **Rebuild Auto Guides**. It makes these six again and leaves the guides you added as they are.
- If no guides are found, check the pose, scale and center line in [Prepare your own avatar](#prepare-avatar).
- Edited guides are reused for new garments made with that body. Other garments that already exist keep their own guides.
- **Switching bodies?** A garment with placed pieces keeps its previous guides when you choose another body. Press **Rebuild Auto Guides** to fit them to the new body. The placed pieces are rebuilt on the new guides and keep the amount you moved them in the view, so check their placement again.

## Edit guides {#edit-guides}

If a guide is off, press **Edit Guides** in the **Body** panel.

![Editing guides: the picked arm guide and its gizmo in the 3D view on the left, the red Done in the Body panel on the right](../img/d_guide_edit.png)

- Click a guide to select it, on its lines or anywhere inside the cylinder or box. Where guides overlap, the one that looks smaller on screen is selected; click a line of the larger one to select that instead. Click empty space to deselect. Clicks right next to the gizmo leave the selection as it is.
- Move or rotate the selected guide with the gizmo. Type its width and length in **AC9 Guide** on the Tool tab at the right.

  ![AC9 Guide, from the top: the selected guide as part, number and side; its name, part and number; its shape and size; the buttons to duplicate, remove, pair, unpair and align](../img/d_guide_panel.png)

- With **L/R together** on, the opposite arm or leg guide follows as a mirror image.
- **X**/**Delete** removes the selected guide and **Shift+D** duplicates it. The right-click menu and **AC9 Guide** on the Tool tab also have **Duplicate Guide**, **Remove Guide**, **Make a Pair** and **Unpair**. A copy is put beside the guide as the 3D view shows it, along X or Y; in the front view, both copies of a left/right pair go outward from the body. Move them further with the gizmo.
- Right-click empty space for **Add from 2 Points**, **New Guide** and **Done**.
- The top of **AC9 Guide** shows which guide is selected, as part, number and side (for example "Arm · 2 · Left"). A left/right pair shares the name, width, length and the other fields under it.
- A guide you added has a **Part** to choose. Its **Number** is assigned automatically among the guides of the same part and side: for a character with four arms, duplicating the arm guides gives "Arm · 2". If you enter a number that another guide has, the two swap numbers. The name, part, number and shape of the six automatic guides cannot be changed.
- **Align to Center** (**AC9 Guide** on the Tool tab) moves the selected guide sideways to the center of the body and stands it straight. Its height, front-back position and size stay. Use it to fix the torso guide alone. It is grayed on a left/right pair.
- **Remove Guide** removes the left/right partner too. The six automatic guides can be removed as well (**Rebuild Auto Guides** brings them back). A guide with pieces placed round it cannot be removed.
- **Trim Guides at Center** trims a left/right pair of guides at the center where they overlap, so the pieces do not cross it. It is on for a pair from the start. It works only when both guides stand nearly upright (up to 30°) and the two are nearly mirror images (their positions and radii differ by up to 15% of the thinner one's radius). When it cannot be used, or is on but not working, an info mark appears at the right end of the row; hover over it to see why. It is grayed on a guide without a pair and on box guides. While a guide is selected, a yellow frame shows where it is trimmed. **Rebuild Auto Guides** turns it on again.
- While editing, a large red **Done** shows, and a red line shows in the 3D view's header. Press **Done** when finished. Another AC9 operation during editing finishes the edit first and then runs.

## Add cylinder and box guides {#add-guides}

Where the six guides are not enough (a bent arm, a tail, a bag, accessories), add guides in the **Body** panel while **Edit Guides** is on.

![The Body panel while editing: Done, L/R together, Add from 2 Points, New Guide and Remove Guide](../img/d_body_panel_edit.png)

[![Select a shoulder and wrist to create cylinder guides for both arms](../../ja/img/new-guide.gif)](../../ja/img/new-guide.gif)

After entering Edit Guides, use Add from 2 Points and click the shoulder, then the wrist. Cylinder guides appear around both arms.

- **Add from 2 Points**: click twice on the body (a shoulder and a wrist; the first point is the root) to add a cylinder between them. Its width is measured from the body around it. If the body continues on the other side, a mirrored one is added too. An added guide is measured once, when it is made; changing the pose later does not measure it again.
- **New Guide**: adds an upright cylinder on the 3D cursor (its bottom at the cursor). It does not need a body, so you can use it for a bag or other items.
- **Guide Shape** in **AC9 Guide** on the Tool tab turns an added guide into a **Cylinder** or a **Box**.

![AC9 Guide on the Tool tab: a guide made a box, with its width, depth and height](../img/d_tool_guide.png)

Pieces go on cylinders and boxes differently.

- **Cylinder**: pieces are wrapped around it. The top and bottom faces take flat pieces too.
- **Box**: pieces are not wrapped; they are laid flat on the face they hit.

Placing on the inside of a guide (**Inside**) and turning a placed piece over (**Flip Over**) are in [Place pieces in 3D](placement.md#inside).

Placing pieces (dragging, placing by click, snapping) is in [Place pieces in 3D](placement.md#place-pieces).
