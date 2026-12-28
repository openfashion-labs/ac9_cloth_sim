# SPDX-License-Identifier: GPL-3.0-or-later
"""A Live press with nothing changed since the last run stopped: its result folder made ahead.

After a Live run stops and the scene has been still for a second, the same prepare() a press would call runs once
(about 0.2 s of the main thread on a 49k-point garment, 2026-12-21) and its folder and arrays are kept. A press that
finds every input of that prepare as it was (the pattern text, the scene settings, the garment's shape and object, the
body and Collision objects as evaluated, the frame) takes them and skips the reads and prepare (0.3 s of a press).
Anything different, or anything this first version does not compare (another garment, pins, placed or Reset pieces,
a pattern edit the garment has not taken), and the press runs as before; a folder made ahead and not taken is removed
(it never was a result: no garment names it).

The folder is made by prepare() itself, so it is what the press would have written; only when it was made differs.
AC9_VERIFY_RESUME=1 (tests): the press runs as before as well and the two folders are compared (verify()).
Off with AC9_RESUME_AHEAD=0. Experiments: claude_start_resume_2026-12-20 DESIGN_resume_one.md, Fable
REVIEW_fable_resume_one.md (a copy of the last folder misses files; the same prepare() run earlier does not)."""
import hashlib
import json
import os
import time

import bpy
import numpy as np

STILL_S = 0.3                      # the scene unchanged this long after a run before the folder is made
_A = {'ahead': None, 'lite': None, 't': 0.0, 'armed': False, 'polling': False, 'made_for': None}


DEFAULT_ON = True                  # on with a window under Fast Simulation Start (user 2026-12-22, speed_switches.py)


def enabled():
    """Under Fast Simulation Start (dress.fast_start), off by default; AC9_RESUME_AHEAD=1/0 forces it (tests)."""
    env = os.environ.get('AC9_RESUME_AHEAD')
    if env is not None:
        return env != '0'
    if bpy.app.background or not DEFAULT_ON:
        return False
    try:
        from . import dress as DR
        return bool(DR.fast_start())
    except Exception:
        return False


def carry_enabled():
    """A pattern edit the garment has not taken (3D Follows Edits off) made ahead as well: with the trial's flag
    (AC9_EDIT_AHEAD_TRY, on by default with a window, speed_switches.py). AC9_CARRIED_AHEAD=0: off."""
    return (os.environ.get('AC9_EDIT_AHEAD_TRY') == '1' and os.environ.get('AC9_CARRIED_AHEAD') != '0')


def _mark(event, **fields):
    try:
        from .solver.lifecycle_trace import mark
        mark(event, **fields)
    except Exception:
        pass


def _h(*arrays):
    m = hashlib.sha1()
    for a in arrays:
        a = np.ascontiguousarray(a)
        m.update(str((a.dtype.str, a.shape)).encode()); m.update(a.tobytes())
    return m.hexdigest()


# what the panel shows of the last run (status lines, the log's tail): written by the run and by prepare() itself,
# never read by prepare()
SHOWN_ONLY = ('dress_status', 'dress_status_record', 'dress_status_brief', 'dress_status_brief_of', 'log_tail')


def _props(props, depth=0):
    """Every property's value; a nested group and each item of a collection whole (3 levels), a datablock by name
    and session_uid."""
    out = {}
    for p in props.bl_rna.properties:
        k = p.identifier
        if k == 'rna_type' or (depth == 0 and k in SHOWN_ONLY):
            continue
        try:
            v = getattr(props, k)
        except Exception:
            continue
        if p.type == 'POINTER':
            if v is not None and isinstance(v, bpy.types.PropertyGroup) and depth < 3:
                v = _props(v, depth + 1)
            else:
                v = (getattr(v, 'name', None), getattr(v, 'session_uid', None)) if v is not None else None
        elif p.type == 'COLLECTION':
            v = [(_props(x, depth + 1) if depth < 3 and hasattr(x, 'bl_rna') else repr(x)) for x in v]
        elif hasattr(v, '__len__') and not isinstance(v, str):
            v = tuple(v)
        out[k] = repr(v) if not isinstance(v, (dict, list)) else v
    return out


def _garment(context):
    from . import store
    from . import dress as DR
    spec = store.get(context)[0]
    return spec, (DR.garment(spec) if spec is not None else None)


