"""Native 2D R -> physical result -> native Undo/Redo -> private save/reopen.

Healthy five-point cloth with a 5 mm wrinkle; only this Blender's event queue.
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(ARGS[1]); OUT.parent.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, ARGS[0])
import bpy
import numpy as np
import ac9_cloth_sim as A
from ac9_cloth_sim import store as ST, pattern_view as PAT, placed_view as PV, draft_tool as DT, work_screen as WS
from ac9_cloth_sim.core import spec as S, draft as D, material_frame as MF

A.register()
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.edit.use_global_undo = True
bpy.context.preferences.view.show_splash = False
R = {'ok': False}; phase = 0; started = time.monotonic()


def snap():
    sp = ST.get(bpy.context)[0]; ob = PV.objects(sp)['A']
    return {'world': PV.hand_shape(ob)[2].tolist(), 'spec': ST.text(bpy.context).as_string(),
            'axes': ob.data.get('ac9_material_axes'), 'frame': ob.data.get('ac9_material_frame')}


def tick():
    global phase, before, after, initial, expected
    try:
        assert time.monotonic() - started < 100, 'native material operation timed out'
        win = bpy.context.window
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with bpy.context.temp_override(window=win, area=area, region=region):
            if phase == 0:
                for kind, env in [('CONFIG', 'BLENDER_USER_CONFIG'), ('EXTENSIONS', 'BLENDER_USER_EXTENSIONS')]:
                    assert Path(bpy.utils.user_resource(kind)).resolve() == Path(os.environ[env]).resolve()
                for ob in list(bpy.data.objects):
                    bpy.data.objects.remove(ob, do_unlink=True)
                sp = S.new_spec('NativeMaterial')
                D.add_polygon(sp, [(0,0),(30,0),(30,20),(0,20)], name='A')
                sp['placement']['A'] = {'guide': 'flat', 'anchor': [15,10],
                                         'flat': {'o': [15,10,100], 'R': np.eye(3).tolist()}}
                ST.new_text(bpy.context, sp['name']); ST.write(bpy.context, sp, keep=True)
                PAT.rebuild(bpy.context, *ST.get(bpy.context)); PAT.require_integrity(bpy.context, sp)
                v = np.array([[0,0],[30,0],[30,20],[0,20],[15,10]], float)
                t = np.array([[0,1,4],[1,2,4],[2,3,4],[3,0,4]])
                initial = np.c_[v, np.full(5,100.)]
                PV.build(bpy.context, sp, {'names':['A'],'V0':v}, [t], [initial], [])
                ob = PV.objects(sp)['A']; initial[4,2] += 5
                PV.write_local_result(ob, initial*.001)
                bpy.context.scene.ac9_cloth_sim.follow_edits = True
                WS.pattern_view(win, area)
                km = bpy.context.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
                key = km.keymap_items.new('ac9_cloth_sim.pattern_transform', type='F8', value='PRESS')
                key.properties.mode = 'ROTATE'; key.properties.pieces = '["A"]'
                bpy.context.view_layer.update()
                bpy.ops.ed.undo_push(message='material reference input')
                before = snap(); R['before'] = before
                expected = initial.copy()
                phase = 1
            elif phase == 1:
                x, y = region.x + region.width//2, region.y + region.height//2
                win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
                win.event_simulate(type='F8', value='PRESS', x=x, y=y)
                win.event_simulate(type='F8', value='RELEASE', x=x, y=y)
                phase = 2
            elif phase == 2:
                if DT._state['drag'] is None:
                    return .2
                for key, text in [('NINE','9'), ('ZERO','0')]:
                    win.event_simulate(type=key, value='PRESS', unicode=text)
                    win.event_simulate(type=key, value='RELEASE')
                win.event_simulate(type='RET', value='PRESS'); win.event_simulate(type='RET', value='RELEASE')
                phase = 3
            elif phase == 3:
                if DT._state['drag'] is not None:
                    return .2
                after = snap(); R['after'] = after
                R['rotation_error_mm'] = float(np.linalg.norm(np.asarray(after['world'])-expected, axis=1).max())
                assert R['rotation_error_mm'] < .001
                assert json.loads(after['frame'])['angle'] == 90
                bpy.ops.ed.undo('INVOKE_DEFAULT'); phase = 4
            elif phase == 4:
                undone = snap(); R['undo'] = undone
                np.testing.assert_allclose(undone['world'], before['world'], atol=.001)
                assert undone['spec'] == before['spec'] and undone['axes'] == before['axes']
                bpy.ops.ed.redo('INVOKE_DEFAULT'); phase = 5
            elif phase == 5:
                redone = snap(); R['redo'] = redone
                np.testing.assert_allclose(redone['world'], after['world'], atol=.001)
                assert redone['axes'] == after['axes'] and redone['frame'] == after['frame']
                bpy.context.preferences.filepaths.save_version = 0
                bpy.context.preferences.filepaths.file_preview_type = 'NONE'
                path = str(OUT.parent/'native_material.blend')
                bpy.ops.wm.save_as_mainfile(filepath=path)
                bpy.ops.wm.open_mainfile(filepath=path); phase = 6
            elif phase == 6:
                reopened = snap(); R['reopened'] = reopened
                np.testing.assert_allclose(reopened['world'], after['world'], atol=.001)
                assert reopened['axes'] == after['axes'] and reopened['frame'] == after['frame']
                assert not (OUT.parent/'native_material.blend1').exists()
                R['ok'] = True
                OUT.write_text(json.dumps(R, indent=2), encoding='utf8')
                bpy.ops.wm.quit_blender(); return None
        R['phase'] = phase; OUT.write_text(json.dumps(R, indent=2), encoding='utf8')
        return .3
    except Exception:
        R['error'] = traceback.format_exc(); R['phase'] = phase
        OUT.write_text(json.dumps(R, indent=2), encoding='utf8')
        bpy.ops.wm.quit_blender(); return None


bpy.app.timers.register(tick, first_interval=.7, persistent=True)
