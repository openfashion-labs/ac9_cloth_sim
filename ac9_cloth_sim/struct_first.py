# SPDX-License-Identifier: GPL-3.0-or-later
"""The structure of an edited garment's next build, known before its start shape (a development switch, step a only:
AC9_STRUCT_FIRST_KEY=1).

The worker's model has two parts: its structure (triangles, stitches, the flat pattern, the settings: the kept model's
key, resident_runner.structure_key, leaves the 3D start shape out) and the positions a begin writes again. After an
edit the structure follows from the meshed pattern alone, about 0.75 s after the commit, while the build is sent at
about 2.9 s once the carry has made the start shape. This step only checks that the structure made early is the one
the build gets: when the edited pattern is meshed and triangulated for its carry (draft_tool._carry_inputs) its
scene index and pattern are written to a folder of their own with a stand-in start shape, and the key of that is
compared with the key of the build sent later (build_ahead.submit_folder): a 'struct_first_key' mark, same or not and
which arrays and settings differ. Nothing is sent and nothing waits for it.
Design: experiments claude_start_resume_2026-12-20 DESIGN_fable_stage2_carry.md section 3.2 a."""
import json
import os
import shutil
import tempfile
import threading

import numpy as np

from .core.result_names import JOB as RN_JOB

_STATE = dict(key=None, idx=None, pattern=None, cfg=None, folder=None, gen=0)
_LOCK = threading.Lock()


def enabled():
    return os.environ.get('AC9_STRUCT_FIRST_KEY') == '1' or sending()


def sending():
    """AC9_STRUCT_FIRST=1 (step b): the structure is also sent to the waiting solver as a build."""
    return os.environ.get('AC9_STRUCT_FIRST') == '1'


def _send(gen, folder, cfg, solver_env, key):
    """On the main thread (a timer): the structure to the solver, if it is still the latest edit's."""
    try:
        with _LOCK:
            if gen != _STATE['gen'] or _STATE.get('folder') != folder:
                return None
            _STATE['folder'] = None                 # the build owns the folder now (build_ahead removes it)
        import bpy
        from . import build_ahead as BA
        from .core import result_names as RN
        BA.submit_structure(bpy.context, folder, os.path.join(folder, RN.INDEX), os.path.join(folder, RN.AVATAR), cfg,
                            solver_env, key)
    except Exception as exc:                        # noqa: BLE001
        _trace('struct_first_error', error=repr(exc)[:400])
    return None


def _trace(event, **fields):
    try:
        from .solver.lifecycle_trace import mark
        mark(event, **fields)
    except Exception:                               # noqa: BLE001
        pass


def _stand_in(arrays, names):
    """A start shape that is finite and squashes no triangle: each piece's flat pattern at z = 0, 20 mm apart."""
    flat = np.asarray(arrays.flat, np.float64)
    X = np.zeros((len(flat), 3))
    X[:, :2] = flat
    offs = list(arrays.offsets) + [len(flat)]
    for i in range(len(names)):
        X[offs[i]:offs[i + 1], 2] = 0.02 * i
    return X


def _arrays_of(path, skip=('Xinit', 'Xclo')):
    from .solver import resident_runner as RR
    return {k: v for k, v in RR._digests_made(path).items() if k not in skip}


def _unlinked(spec, pat):
    """pat as dress._prepare writes it to pattern.npz: a mirrored pair set apart by Unlink is not a pair for the
    solver (its twin_src -1), the same rule."""
    from . import dress as DR
    _sym, ts, linked, nm_ = DR._mirror_settings(spec, pat)
    if any(ts_ >= 0 for ts_ in ts):
        ts2 = np.array(ts, copy=True)
        for i, j in enumerate(ts):
            if j >= 0 and frozenset((nm_[i], nm_[int(j)])) not in linked:
                ts2[i] = -1
        pat = dict(pat, twin_src=ts2)
    return pat