def why_not(context, spec, g, carried=False):
    """Why a folder cannot be made ahead now (None: it can). carried: for a pattern edit the garment has not taken
    (3D Follows Edits off), carried into a folder of its own first (make): the checks of the garment's own pattern
    left out."""
    from . import dress as DR
    from . import placed_view as PLV
    if spec is None or g is None:
        return 'no garment'
    props = context.scene.ac9_cloth_sim
    if not getattr(props, 'native_three', False) or getattr(props, 'accurate_research', False):
        return 'not the Native 3 Live'
    if getattr(props, 'sync_pending', False) and not carried:
        return 'a pattern edit to take'
    if g.get(DR.JOB_MISSING_PROP) or not DR.job_of(g):
        return 'no result to go on from'
    if g.mode != 'OBJECT':
        return 'garment not in Object Mode'
    if DR.reset_pieces(g):
        return 'Reset pieces'
    if PLV.objects(spec):
        return 'placed pieces'
    for ob in context.scene.objects:
        if ob.type == 'MESH' and ob.name.startswith(DR.GARMENT_PREFIX) and ob != g:
            return 'another garment'
    from . import pin_paint as PINP
    if PINP.has_pins(context, resting=True):
        return 'pins'
    from . import result_reference as RR
    from . import draft_tool as DT
    from .core import spec as S_
    try:
        dressed = RR.open_result(DR.job_of(g)).dressed_spec_text()
    except Exception:
        dressed = None
    if dressed is None or (DT.cloth_key(S_.loads(dressed)) != DT.cloth_key(spec)) != carried:
        return 'the garment has not taken the pattern' if not carried else 'no pattern edit to carry'
    # what the press's own steps would do or refuse (Fable REVIEW_fable_resume_ahead B): a folder that does not
    # describe the mesh (job_or_from_mesh makes it anew), a piece still covered (_carry_pending's "3D not updated")
    from . import garment_view as GV
    if GV.fits(g, DR.job_of(g)) is not True:
        return 'the result does not describe the garment'
    from .core import material_frame as MF
    if any(MF.region_path(p['name'], p.get(MF.KEY)) for p in spec['pieces']):
        if carried:
            return 'a material region'
        from . import display_state as DS
        if any(v.get('covered_by') and v['solid'] for v in DS.snapshot(spec).values()):
            return 'a piece the 3D has not taken'
    return None


def snapshot(context, spec, g):
    """Every input prepare() reads for this press, as values to compare (ms on a 49k-point garment)."""
    from . import store
    from . import dress as DR
    from . import placement as PL
    props = context.scene.ac9_cloth_sim
    co, tri = PL.body_arrays(context, props.body)
    cols, col_arr = DR.collider_arrays(context, exclude=g)
    shown = DR.garment_co(context, g)
    prefs = None
    try:
        prefs = _props(context.preferences.addons[__package__].preferences)
    except Exception:
        pass
    t_ = store.text(context)
    return dict(text=t_.as_string() if t_ is not None else None, blend=bpy.data.filepath,
                scene=context.scene.session_uid,
                props=_props(props), prefs=prefs, frame=(context.scene.frame_current, context.scene.frame_subframe),
                # not ac9_job: saving the result moves the folder seconds after a Stop (4-5 s to a USB disk), the
                # result the same; the press goes on from the garment's folder then (AC9_VERIFY_RESUME compares)
                g=(g.name, g.session_uid, g.data.session_uid, DR.frozen(g),
                   tuple(round(x, 9) for r in g.matrix_world for x in r),
                   tuple((m.name, m.type, m.show_viewport) for m in g.modifiers)),
                shown=_h(shown), body=_h(co, tri), cols=(tuple(ob.name for ob in cols), _h(*[a for ct in col_arr for a in ct])))


def _lite(context):
    spec, g = _garment(context)
    if g is None:
        return None
    from . import dress as DR
    from . import overlay
    from . import store
    t = store.text(context)
    return (hash(t.as_string()) if hasattr(t, 'as_string') else None, g.session_uid,
            overlay.epoch(g), overlay.epoch(g.data), context.scene.frame_current,
            bool(getattr(context.scene.ac9_cloth_sim, 'sync_pending', False)))


