# SPDX-License-Identifier: GPL-3.0-or-later
"""Edit Guides as a person does it: a click on a cylinder's line in the work screen's 3D view picks it, with Whole
Pieces and with 3D Placement the active tool (no tool's ray could pick one, user 2026-12-10); the Tool tab then shows
the picked guide. With Whole Pieces a click inside the shape picks it too, the smallest on the screen where several
lie, and a click on nothing unpicks (Shift: not); 3D Placement picks by the lines only. Every line drawn picks a guide
(user 2026-12-24: a click on some did nothing).
Run in an isolated GUI: blender --factory-startup --enable-event-simulate --python this.py -- <parent> <out.json>.
The timer operates only this Blender window. It never sends operating-system input.
"""
import json
import math
import sys
import time
import traceback
from pathlib import Path

ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(ARGS[1])
OUT.parent.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, ARGS[0])
import bpy  # noqa: E402
import ac9_cloth_sim as A  # noqa: E402
from mathutils import Quaternion, Vector  # noqa: E402
from bpy_extras.view3d_utils import location_3d_to_region_2d  # noqa: E402
from ac9_cloth_sim import silhouette as SI  # noqa: E402

A.register()
bpy.context.preferences.use_preferences_save = False
R = {'ok': False, 'phase': 0}
phase = 0
start = time.monotonic()
st = {}


def write():
    OUT.write_text(json.dumps(R, indent=2), encoding='utf-8')


def window_region(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def click(win, xy, shift=False):
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=xy[0], y=xy[1])
    win.event_simulate(type='LEFTMOUSE', value='PRESS', x=xy[0], y=xy[1], shift=shift)
    win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=xy[0], y=xy[1], shift=shift)


