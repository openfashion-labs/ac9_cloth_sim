# SPDX-License-Identifier: GPL-3.0-or-later
"""The studio's temporary native Extras setting, owned by a known AC9 screen role.

No Area index or RNA address is saved. Split/ambiguous screens are left alone.
The Screen lease survives saving and script reload; scene active-state edges also
cover Undo/Redo. An explicit manual change is never forced back on later ticks.
"""
import bpy

MARK = 'ac9_studio_extras'
SHADING_MARK = 'ac9_studio_shading'
SHADING = {'type': 'RENDERED', 'use_scene_lights_render': True, 'use_scene_world_render': True}


def _shading_entry(screen):
    entry = screen.get(SHADING_MARK)
    if (entry is None or not hasattr(entry, 'get')
            or not isinstance(entry.get('owner'), bpy.types.Scene)
            or not isinstance(entry.get('session'),str) or not entry.get('session')
            or not isinstance(entry.get('undo_session'),str)
            or type(entry.get('active')) not in (bool, int)
            or entry.get('active') not in (False, True)):
        return None
    before, manual = entry.get('before'), entry.get('manual')
    if not hasattr(before, 'get') or not hasattr(manual, 'get'):
        return None
    if before.get('type') not in ('WIREFRAME', 'SOLID', 'MATERIAL', 'RENDERED'):
        return None
    for key in SHADING:
        if type(manual.get(key)) not in (bool, int) or manual.get(key) not in (False, True):
            return None
        if key != 'type' and (type(before.get(key)) not in (bool, int) or before.get(key) not in (False, True)):
            return None
    return entry


def _prepare_shading(context):
    from . import work_screen as WS
    window = context.window
    if (not window or window.scene != context.scene or not window.workspace
            or window.workspace.name != WS.NAME):
        return False
    space = _world(window.screen)
    if space is None:
        return False
    previous = _shading_entry(window.screen)
    if previous and previous['owner'] != context.scene and previous['active']:
        return False
    from . import studio_view as S
    st = S.state(context.scene)
    window.screen[SHADING_MARK] = {
        'owner': context.scene, 'active': True,
        'session': st.display_session, 'undo_session': st.display_previous,
        'before': {key: getattr(space.shading, key) for key in SHADING},
        'manual': {key: False for key in SHADING}}
    for key, value in SHADING.items():
        setattr(space.shading, key, value)
    return True


def _sync_shading(screen, scene, space):
    from . import studio_view as S
    entry = _shading_entry(screen)
    if not entry or entry['owner'] != scene:
        return
    st = S.state(scene)
    active = bool(st.active and st.owner == scene)
    if st.display_session != entry['session']:
        if active or st.display_session != entry['undo_session']:
            return
    before, manual = entry['before'], entry['manual']
    for key, value in SHADING.items():
        expected = value if entry['active'] else before[key]
        if getattr(space.shading, key) != expected:
            manual[key] = True
        if active != bool(entry['active']) and not manual[key]:
            setattr(space.shading, key, value if active else before[key])
    entry['active'] = active


def preview_reason(context):
    space = _world(context.window.screen) if context.window else None
    if space is None or any(getattr(space.shading, key) != value for key, value in SHADING.items()):
        return 'View the studio lighting in the left 3D view using Rendered shading with Scene Lights and Scene World'
    return ''


def _world(screen):
    from . import work_screen as WS
    if not screen or not screen.is_editable or not screen.get(WS.LOOK_MARK):
        return None
    views = [a.spaces.active for a in screen.areas if a.type == 'VIEW_3D']
    if len(views) != 2 or any(s.region_quadviews for s in views):
        return None
    world = [s for s in views if not s.region_3d.lock_rotation]
    pattern = [s for s in views if s.region_3d.lock_rotation]
    return world[0] if len(world) == len(pattern) == 1 else None


def _entry(screen):
    value = screen.get(MARK)
    if (value is None or not hasattr(value, 'get')
            or not isinstance(value.get('owner'), bpy.types.Scene)
            or any(type(value.get(k)) not in (bool, int) or value.get(k) not in (False, True)
                   for k in ('before', 'active', 'manual'))):
        return None
    return value


def prepare(context):
    from . import work_screen as WS
    for win in context.window_manager.windows:
        if win.scene != context.scene or not win.workspace or win.workspace.name != WS.NAME:
            continue
        screen = win.screen
        space = _world(screen)
        if space is None:
            continue
        old = _entry(screen)
        if old is not None and old['owner'] != context.scene and old['active']:
            continue
        screen[MARK] = {'owner': context.scene, 'before': bool(space.overlay.show_extras),
                        'active': True, 'manual': False}
        space.overlay.show_extras = False
    return _prepare_shading(context)


def _sync(screen, scene):
    from . import studio_view as S
    entry = _entry(screen)
    space = _world(screen)
    if space is not None:
        _sync_shading(screen, scene, space)
    if entry is None or space is None or entry['owner'] != scene:
        return
    st = S.state(scene)
    active = bool(st.active and st.owner == scene)
    expected = False if entry['active'] else bool(entry['before'])
    if space.overlay.show_extras != expected:
        entry['manual'] = True
    if active != bool(entry['active']):
        if not entry['manual']:
            space.overlay.show_extras = False if active else bool(entry['before'])
        entry['active'] = active


def sync(window):
    from . import work_screen as WS
    if window.workspace and window.workspace.name == WS.NAME:
        _sync(window.screen, window.scene)


def restore(scene):
    wm = bpy.context.window_manager
    for window in wm.windows if wm else ():
        if window.scene == scene:
            sync(window)
