# SPDX-License-Identifier: GPL-3.0-or-later
"""A pattern edit with 3D Follows Edits off, carried and prepared ahead from a timer, then undone and redone.
An edge moved as the Edit Pieces tool moves it; the head start (resume_ahead with a carried folder) made on its own; it writes
nothing into the scene; Undo gives back the scene before the click and drops it with its folders; Redo gives back
the edited scene (Fable REVIEW_fable_carried_ahead must 5).
Run in an isolated GUI: blender --factory-startup --enable-event-simulate --python this.py -- <parent> <out.json>.
The timer operates only this Blender window. It never sends operating-system input.
"""
import sys, os, json, traceback, time
from pathlib import Path
ARGS = sys.argv[sys.argv.index('--') + 1:]; OUT = Path(ARGS[1]); OUT.parent.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, ARGS[0]); sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.update(AC9_RESUME_AHEAD='1', AC9_EDIT_AHEAD_TRY='1')
import bpy
import ac9_cloth_sim as A
from mathutils import Quaternion
from bpy_extras.view3d_utils import location_3d_to_region_2d
from ac9_cloth_sim import draft_tool as T, dart_ui as DU, store, pattern_view as PV, selection as SEL
from ac9_cloth_sim import resume_ahead as RA
from ac9_cloth_sim.core import spec as S, draft as D
from symmetry_scene import setup, snapshot
A.register(); bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.filepaths.temporary_directory = str(OUT.parent)
bpy.context.preferences.edit.use_global_undo = True
R = {'ok': False, 'phase': 0, 'marks': []}; phase = 0; start = time.monotonic()
from ac9_cloth_sim import dress as DR
_trace0 = DR._trace


def _note(e, **k):
    if len(R['marks']) < 60 and (e.startswith('resume_ahead') or e.startswith('carry_ahead')):
        R['marks'].append([round(time.monotonic() - start, 2), e, {x: str(v)[:120] for x, v in k.items()}])


RA._mark = _note
DR._trace = lambda e, **k: (_note(e, **k), _trace0(e, **k))[1]


def write():
    OUT.write_text(json.dumps(R, indent=2, default=str), encoding='utf-8')


def ahead():
    a = RA._A.get('ahead')
    return a if a and a.get('carried') else None