def _make(gen, pat, tris, job, spec):
    from .core import prepare_plan as PP
    from .core import result_names as RN
    from .solver import resident_runner as RR
    arrays = PP.assemble(pat, tris, [np.zeros((len(pat[f'V{i}']), 3)) for i in range(len(pat['names']))])
    X = _stand_in(arrays, arrays.names)
    offs = np.array(arrays.offsets)
    extra = {'E_seam': pat['stitch_seam']} if 'stitch_seam' in pat else {}
    if 'stitch_off' in pat and len(pat['stitch_off']):
        so_ = pat['stitch_off']
        extra['E_st_off'] = np.stack([offs[so_[:, 0]] + so_[:, 1], offs[so_[:, 2]] + so_[:, 3]], 1)
        extra['E_seam_off'] = pat['stitch_off_seam']
    d = tempfile.mkdtemp(prefix='ac9_struct_first_')
    np.savez(os.path.join(d, RN.INDEX), offs=offs, E_st=arrays.stitches, fp=arrays.face_pieces, Xclo=X, Xinit=X,
             flat=arrays.flat, F=arrays.triangles, **extra)
    np.savez(os.path.join(d, RN.PATTERN), **_unlinked(spec, pat))
    # the rest of the folder as the last run left it (the avatar, a mirror map): the settings name files there
    for f in os.listdir(job):
        p = os.path.join(job, f)
        if os.path.isfile(p) and not os.path.exists(os.path.join(d, f)) and f.endswith('.npz'):
            shutil.copy2(p, os.path.join(d, f))
    text = open(os.path.join(job, 's1', 'config.json'), encoding='utf-8').read()
    for a in {job, job.replace('\\', '/'), json.dumps(job)[1:-1]}:
        b = d if a == job else (d.replace('\\', '/') if '/' in a else json.dumps(d)[1:-1])
        text = text.replace(a, b)
    cfg = json.loads(text)
    if cfg.get('sew_first'):
        # the pieces that may be held while sewing (dress._prepare): after an edit, every piece goes on from the
        # result the garment shows, the edited ones not (their pattern is not the one that result was dressed with)
        from . import dress as DR
        cfg['sew_first'] = dict(cfg['sew_first'], eligible=DR._hold_eligible(
            spec, pat, [str(n) for n in pat['names']], set(), job))
    key = RR.structure_key(os.path.join(d, RN.INDEX), os.path.join(d, RN.AVATAR), cfg)
    with _LOCK:
        if gen != _STATE['gen']:
            shutil.rmtree(d, ignore_errors=True)
            return
        old = _STATE.get('folder')
        _STATE.update(key=key, idx=_arrays_of(os.path.join(d, RN.INDEX)),
                      pattern=_arrays_of(os.path.join(d, RN.PATTERN), ()), cfg=json.loads(key)['cfg'], folder=d)
    if old:
        shutil.rmtree(old, ignore_errors=True)
    _trace('struct_first_made', gen=gen)
    if sending():
        try:
            solver_env = json.load(open(os.path.join(job, RN_JOB), encoding='utf-8')).get('solver_env', {})
        except (OSError, ValueError):
            solver_env = {}
        import bpy
        import functools
        bpy.app.timers.register(functools.partial(_send, gen, d, cfg, solver_env, key), first_interval=0.0)


def note(pat, tris, job, spec):
    """The meshed edited pattern (draft_tool._carry_inputs): its structure worked out on a thread."""
    if not enabled() or not job or not os.path.isfile(os.path.join(job, 's1', 'config.json')):
        return
    with _LOCK:
        _STATE['gen'] += 1
        gen = _STATE['gen']
        _STATE['key'] = None

    def run():
        try:
            _make(gen, pat, tris, job, spec)
        except Exception as exc:                    # noqa: BLE001
            _trace('struct_first_failed', error=repr(exc)[:400])
    threading.Thread(target=run, daemon=True, name='ac9_struct_first').start()


def compare(key, idx, pattern):
    """The build being sent (build_ahead.submit_folder): its key against the structure made early."""
    if not enabled():
        return
    with _LOCK:
        early = dict(_STATE)
    if early.get('key') is None:
        _trace('struct_first_key', same=None, why='not made')
        return
    if key == early['key']:
        _trace('struct_first_key', same=True)
        return
    differ = []
    try:
        real = _arrays_of(idx)
        differ += ['idx:' + n for n in sorted(set(real) | set(early['idx'])) if real.get(n) != early['idx'].get(n)]
        if os.path.isfile(pattern):
            real = _arrays_of(pattern, ())
            differ += ['pattern:' + n for n in sorted(set(real) | set(early['pattern']))
                       if real.get(n) != early['pattern'].get(n)]
        c = json.loads(key)['cfg']
        differ += ['cfg:' + k for k in sorted(set(c) | set(early['cfg'])) if c.get(k) != early['cfg'].get(k)]
        for k in sorted(set(c) | set(early['cfg'])):           # a setting held as a dict: which of its entries
            x, y = c.get(k), early['cfg'].get(k)
            if x != y and isinstance(x, dict) and isinstance(y, dict):
                differ += ['cfg:%s.%s=%s/%s' % (k, n, str(x.get(n))[:80], str(y.get(n))[:80])
                           for n in sorted(set(x) | set(y)) if x.get(n) != y.get(n)]
        a = json.loads(key)['avatar'] != json.loads(early['key'])['avatar']
        if a:
            differ.append('avatar')
    except Exception as exc:                        # noqa: BLE001
        differ.append('compare failed: ' + repr(exc)[:200])
    _trace('struct_first_key', same=False, differ=differ[:40])