def discard(reason):
    a = _A['ahead']
    _A['ahead'] = None
    if a is None:
        return
    _mark('resume_ahead_discard', why=reason)
    _remove(a['info'].get('dir'))
    if a.get('carried') and not a.get('carried_taken'):
        _remove(a['carried'].get('d'))         # the carried folder: no garment names it until a press takes it


def _remove(d):
    if not d:
        return
    try:                                       # job_archive.remember's entry for it (where it would be saved)
        from pathlib import Path
        from . import job_archive as JA
        JA._TARGETS.pop(str(Path(d).resolve()), None)
    except Exception:
        pass
    if os.path.isdir(d):
        try:                                   # never a result (no garment names it): removed as old runs are
            from .core import job_workspace as W
            from .core.result_names import JOB
            W.remove_files(d, first=W.REQUIRED[1:], last=(JOB,))
        except Exception:
            pass


def _warm(context):
    """prepare(shapes_only=True) for the still scene: its start shapes kept for make's prepare (dress._initial_kept).
    Nothing written into the scene: a change is marked (and the folder made after it is not taken)."""
    spec, g = _garment(context)
    why = why_not(context, spec, g)
    if _carried_case(context, why):
        # a pattern edit the garment has not taken: its carried folder written on this turn, the start shapes on the
        # next (below, kept by dress._initial_kept), the rest of prepare on make's -- each turn of the screen's wait
        # under 0.35 s (Fable REVIEW_fable_carried_ahead must 6: the carry and prepare 0.34-0.37 s together; prepare
        # alone 0.41-0.47 s at 6 mm, 0.26 of it the start shapes, 2026-12-22 prof_make6)
        k = _A.get('carried_kept')
        if k is None or k[0] != _lite(context):
            _drop_carried_kept()
            why, carried = _carry_step(context, spec, g)
            if carried == 'wait':
                return 'wait'
            if carried:
                _A['carried_kept'] = (_lite(context), carried)
                return 'again'
            return None
    elif why:
        return None
    from . import dress as DR
    from . import build_ahead as BA
    from . import undo_guard as UG
    t = time.perf_counter()
    fp0 = UG.fingerprint()
    was = dict(BA._QUIET)
    BA._QUIET['on'], BA._QUIET['lines'] = True, []
    try:
        DR.prepare(context, context.scene.ac9_cloth_sim.sim_mm, shapes_only=True)
    except Exception as exc:                               # noqa: BLE001 -- make works it out itself
        _mark('resume_ahead_warm_error', error=repr(exc)[:300])
    finally:
        BA._QUIET.clear(); BA._QUIET.update(was)
    same = UG.fingerprint() == fp0
    _mark('resume_ahead_warm', s=round(time.perf_counter() - t, 3), same=same)
    if not same:
        _A['made_for'] = None


def _drop_carried_kept():
    """The carried folder written on a turn of its own (_carry_step) and not made into a press's folder: removed."""
    k = _A.pop('carried_kept', None)
    if k is not None:
        _remove(k[1].get('d'))


def _carry_step(context, spec, g):
    """(why, carried): a pattern edit the garment has not taken, carried into a folder of its own, the garment left
    as it is (3D Follows Edits off, the default: DECISIONS cloth-sim-follow-edits-stays-off-2026-12-22); the press
    writes the garment from it (dress.py, before it reads the screen) and goes on from it. carried 'wait': the carry
    still on its thread. Only when every piece on is in the carried folder: a piece the last result did not have
    (made in a Live run, turned on again) is laid out by the press's screen_ready, not by prepare (Fable
    REVIEW_fable_carried_ahead must 1)."""
    from . import draft_tool as DT
    if DT._CARRY_AHEAD['out'] is None:
        # the carry (or the edited mesh before it) still being worked out: nothing read here. why_not opens the
        # result and keys the pattern; asked every poll while the mesh is made, it slowed the mesh's thread from
        # 2.0 to 3.0-3.3 s on a 49k-point garment at 6 mm (2026-12-22, cw_fine6_on2 against cw_fine6_off)
        t_ = DT._CARRY_AHEAD.get('thread')
        if (t_ is not None and t_.is_alive()) or bpy.app.timers.is_registered(DT._carry_ahead_tick):
            return None, 'wait'
    why = why_not(context, spec, g, carried=True)
    if why is not None:
        return why, None
    from . import draft_tool as DT
    t_ = time.perf_counter()
    carried = DT.pending_written(context, g, spec)
    if carried == 'wait':
        return None, 'wait'
    if not carried:
        return 'nothing carried', None
    if set(map(str, carried.get('pieces', ()))) - set(carried['names']):
        _remove(carried['d'])
        return 'pieces the last result did not have', None
    _mark('resume_ahead_carried', s=round(time.perf_counter() - t_, 3), job=carried['d'])
    return None, carried