def tick():
    global phase, area, region, win, before, after, n, l, hitxy, made
    try:
        assert time.monotonic() - start < 150, 'carried ahead modal test timed out'
        win = bpy.context.window
        if phase == 0:
            for kind, env in [('CONFIG', 'BLENDER_USER_CONFIG'), ('EXTENSIONS', 'BLENDER_USER_EXTENSIONS')]:
                if env in os.environ:
                    assert Path(bpy.utils.user_resource(kind)).resolve() == Path(os.environ[env]).resolve()
            area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
            region = next(r for r in area.regions if r.type == 'WINDOW')
            with bpy.context.temp_override(window=win, area=area, region=region):
                old, n, l, _, _initial = setup(OUT.parent / 'carried_results', 'dart')
                props = bpy.context.scene.ac9_cloth_sim
                props.follow_edits = False             # the default (DECISIONS cloth-sim-follow-edits-stays-off)
                props.native_three = True
                SEL.apply(bpy.context, [n], active=n, view='pattern')
                DU._select_seam(bpy.context, l)
                bpy.ops.wm.tool_set_by_id(name=T.TOOL_ID)
                space = area.spaces.active; space.region_3d.view_rotation = Quaternion((1, 0, 0, 0))
                space.region_3d.view_perspective = 'ORTHO'; space.region_3d.view_distance = 1.1
                space.region_3d.view_location = PV.to_world(PV.layout_matrix(bpy.context), [[200, 250]])[0]
                space.region_3d.lock_rotation = True
            phase = 10
        elif phase == 10:                              # the view drawn once: the pointer over the piece
            with bpy.context.temp_override(window=win, area=area, region=region):
                old = store.get(bpy.context)[0]
                target = S.Outline(D.piece(old, n)).at(S.Outline(D.piece(old, n)).s_of('E3', .25))
                xy = location_3d_to_region_2d(region, area.spaces.active.region_3d,
                                              PV.to_world(PV.layout_matrix(bpy.context), [target])[0])
                assert xy is not None
                hitxy = (int(xy.x), int(xy.y))
            x, y = hitxy; x += region.x; y += region.y
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
            phase = 1
        elif phase == 1:
            # an edge moved as the Edit Pieces tool moves it (store.begin_edit, move_lines, commit with the pattern
            # before; not a piece moved whole: the edited mesh and the carry are worked out ahead), its undo step
            # written as the tool's click writes it
            import copy
            with bpy.context.temp_override(window=win, area=area, region=region):
                R['why_not_before'] = RA.why_not(bpy.context, *RA._garment(bpy.context))
                bpy.ops.ed.undo_push(message='before the edit')
                before = snapshot()
                spec, _outlines, owner = store.begin_edit(bpy.context)
                new = copy.deepcopy(spec)
                changed = T.move_lines(new, [('edge', n, 'E3')], (0.0, -4.0))
                T.commit(bpy.context, new, changed, old_spec=spec, owner=owner)
                bpy.ops.ed.undo_push(message='Move Lines')
            RA.arm()                                   # as a Live run's press does: the next press made ahead
            phase = 3; R['clicked'] = time.monotonic() - start
        elif phase == 3:
            props = bpy.context.scene.ac9_cloth_sim
            R['after_click'] = dict(sync_pending=props.sync_pending, follow_edits=props.follow_edits,
                                    status=props.dress_status, changed=snapshot()['spec'] != before['spec'])
            assert props.sync_pending, '3D Follows Edits off: the edit is still to take'
            if ahead() is None:
                R['waits'] = R.get('waits', 0) + 1
                R['carry_why'] = T._CARRY_AHEAD.get('why')
                if R['waits'] == 10:                   # what the carry ahead is waiting on (a failing run's record)
                    try:
                        sp = store.get(bpy.context)[0]
                        g = DR.garment(sp)
                        from ac9_cloth_sim import result_reference as RR_
                        base = S.loads(RR_.open_result(DR.job_of(g)).dressed_spec_text())
                        R['diag'] = dict(
                            out=T._CARRY_AHEAD.get('out') is not None,
                            tick=bpy.app.timers.is_registered(T._carry_ahead_tick),
                            thread=str(T._CARRY_AHEAD.get('thread')),
                            due=T._PREWARM_TIMER['due'] - time.monotonic(), drag=str(T._state.get('drag')),
                            prewarm=DR._prewarm_running(), mesh_ready=DR.mesh_ready(sp, props.sim_mm),
                            key_differs=T.cloth_key(base) != T.cloth_key(sp))
                        T._carry_inputs(bpy.context, base, sp, T._pending_hints(base), None, ahead=True)
                    except Exception:
                        R['diag_error'] = traceback.format_exc()[-600:]
                assert time.monotonic() - start < 40, "no head start made"
                R['phase'] = phase; write()
                return .3
            made = ahead()
            R['made_after_click_s'] = round(time.monotonic() - start - R['clicked'], 2)
            with bpy.context.temp_override(window=win, area=area, region=region):
                after = snapshot()
                assert after['spec'] != before['spec'], 'modal click did not apply'
                dirs = [made['carried']['d'], made['info']['dir']]
                R['folders'] = [os.path.isfile(os.path.join(d, 'job.json')) for d in dirs]
                assert all(R['folders']), dirs
                assert bpy.ops.ed.undo() == {'FINISHED'}
                R['undo_equal'] = snapshot() == before
                assert R['undo_equal'], 'Undo mismatch after a head start'
                R['dropped_on_undo'] = RA._A.get('ahead') is None
                assert R['dropped_on_undo']
                R['folders_after_undo'] = [os.path.isfile(os.path.join(d, 'job.json')) for d in dirs]
                assert not any(R['folders_after_undo']), dirs
                assert bpy.ops.ed.redo() == {'FINISHED'}
                R['redo_equal'] = snapshot() == after
                assert R['redo_equal'], 'Redo mismatch after a head start'
            R['ok'] = True; write(); bpy.ops.wm.quit_blender(); return None
        R['phase'] = phase; write()
    except Exception:
        R['error'] = traceback.format_exc(); write(); bpy.ops.wm.quit_blender(); return None
    return .6


bpy.app.timers.register(tick, first_interval=2.)