def tick():
    global phase
    try:
        assert time.monotonic() - start < 120, 'timed out'
        win = bpy.context.window_manager.windows[0]
        if phase == 0:
            area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
            with bpy.context.temp_override(window=win, area=area, region=window_region(area)):
                assert bpy.ops.ac9_cloth_sim.add_avatar() == {'FINISHED'}
                assert bpy.ops.ac9_cloth_sim.new_pattern(name="G") == {'FINISHED'}
                assert bpy.ops.ac9_cloth_sim.work_screen() == {'FINISHED'}
            phase = 1
        elif phase == 1:
            world = None
            for a in [a for a in win.screen.areas if a.type == 'VIEW_3D']:
                with bpy.context.temp_override(window=win, area=a, region=window_region(a)):
                    if not SI.pattern_view(bpy.context):
                        world = a
            assert world is not None
            rv3d = world.spaces.active.region_3d
            rv3d.view_perspective = 'ORTHO'
            rv3d.view_rotation = Quaternion((math.sqrt(0.5), math.sqrt(0.5), 0, 0))     # front
            rv3d.view_location = Vector((0.0, 0.0, 1.0))
            rv3d.view_distance = 2.5
            with bpy.context.temp_override(window=win, area=world, region=window_region(world)):
                assert bpy.ops.ac9_cloth_sim.edit_guides() == {'FINISHED'}
            st.update(world=world)
            phase = 2
        elif phase == 2:
            from ac9_cloth_sim import guide_edit as GE, overlay as O
            world = st['world']
            reg, rv = window_region(world), world.spaces.active.region_3d
            assert all(len(ob.data.vertices) == 0 for ob in GE.objects().values())      # Blender draws nothing
            px = lambda p: location_3d_to_region_2d(reg, rv, Vector(p))
            lv = GE.live()
            R['missed'], R['steps'] = {}, []
            persp = Quaternion((math.sqrt(0.5), math.sqrt(0.5), 0, 0)), Quaternion((0.75, 0.55, 0.2, 0.3)).normalized()
            with bpy.context.temp_override(window=win, area=world, region=reg):
                for v, rot in enumerate(persp):
                    rv.view_rotation = rot
                    rv.view_perspective = 'PERSP' if v else 'ORTHO'
                    rv.update()
                    n = miss = 0
                    for name, g in lv.items():
                        L = GE._drawn_lines(bpy.context, name, g, False)
                        for p, q in zip(L[0::2], L[1::2]):
                            m = px((p + q) / 2)
                            if m is not None and 0 < m.x < reg.width and 0 < m.y < reg.height:
                                n += 1
                                miss += GE.pick(bpy.context, m.x, m.y) is None
                    R['missed'][v] = (miss, n)
                    assert n > 100 and miss == 0, (v, miss, n)
                rv.view_rotation, rv.view_perspective = persp[0], 'ORTHO'
                rv.update()
            leg, arm, torso = lv['leg_R'], lv['arm_L'], lv['torso']
            def at(g, x, h):
                return [0.001 * (g['o'][i] + x * g['R'][0][i] + h * g['R'][2][i]) for i in range(3)]
            mid = lambda g: 0.5 * (g['h0'] + g['h1'])
            # between two lines, off the middle ring: the shape, not a line
            inside = lambda g, dh=0.2: at(g, 0.45 * g['r'], mid(g) + dh * (g['h1'] - g['h0']))
            low = at(leg, -leg['r'] if leg['R'][0][0] > 0 else leg['r'], leg['h0'])
            WP, PT = 'ac9_cloth_sim.transform_pattern_tool', 'ac9_cloth_sim.place_tool'
            # beside the body, off every guide: 0.9 m out, or as far as this window's view goes (the click fell outside
            # the region in a narrower window)
            x0 = torso['o'][0] * 0.001
            u, w = px((x0, 0.0, 0.2)).x, px((x0 + 0.9, 0.0, 0.2)).x
            far = (x0 + 0.9 * min(1.0, (reg.width - 12 - u) / (w - u)), 0.0, 0.2)
            # just beside an arrow of the gizmo (the picked guide's origin + px): the pick stays (it jumped to the
            # guide behind, or off, user 2026-12-24); well past the arrow's end it does not
            st['clicks'] = [(WP, low, False, ['leg_R']), (WP, (22, 94), False, ['leg_R']),
                            (WP, (94, 22), False, ['leg_R']), (WP, (94, -22), False, ['leg_R']),
                            (WP, (0, 160), False, ['arm_R']), (WP, low, False, ['leg_R']),
                            (WP, far, True, ['leg_R']), (WP, far, False, []),
                            (WP, inside(torso), False, ['torso']), (WP, inside(leg, -0.2), False, ['leg_R']),
                            (WP, inside(arm), False, ['arm_L']), (WP, far, False, []),
                            (PT, inside(torso), False, []), (PT, low, False, ['leg_R'])]
            st.update(inside_arm=inside(arm), far=far)
            phase = 3
        elif phase == 3:
            tool, p, shift, want = st['clicks'][0]
            world = st['world']
            reg = window_region(world)
            with bpy.context.temp_override(window=win, area=world, region=reg):
                bpy.ops.wm.tool_set_by_id(name=tool, space_type='VIEW_3D')
            if len(p) == 2:
                from ac9_cloth_sim import guide_edit as GE
                prefs = bpy.context.preferences
                k = prefs.view.gizmo_size * prefs.system.ui_scale / 75.0
                o = GE.objects()[GE.picked()[0]].matrix_world.translation
                v = location_3d_to_region_2d(reg, world.spaces.active.region_3d, o) + Vector(p) * k
            else:
                v = location_3d_to_region_2d(reg, world.spaces.active.region_3d, Vector(p))
            assert 0 < v.x < reg.width and 0 < v.y < reg.height, (p, tuple(v))
            click(win, (reg.x + int(v.x), reg.y + int(v.y)), shift)
            phase = 4
        elif phase == 4:
            from ac9_cloth_sim import guide_edit as GE
            want = st['clicks'].pop(0)[3]
            R['steps'].append((want, GE.picked()))
            assert GE.picked() == want, R['steps']
            assert want or bpy.context.view_layer.objects.active not in GE.objects().values()    # no dot left
            phase = 3
            if not st['clicks']:
                # the garment's panel is away while editing (user 2026-12-24)
                from ac9_cloth_sim import tool_tab as TT
                assert not TT.AC9_PT_ToolGarment.poll(bpy.context)
                # right clicks: the guide under the cursor is picked and its menu opens; on none the pick stays
                st['rights'] = [(st['inside_arm'], ['arm_L'], True), (st['far'], ['arm_L'], False)]
                phase = 5
        elif phase == 5:
            from ac9_cloth_sim import guide_edit as GE
            world = st['world']
            reg = window_region(world)
            with bpy.context.temp_override(window=win, area=world, region=reg):
                bpy.ops.wm.tool_set_by_id(name='ac9_cloth_sim.transform_pattern_tool', space_type='VIEW_3D')
            v = location_3d_to_region_2d(reg, world.spaces.active.region_3d, Vector(st['rights'][0][0]))
            GE._menu['on'] = None
            x, y = reg.x + int(v.x), reg.y + int(v.y)
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
            win.event_simulate(type='RIGHTMOUSE', value='PRESS', x=x, y=y)
            win.event_simulate(type='RIGHTMOUSE', value='RELEASE', x=x, y=y)
            phase = 6
        elif phase == 6:
            from ac9_cloth_sim import guide_edit as GE
            _p, want, on = st['rights'].pop(0)
            R['steps'].append((want, GE.picked(), GE._menu['on']))
            assert GE.picked() == want and GE._menu['on'] is on, R['steps']
            win.event_simulate(type='ESC', value='PRESS', x=0, y=0)
            win.event_simulate(type='ESC', value='RELEASE', x=0, y=0)
            phase = 5
            if not st['rights']:
                assert bpy.context.scene.ac9_guide_length > 0.1
                R['ok'] = True
                write()
                bpy.ops.wm.quit_blender()
                return None
        R['phase'] = phase
        return 0.3
    except Exception:
        R['error'] = traceback.format_exc()
        write()
        bpy.ops.wm.quit_blender()
        return None


bpy.app.timers.register(tick, first_interval=1.0)
