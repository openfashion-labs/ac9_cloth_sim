# SPDX-License-Identifier: GPL-3.0-or-later
"""Which icon each tool and heading shows, in one table (user 2026-11-29: the sidebar's buttons showed other icons than
the toolbar's, and several tools shared one). The toolbar reads `tool_icon` (WorkSpaceTool.bl_icon), a sidebar button
or a heading reads `value` (an icon_value of the .png drawn from the same triangles); the add-on's own (icons/,
drawn by tools/make_icons.py) or one of Blender's."""
import os

import bpy

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icons')

# tool idname (without "ac9_cloth_sim.") -> icon: "ac9.<name>" is ours (icons/ac9.<name>.dat), else Blender's
TOOLS = {
    'transform_pattern_tool': "ops.transform.transform",
    'edit_pattern_tool': "ops.gpencil.edit_bend",
    'draw_piece_tool': "ac9.draw_piece",
    'rect_tool': "ac9.rect_piece",
    'ellipse_tool': "ac9.ellipse_piece",
    'draw_line_tool': "ac9.internal_line",
    'internal_rect_tool': "ac9.internal_rect",
    'internal_ellipse_tool': "ac9.internal_ellipse",
    'edit_seams_tool': "ac9.edit_seams",
    'add_seam_tool': "ac9.add_seam",
    'add_seam_mn_tool': "ac9.add_seam_mn",
    'edit_buttons_tool': "ac9.edit_buttons",
    'add_button_tool': "ac9.add_button",
    'measure_tool': "ac9.tape_around",
    'tape_along_tool': "ac9.tape_along",
    'tape_straight_tool': "ac9.tape_straight",
    'move_level_tool': "ac9.edit_measure",
    'place_tool': "ac9.place_3d",
}
PAIR = "ac9.pair"
PLACEMENT = "ac9.place_3d"
STATES = tuple("ac9.state_" + n + d for n in ("on", "off", "off_on") for d in ("", "_dark"))


def path(icon):
    """What bl_icon takes: Blender joins it to its own icons folder, and an absolute path stays as it is."""
    return os.path.join(HERE, icon) if icon.startswith("ac9.") else icon


def tool_icon(idname):
    return path(TOOLS[idname.split('.', 1)[-1]])


_previews = None


def value(icon):
    """An icon_value for a layout: icons/<icon>.png, drawn from the same triangles as the toolbar's .dat (a
    triangle icon in a label is drawn at the toolbar's size and runs over the text). 0: none."""
    global _previews
    import bpy.utils.previews
    if _previews is None:
        _previews = bpy.utils.previews.new()
        # a picture used only on a list's buttons stayed blank (5.2) until its pixels were read: icon_size reads them
        for n in STATES:
            if os.path.exists(os.path.join(HERE, n + ".png")):
                _previews.load(n, os.path.join(HERE, n + ".png"), 'IMAGE').icon_size[:]
    item = _previews.get(icon)
    if item is None:
        p = os.path.join(HERE, icon + ".png")
        if not os.path.exists(p):
            return 0
        item = _previews.load(icon, p, 'IMAGE')
    return item.icon_id


def tool_value(idname):
    """The toolbar's icon of a tool, for a sidebar button; 0 for a tool not in the table."""
    icon = TOOLS.get(idname.split('.', 1)[-1])
    return value(icon) if icon else 0


def on_theme(icon, chosen=False):
    """value() of a picture drawn in the text's color: the dark one on a light theme (Blender's own icons follow the
    theme's text, a picture does not). chosen: on a pressed button, which has a text color of its own."""
    w = bpy.context.preferences.themes[0].user_interface.wcol_tool
    c = w.text_sel if chosen else w.text
    return value(icon + ('_dark' if sum(c[:3]) < 1.5 else '')) or value(icon)


def unregister():
    global _previews
    if _previews is not None:
        import bpy.utils.previews
        bpy.utils.previews.remove(_previews)
        _previews = None
