# SPDX-License-Identifier: GPL-3.0-or-later
"""Appearance settings. Preferences are per user, never per garment."""
import bpy
from pathlib import Path
from .i18n import CTX, tip
from . import messages as MSG

DEFAULTS = {'display_trial': True, 'display_name_size': 13, 'display_shadow': 1.0, 'display_rung_px': 15.0,
            'display_seam_width': 2.0, 'display_shadow_on_pieces': True}
ADJUSTMENTS = tuple(k for k in DEFAULTS if k != 'display_trial')


def prefs(context):
    a = context.preferences.addons.get(__package__)
    return a.preferences if a else None


def value(context, key):
    return getattr(prefs(context), key, DEFAULTS[key])


def enabled(context):
    return value(context, 'display_trial')


def name_size(context):
    return value(context, 'display_name_size') if enabled(context) else 12


def name_colors(context, on):
    from .overlay import light_paper
    if light_paper(context):
        return ((0.12, 0.16, 0.20, 1.0) if on else (0.29, 0.33, 0.38, 1.0)), (0.98, 0.985, 0.99, 0.96)
    return ((0.97, 0.98, 1.0, 1.0) if on else (0.72, 0.76, 0.81, 1.0)), (0.025, 0.035, 0.05, 0.94)


def label_band(context, fallback):
    return name_colors(context, True)[1] if enabled(context) else fallback


def label_ink(context, color):
    """Known annotation roles get readable ink on light paper; custom colors stay intact."""
    from .overlay import light_paper
    if not enabled(context) or not light_paper(context):
        return color
    roles = {
        (1., 1., 1.): (0.12, 0.16, 0.20),
        (1., .9, .3): (.48, .32, .02),       # moderate ease
        (1., .55, .1): (.62, .24, .025),     # warning / large ease
        (1., .35, .75): (.65, .08, .34),     # matched snap
        (.45, .85, 1.): (.10, .35, .49),     # edge start
        (1., .85, .35): (.48, .32, .02),     # held start
    }
    rgb = roles.get(tuple(color[:3]))
    return (*rgb, color[3]) if rgb is not None else color


def changed(self, context):
    from . import overlay
    overlay.invalidate()
    for win in context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


class AC9_OT_DisplayTrialReset(bpy.types.Operator):
    bl_idname = 'ac9_cloth_sim.display_trial_reset'
    bl_label = 'Reset Display Settings'
    bl_description = 'Reset the five AC9 display settings. Leave the Blender theme unchanged'

    def execute(self, context):
        p = prefs(context)
        if p:
            for key in ADJUSTMENTS:
                p.property_unset(key)
        changed(self, context)
        return {'FINISHED'}


class AC9_OT_DisplayTheme(bpy.types.Operator):
    bl_idname = 'ac9_cloth_sim.display_theme'
    bl_label = 'Switch Blender Theme'
    bl_description = 'Switch all of Blender to its standard Dark or Light theme, replacing the current theme colors'

    theme: bpy.props.EnumProperty(items=(('DARK', 'Dark', ''), ('LIGHT', 'Light', '')), default='DARK',
                                  options={'HIDDEN'})

    def execute(self, context):
        filename = 'Blender_'+self.theme.title()+'.xml'
        roots = bpy.utils.script_paths(subdir='presets', user_pref=False, use_user=False, use_system_environment=False)
        path = next((Path(root)/'interface_theme'/filename for root in roots
                     if (Path(root)/'interface_theme'/filename).is_file()), None)
        if path is None:
            self.report({'ERROR'}, MSG.message('The standard Blender theme was not found'))
            return {'CANCELLED'}
        result = bpy.ops.script.execute_preset(filepath=str(path), menu_idname='USERPREF_MT_interface_theme_presets')
        if result != {'FINISHED'}:
            return {'CANCELLED'}
        from . import work_surface
        work_surface._tick()
        changed(self, context)
        return {'FINISHED'}


class AC9_OT_DisplaySilhouetteInfo(bpy.types.Operator):
    bl_idname = 'ac9_cloth_sim.display_silhouette_info'
    bl_label = 'Reference Silhouette Ordering'
    bl_options = {'INTERNAL'}

    @classmethod
    def description(cls, context, properties):
        if value(context, 'display_shadow_on_pieces'):
            return tip('The reference silhouette is drawn over the pattern pieces')
        return tip('The reference silhouette is drawn behind the pattern pieces')

    def execute(self, context):
        return {'FINISHED'}


class AC9_PT_DisplayTrial(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'AC9 Cloth Sim'
    bl_label = 'Display Settings'
    bl_order = -100
    bl_options = {'DEFAULT_CLOSED'}         # not needed to start (user 2026-12-25); opened, it stays open

    def draw(self, context):
        layout = self.layout
        p = prefs(context)
        if p is None:
            layout.label(text='The add-on preferences are unavailable', text_ctxt=CTX)
            return
        box = layout.box()
        box.label(text='Blender Theme', text_ctxt=CTX)
        row = box.row(align=True)
        row.operator(AC9_OT_DisplayTheme.bl_idname, text='Dark').theme='DARK'
        row.operator(AC9_OT_DisplayTheme.bl_idname, text='Light').theme='LIGHT'
        layout.prop(p, 'display_name_size', text='Piece Name Size')
        box = layout.box()
        box.label(text='Silhouette', text_ctxt=CTX)
        box.prop(p, 'display_shadow', text='Darkness', slider=True)
        row = box.row(align=True)
        row.prop(p, 'display_shadow_on_pieces', text='Over Pattern Pieces')
        row.operator(AC9_OT_DisplaySilhouetteInfo.bl_idname, text='', emboss=False,
                     icon='CHECKMARK' if p.display_shadow_on_pieces else 'INFO')
        box = layout.box()
        box.label(text='3D Seams', text_ctxt=CTX)
        box.prop(p, 'display_seam_width', text='Line Width (px)')
        box.prop(p, 'display_rung_px', text='Cross-Line Spacing (px)')
        box.label(text='0 px: show every cross-line', text_ctxt=CTX)
        box.label(text='Selected seams show every cross-line', text_ctxt=CTX)
        layout.operator(AC9_OT_DisplayTrialReset.bl_idname)


def register():
    for cls in (AC9_OT_DisplayTrialReset, AC9_OT_DisplayTheme, AC9_OT_DisplaySilhouetteInfo, AC9_PT_DisplayTrial):
        bpy.utils.register_class(cls)


def unregister():
    for cls in (AC9_PT_DisplayTrial, AC9_OT_DisplaySilhouetteInfo, AC9_OT_DisplayTheme, AC9_OT_DisplayTrialReset):
        bpy.utils.unregister_class(cls)