def _carried_case(context, why):
    return (why == 'a pattern edit to take' and not context.scene.ac9_cloth_sim.follow_edits and carry_enabled())


def make(context):
    """The folder for the next press, made now. Returns it, None (nothing made) or 'wait' (a pattern edit's carry
    still being worked out: asked again at the next poll)."""
    spec, g = _garment(context)
    why = why_not(context, spec, g)
    props = context.scene.ac9_cloth_sim
    carried = None
    if _carried_case(context, why):
        k = _A.pop('carried_kept', None)
        if k is not None and k[0] == _lite(context):
            why, carried = None, k[1]                      # written on the turn before (_warm): only prepare here
        else:
            if k is not None:
                _remove(k[1].get('d'))
            why, carried = _carry_step(context, spec, g)
            if carried == 'wait':
                return 'wait'
    if why:
        _mark('resume_ahead_skip', why=why)
        return None
    from . import dress as DR
    from . import start_check as SC
    t = time.perf_counter()
    snap = snapshot(context, spec, g)
    if carried is not None:
        # the start shapes are read from the garment's mesh after the press's carry: as garment_object writes them
        # (float32 m) and shown_shape reads them back. The screen is read at the press, after the garment is
        # written (only placed pieces' screen shapes are taken as starts, and a garment with them is not made ahead)
        cj = carried['d']
        shown = (np.asarray(carried['X'], np.float64) * 0.001).astype(np.float32).astype(np.float64) * 1000.0
        screen0, sources0 = None, {}
    else:
        cj = DR.job_of(g)
        shown = DR.shown_shape(context, g)
        sources0 = {}
        try:
            screen0 = SC.read_screen(context, spec, g, 'LIVE', sources0)
        except Exception:
            screen0 = None
    from . import build_ahead as BA
    from . import undo_guard as UG
    fp0 = UG.fingerprint()
    was = dict(BA._QUIET)
    BA._QUIET['on'], BA._QUIET['lines'] = True, []         # no log lines into the scene from a timer: shown at the
    try:                                                    # press that takes it (Fable C)
        info, arrays = DR.prepare(context, props.sim_mm, None, cj, shown, live=True, redo=[],
                                  redo_shown=DR.frozen(g), local=None, new_placed={}, phase_at=None,
                                  screen=(screen0, sources0) if screen0 is not None else None)
        lines = BA._QUIET.get('lines') or []
    except BaseException:
        if carried is not None:                             # no garment names it: kept in the recovery place for
            _remove(carried['d'])                           # good otherwise (Fable REVIEW_fable_carried_ahead must 4)
        raise
    finally:
        BA._QUIET.clear(); BA._QUIET.update(was)
    discard('replaced')
    _A['ahead'] = dict(info=info, arrays=arrays, screen0=screen0, sources0=sources0, snap=snap, cj=cj, lines=lines,
                       carried=carried, cj0=DR.job_of(g) if carried is not None else None)
    # prepare() wrote into the scene itself (a migration's store.commit, leaving an edit mode): not a still scene's
    # folder, and the press must do it with an undo step (Fable D)
    if UG.fingerprint() != fp0 or snapshot(context, spec, g) != snap:
        discard('prepare changed the scene')
        return None
    _mark('resume_ahead_made', s=round(time.perf_counter() - t, 3), job=info.get('dir'))
    return _A['ahead']


def DR_job(g):
    from . import dress as DR
    return DR.job_of(g)


def _swap(v, old, new):
    if isinstance(v, str):
        return v.replace(old, new) if v.startswith(old) else v
    if isinstance(v, dict):
        return {k: _swap(x, old, new) for k, x in v.items()}
    if isinstance(v, list):
        return [_swap(x, old, new) for x in v]
    return v


