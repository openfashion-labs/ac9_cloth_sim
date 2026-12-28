# SPDX-License-Identifier: GPL-3.0-or-later
"""A line above Setup when the repository's index Blender already copied has a newer version of the add-on, and a
one-time offer to let Blender check for updates at start-up (DECISIONS cloth-sim-update-notice-2026-12-17).

Nothing here talks to the network: Blender alone syncs a remote repository (at start-up when that repository's
"Check for Updates on Startup" is on and online access is allowed, or when the person asks in Preferences), and
writes the index this reads (core/update_notice). Only an add-on installed from a remote repository shows anything;
a local install (a folder, a development checkout) has no index to read.
"""
import os
from pathlib import Path

import bpy
from .core import update_notice as UN
from .i18n import CTX, tx

_cache = {'index_key': None, 'latest': None, 'state': None, 'installed': None}


def own_repo(context):
    """The remote repository this add-on was installed from, or None."""
    parts = (__package__ or '').split('.')
    if len(parts) != 3 or parts[0] != 'bl_ext':
        return None
    # getattr: a stand-in context (the F3 check's) may have no extension settings
    for repo in getattr(getattr(context.preferences, 'extensions', None), 'repos', ()):
        if repo.module == parts[1] and repo.enabled and repo.use_remote_url:
            return repo
    return None


def state_path():
    """Where what was closed is kept, or None when the add-on is not an installed extension."""
    try:
        return Path(bpy.utils.extension_path_user(__package__, create=True)) / UN.STATE_NAME
    except (OSError, ValueError):
        return None


def state():
    if _cache['state'] is None:
        path = state_path()                    # not an extension: nothing to remember, nothing is shown either
        _cache['state'] = UN.read_state(path) if path is not None else {}
    return _cache['state']


def remember(**changes):
    s = dict(state())
    s.update(changes)
    _cache['state'] = s
    path = state_path()
    if path is not None:
        UN.write_state(path, s)


def installed_version():
    if _cache['installed'] is None:
        from .support_info import package_version
        _cache['installed'] = package_version()
    return _cache['installed']


def _platform():
    try:
        from bl_pkg.bl_extension_utils import platform_from_this_system
        return platform_from_this_system()
    except Exception:       # no platform filter when Blender's helper moves; a version for another OS is rare
        return None


def latest(repo):
    """The newest version in the copied index, read again only when the file changed."""
    path = os.path.join(repo.directory, *UN.INDEX_PATH)
    try:
        st = os.stat(path)
        key = (path, st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key != _cache['index_key']:
        index = UN.read_index(path) if key else None
        pkg = __package__.split('.')[-1]
        _cache['latest'] = UN.newest(index, pkg, bpy.app.version, _platform()) if index else None
        _cache['index_key'] = key
    return _cache['latest']


def online():
    return bpy.app.online_access


def what(context):
    """(newer version to announce or None, offer to check at start-up)."""
    repo = own_repo(context)
    if repo is None:
        return None, False
    s = state()
    return (UN.newer_to_show(installed_version(), latest(repo), s),
            UN.offer_sync(repo.use_sync_on_startup, online(), s))


class AC9_OT_UpdateShow(bpy.types.Operator):
    """Open the extensions list in Preferences to update to the new version"""
    bl_idname = "ac9_cloth_sim.update_show"
    bl_label = "Update"
    bl_options = set()          # not INTERNAL: Blender shows no tooltip for an internal operator

    @classmethod
    def poll(cls, context):
        # Preferences opens in a new window: not without one (a background Blender raises)
        return not bpy.app.background and context.window is not None

    def execute(self, context):
        bpy.ops.extensions.userpref_show_for_update()
        return {'FINISHED'}


class AC9_OT_UpdateDismiss(bpy.types.Operator):
    """Hide this until a newer version comes out"""
    bl_idname = "ac9_cloth_sim.update_dismiss"
    bl_label = "Close"
    bl_options = set()          # not INTERNAL: Blender shows no tooltip for an internal operator

    @classmethod
    def poll(cls, context):
        return what(context)[0] is not None

    def execute(self, context):
        newer, _ = what(context)
        if newer:
            remember(dismissed=newer)
        _redraw(context)
        return {'FINISHED'}


class AC9_OT_UpdateSyncOn(bpy.types.Operator):
    """Let Blender check this add-on's repository for updates each time it starts (turns on Check for Updates on Startup in Preferences)"""
    bl_idname = "ac9_cloth_sim.update_sync_on"
    bl_label = "Check for Updates Automatically"
    bl_options = set()          # not INTERNAL: Blender shows no tooltip for an internal operator

    @classmethod
    def poll(cls, context):
        return what(context)[1]

    def execute(self, context):
        repo = own_repo(context)
        if repo is not None:
            repo.use_sync_on_startup = True
            context.preferences.is_dirty = True
        remember(sync_offer_done=True)
        _redraw(context)
        return {'FINISHED'}


class AC9_OT_UpdateSyncDismiss(bpy.types.Operator):
    """Do not offer this again"""
    bl_idname = "ac9_cloth_sim.update_sync_dismiss"
    bl_label = "Close"
    bl_options = set()          # not INTERNAL: Blender shows no tooltip for an internal operator

    @classmethod
    def poll(cls, context):
        return what(context)[1]

    def execute(self, context):
        remember(sync_offer_done=True)
        _redraw(context)
        return {'FINISHED'}


def _redraw(context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


class AC9_PT_SimUpdate(bpy.types.Panel):
    """A new version in the copied index, above Setup; no header to fold it away (Setup is often folded)."""
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "AC9 Cloth Sim"
    bl_label = "New Version"
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls, context):
        newer, offer = what(context)
        return bool(newer or offer)

    def draw(self, context):
        newer, offer = what(context)
        col = self.layout.column(align=True)
        if newer:
            # the sentence takes what the two fixed-width buttons leave (a plain row split it in three equal parts
            # and cut the sentence short in the default sidebar width)
            row = col.row(align=True)
            row.label(text_ctxt=CTX, text="New version available", icon='INFO')
            sub = row.row(align=True)
            sub.ui_units_x = 3
            sub.operator("ac9_cloth_sim.update_show", text=tx("Update"), translate=False)
            sub = row.row(align=True)
            sub.ui_units_x = 1
            sub.operator("ac9_cloth_sim.update_dismiss", text="", icon='X')
        if offer:
            row = col.row(align=True)
            row.operator("ac9_cloth_sim.update_sync_on", icon='FILE_REFRESH')
            row.operator("ac9_cloth_sim.update_sync_dismiss", text="", icon='X')


CLASSES = (AC9_OT_UpdateShow, AC9_OT_UpdateDismiss, AC9_OT_UpdateSyncOn, AC9_OT_UpdateSyncDismiss, AC9_PT_SimUpdate)
