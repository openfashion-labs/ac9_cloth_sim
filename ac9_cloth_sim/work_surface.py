# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep both Solid work surfaces in step with Blender. No global preference writes."""
import bpy

WORLD = (.64, .68, .72)
PATTERN = (.82, .85, .88)
WORLD_MARK, PATTERN_MARK = 'ac9_light_world', 'ac9_light_pattern'
_KEYS = (WORLD_MARK, PATTERN_MARK)
_INTERVAL = .25


def _cancel(callback):
    if callback is not None and bpy.app.timers.is_registered(callback):
        bpy.app.timers.unregister(callback)


# Reload Scripts can re-execute this module before register() sees the old callback.
_cancel(globals().get('_tick'))


def light_theme(theme):
    """Recognise Blender Light by its actual widget, header and viewport colours.
    A preset path alone survives manual edits. Leave unfamiliar palettes as authored.
    These are ThemeWidgetColors/ThemeSpaceGradient gamma values (Blender 5.2)."""
    button = theme.user_interface.wcol_regular
    space = theme.view_3d.space
    grad = space.gradients
    return all(all(round(x * 255) == expected for x in color[:3])
               for color, expected in ((button.inner, 219), (button.text, 26), (space.header, 153),
                                       (grad.high_gradient, 100), (grad.gradient, 100)))


def _sync(screen, area, pattern, light):
    """Own only a change from THEME and the exact colour we set in this role.
    A saved screen can move to a different machine. Keep the former viewport colour
    on the screen itself so switching back to Dark can restore it after a reload."""
    key = _KEYS[pattern]
    target = PATTERN if pattern else WORLD
    sh = area.spaces.active.shading
    if light and sh.type != 'SOLID':
        return
    previous = screen.get(key)
    if previous is not None:
        if isinstance(previous, str) or not hasattr(previous, '__len__') or len(previous) != 3:
            return
        if sh.background_type != 'VIEWPORT' or any(abs(a-b) > 1e-5 for a, b in zip(sh.background_color, target)):
            # Even an explicit switch back to THEME must stick on the next tick.
            screen[key] = 'manual'
            return
        if light:
            return
        sh.background_color = tuple(previous)
        sh.background_type = 'THEME'
        del screen[key]
    elif light and sh.background_type == 'THEME':
        screen[key] = list(sh.background_color)
        sh.background_color = target
        sh.background_type = 'VIEWPORT'
    else:
        return
    area.tag_redraw()


def apply(screen, light):
    """Only the known two-view layout; do not guess the identity of split views."""
    views = [a for a in screen.areas if a.type == 'VIEW_3D']
    if len(views) != 2:
        return
    roles = [bool(a.spaces.active.region_3d.lock_rotation) for a in views]
    if roles[0] == roles[1]:
        return
    for a, pattern in zip(views, roles):
        _sync(screen, a, pattern, light)


def _tick():
    """Observe theme switches and workspace changes, including loading another file.
    Read a few values only for visible AC9 screens. Never cache RNA across calls."""
    from . import work_screen as ws
    try:
        wm = bpy.context.window_manager
        for win in wm.windows if wm else ():
            if not win.workspace or win.workspace.name != ws.NAME:
                continue
            version = win.workspace.get('ac9_ws_version')
            if type(version) is not int or not 1 <= version <= ws.VERSION:
                continue
            screen = win.screen
            if screen and screen.is_editable and screen.get(ws.LOOK_MARK):
                apply(screen, light_theme(bpy.context.preferences.themes[0]))
                from . import studio_surface
                studio_surface.sync(win)
    except (AttributeError, ReferenceError, RuntimeError):
        # Windows and screens can disappear while restoring a file or a workspace.
        pass
    return _INTERVAL


def register():
    if not bpy.app.background and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=_INTERVAL, persistent=True)


def unregister():
    _cancel(_tick)
    for screen in getattr(bpy.data, 'screens', ()):
        if screen.is_editable and any(key in screen for key in _KEYS):
            apply(screen, False)