def _moved(a, cj):
    """The result it went on from saved since (moved from the recovery folder beside the .blend): the folder made
    ahead names the old place in job.json (mesh.from_job, the only difference AC9_VERIFY_RESUME found, 2026-12-21).
    Named anew, as the press would have."""
    old = a.get('cj')
    if not old or not cj or old == cj:
        return
    if os.path.basename(os.path.normpath(old)) != os.path.basename(os.path.normpath(cj)):
        # another result, not the same one saved (an undo back to the one before): not this folder's
        discard('another result')
        return False
    a['info'] = _swap(a['info'], old, cj)
    a['cj'] = cj
    from .core.result_names import JOB
    p = os.path.join(a['info']['dir'], JOB)
    try:
        with open(p, encoding='utf-8') as fh:
            j = json.load(fh)
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(_swap(j, old, cj), fh, ensure_ascii=False, indent=1)
    except (OSError, ValueError):
        pass
    _mark('resume_ahead_moved')


def _carried_moved(a, now):
    """The result the carried edit was carried from saved since (moved beside the .blend after its Stop): its old
    place named anew in what was made ahead (the carried folder's and the press's folder's job.json, the info), as
    the press's own carry would name it. False: another result."""
    old = a.get('cj0')
    if old == now:
        return True
    if not old or not now or os.path.basename(os.path.normpath(old)) != os.path.basename(os.path.normpath(now)):
        return False
    from .core.result_names import JOB
    a['info'] = _swap(a['info'], old, now)
    a['carried']['job'] = now
    for d in (a['carried']['d'], a['info'].get('dir')):
        p = os.path.join(d, JOB) if d else None
        if not p or not os.path.exists(p):
            continue
        try:
            with open(p, encoding='utf-8') as fh:
                j = json.load(fh)
            with open(p, 'w', encoding='utf-8') as fh:
                json.dump(_swap(j, old, now), fh, ensure_ascii=False, indent=1)
        except (OSError, ValueError):
            return False
    a['cj0'] = now
    _mark('resume_ahead_moved', carried=True)
    return True


def take(context):
    """At a Live press: what was made ahead when every input is as it was then, else None (the press goes on as
    before). The folder is the press's from here on."""
    if not enabled():
        return None
    a = _A['ahead']
    if a is None:
        _mark('resume_ahead_miss', why='nothing made')
        return None
    t = time.perf_counter()
    spec, g = _garment(context)
    why = why_not(context, spec, g, carried=bool(a.get('carried')))
    if why is None and a.get('carried') and (_carried_moved(a, DR_job(g)) is False
                                             or not context.scene.ac9_cloth_sim.sync_pending
                                             or context.scene.ac9_cloth_sim.follow_edits):
        why = 'not the edit carried ahead'
    now = snapshot(context, spec, g) if why is None else None
    if now != a['snap']:
        diff = why or sorted(k for k in a['snap'] if a['snap'][k] != now.get(k))
        if not why and 'props' in diff:
            diff = diff + ['props.' + k for k in a['snap']['props'] if a['snap']['props'][k] != now['props'].get(k)][:5]
        discard('changed')
        _mark('resume_ahead_miss', why=diff, s=round(time.perf_counter() - t, 3))
        return None
    if not a.get('carried') and _moved(a, DR_job(g)) is False:
        _mark('resume_ahead_miss', why='another result', s=round(time.perf_counter() - t, 3))
        return None
    if os.environ.get('AC9_VERIFY_RESUME') == '1':
        _mark('resume_ahead_hit', s=round(time.perf_counter() - t, 3), verify=True)
        return dict(a, verify=True)
    _A['ahead'] = None
    _mark('resume_ahead_hit', s=round(time.perf_counter() - t, 3))
    return a


def _files(d):
    out = {}
    for root, _dirs, names in os.walk(d):
        for n in names:
            p = os.path.join(root, n)
            out[os.path.relpath(p, d).replace('\\', '/')] = p
    return out


def _norm(v, d):
    if isinstance(v, str):
        return v.replace(d, '<d>').replace(d.replace('\\', '/'), '<d>')
    if isinstance(v, dict):
        return {k: _norm(x, d) for k, x in v.items()}
    if isinstance(v, list):
        return [_norm(x, d) for x in v]
    return v


def verify(a, info, arrays):
    """AC9_VERIFY_RESUME: the folder made ahead against the one this press made the usual way. Recorded
    (lifecycle 'resume_ahead_verify'); the press uses its own; the one made ahead is removed."""
    da, db = a['info']['dir'], info['dir']
    fa, fb = _files(da), _files(db)
    diffs = []
    for k in sorted(set(fa) | set(fb)):
        if k not in fa or k not in fb:
            diffs.append('only ' + ('press' if k in fb else 'ahead') + ': ' + k)
            continue
        if k.endswith('.json'):
            try:
                ja, jb = json.load(open(fa[k], encoding='utf-8')), json.load(open(fb[k], encoding='utf-8'))
            except ValueError:
                ja = jb = None
            if ja is not None:
                for drop in ('prep_s', 'addon'):
                    if isinstance(ja, dict): ja.pop(drop, None); jb.pop(drop, None)
                na, nb = _norm(ja, da), _norm(jb, db)
                if na != nb:
                    keys = (sorted(x for x in set(na) | set(nb) if na.get(x) != nb.get(x))
                            if isinstance(na, dict) and isinstance(nb, dict) else [])
                    diffs.append('json: ' + k + ' ' + ','.join(keys[:8]) + ' ' + ' | '.join(
                        repr(na.get(x))[:160] + ' / ' + repr(nb.get(x))[:160] for x in keys[:2]))
                continue
        if k.endswith('.txt') or k.endswith('.jsonl'):
            continue                                       # logs: times differ
        if open(fa[k], 'rb').read() != open(fb[k], 'rb').read():
            diffs.append('bytes: ' + k)
    same_arrays = all(np.array_equal(x, y) for x, y in zip(a['arrays'], arrays))
    _mark('resume_ahead_verify', diffs=diffs[:30], n_files=len(fb), arrays_equal=bool(same_arrays))
    _A['ahead'] = a
    discard('verified')
    return diffs, same_arrays


def _archive_busy():
    """The last run's result not saved yet: its folder still to be released or written, ac9_job still to change
    (made before that, a folder was thrown away about 2 s later and the press after it missed, 2026-12-21)."""
    lease = _A.get('lease')
    if lease is not None and (not lease.get('writer_released') or '_after_release' in lease):
        return True
    try:
        from . import job_archive as JA
        return os.environ.get('AC9_RESUME_AFTER_SAVE') == '1' and bool(
            JA._WRITER.pending or not JA._WRITER.results.empty() or JA._DEFERRED_EXPORTS or JA._DEFERRED_TASKS)
    except Exception:
        return False


def arm(lease=None):
    """A Live press started: once it stops, its result is saved and the scene is still, make the next press's
    folder."""
    if not enabled():
        return
    _A['armed'], _A['lease'] = True, lease
    if not _A['polling']:
        _A['polling'] = True
        bpy.app.timers.register(_poll, first_interval=0.5, persistent=True)


def _running():
    try:
        from . import dress as DR
        return bool(DR.AC9_OT_SimDress.running()) or DR.retired_running()
    except Exception:
        return True


def _busy(context):
    """The person in the middle of something (a modal operator such as a view drag or a grab, a render): not a still
    moment to take 0.25-0.5 s of the main thread (Fable REVIEW_fable_resume_ahead)."""
    try:
        if bpy.app.is_job_running('RENDER'):
            return True
        return any(len(w.modal_operators) for w in context.window_manager.windows)
    except Exception:
        return False


@bpy.app.handlers.persistent
def _on_undo(*_):
    discard('undo')
    _drop_carried_kept()


@bpy.app.handlers.persistent
def _on_load(*_):
    _A['armed'] = False
    discard('file loaded')
    _drop_carried_kept()


_HANDLERS = ((bpy.app.handlers, 'undo_post', _on_undo), (bpy.app.handlers, 'redo_post', _on_undo),
             (bpy.app.handlers, 'load_post', _on_load))


def register():
    for h, name, fn in _HANDLERS:
        lst = getattr(h, name)
        if fn not in lst:
            lst.append(fn)


def unregister():
    for h, name, fn in _HANDLERS:
        lst = getattr(h, name)
        if fn in lst:
            lst.remove(fn)
    _A['armed'] = False
    discard('unregistered')
    _drop_carried_kept()


def _submit_pending(context):
    """The trial: the folder made last, sent as a build; an older build still holding the solver: tried again at the
    next poll, without making the folder again (Fable REVIEW_fable_stage1_trial must 1)."""
    info = _A.get('to_build')
    if info is None:
        return
    if _A['ahead'] is None or _A['ahead'].get('info') is not info:
        _A['to_build'] = None                              # discarded since: nothing to build
        return
    from . import build_ahead as BA_
    if BA_.submit_folder(context, info) != 'busy':
        _A['to_build'] = None


WAIT_S = 10.0                      # a carry still on its thread waited for this long after the edit's still point


def _waiting(now):
    """A carry still on its thread: True while it is waited for (asked again at the next poll), False once given up
    for this edit -- the press carries as before. Counted from the edit's first wait; a new edit (_poll, the lite
    changed) counts anew (Fable REVIEW_fable_carried_ahead must 2)."""
    w0 = _A.get('wait_t')
    if w0 is None:
        _A['wait_t'] = w0 = now
    if now - w0 < WAIT_S:
        return True
    if not _A.get('gave_up'):
        _mark('resume_ahead_skip', why='carry not worked out in 10 s')
    _A['gave_up'] = True
    return False


def _poll():
    iv = 0.05 if os.environ.get('AC9_EDIT_AHEAD_TRY') == '1' else 0.3
    if _A.get('to_build') is not None:
        try:
            _submit_pending(bpy.context)
        except Exception as exc:                           # noqa: BLE001
            _A['to_build'] = None
            _mark('resume_ahead_error', error=repr(exc)[:300])
    if not _A['armed'] or not enabled():
        _A['polling'] = False
        return None
    try:
        context = bpy.context
        if _running() or _archive_busy() or _busy(context):
            _A['lite'] = None
            return iv
        lite = _lite(context)
        now = time.monotonic()
        if lite != _A['lite']:
            _A['lite'], _A['t'] = lite, now
            _A['wait_t'] = None                            # a new edit: its carry waited for from now
            _A['gave_up'] = False
            _drop_carried_kept()
            if _A['ahead'] is not None and _A['made_for'] != lite:
                old = _A['made_for'] or ()
                discard('changed while still: ' + ','.join(
                    str(i) for i, (x, y) in enumerate(zip(old, lite or ())) if x != y))
            return iv
        still = 0.05 if os.environ.get('AC9_EDIT_AHEAD_TRY') == '1' else STILL_S    # the trial: an edit is the still point
        if lite is None or now - _A['t'] < still or _A['made_for'] == lite:
            return iv
        trial = os.environ.get('AC9_EDIT_AHEAD_TRY') == '1'
        if trial and os.environ.get('AC9_EDIT_AHEAD_SPLIT') == '1' and _A.get('warmed_for') != lite:
            # the preparation in turns (Fable REVIEW_fable_stage1_gaps.md A.3): the start shapes first, in a turn of
            # their own, then the folder (make), then the send -- no turn of the screen's wait over about 0.3 s
            _A['warmed_for'] = lite
            w_ = _warm(context)
            if (w_ == 'wait' and _waiting(now)) or w_ == 'again':
                _A['warmed_for'] = None                    # the carry still on its thread, or written: this turn again
            return iv
        _A['made_for'] = lite
        # once per run: a file opened later, never pressed, makes nothing (Fable E). The trial (DESIGN_fable_stage1.md,
        # with 3D Follows Edits on): every still scene after an edit, its folder sent on as a build
        _A['armed'] = trial
        made = make(context)
        if made == 'wait':                                 # the carry of a pattern edit still on its thread
            if _waiting(now):
                _A['made_for'] = None
                _A['armed'] = True
            return iv
        _A['wait_t'] = None
        _A['to_build'] = made['info'] if trial and made is not None else None
        if os.environ.get('AC9_EDIT_AHEAD_SPLIT') != '1':
            _submit_pending(context)                       # split: sent at the next poll, a turn of its own
    except Exception as exc:                               # noqa: BLE001 -- a press then runs as before
        _mark('resume_ahead_error', error=repr(exc)[:300])
    return iv
