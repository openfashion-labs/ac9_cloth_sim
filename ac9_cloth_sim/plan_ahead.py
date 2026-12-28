# SPDX-License-Identifier: GPL-3.0-or-later
"""The Native 3 batch plan of an edited pattern, made before the press (AC9_PLAN_AHEAD=1, on by default with a window: speed_switches.py).

After a pattern edit the press's fresh build spent about 1.1 s making the three-batch plan, which follows from the
mesh and the seams alone (solver/native_three_ahead.py). Once the edited pattern is meshed and triangulated for its
carry (draft_tool._carry_inputs: the head start after the edit and the press's own carry), its structure -- the
solver's triangles and stitches as prepare assembles them (core/prepare_plan.assemble), no positions -- is written
and one small process in the solver's Python makes the plan into the plan store the press's build reads. Nothing
waits for it: a press that comes first makes its own plan as before; a plan made here that does not hold is
rebuilt by the press, never used wrong. One process at a time, the older one stopped by its own handle.
Design: experiments claude_start_resume_2026-12-20 DESIGN_fable_plan_ahead.md."""
import hashlib
import os
import subprocess
import threading
import time

import numpy as np

_STATE = dict(process=None, digest=None, out=None, started=0.0, gen=0, launch=None)
_LOCK = threading.Lock()
_START = threading.Lock()
KEEP = 4                                            # structure files kept (the last ones; each 1-3 MB)


def enabled():
    """AC9_PLAN_AHEAD=1 (speed_switches.py) and Preferences > Fast Simulation Start on (dress.fast_start)."""
    if os.environ.get('AC9_PLAN_AHEAD') != '1':
        return False
    try:
        from . import dress as DR
        return bool(DR.fast_start())
    except Exception:                               # noqa: BLE001 -- no Blender (the tests): the switch alone
        return True


def _structure(pat, tris):
    from .core import prepare_plan as PP
    arrays = PP.assemble(pat, tris, [pat[f'V{i}'] for i in range(len(pat['names']))])
    offs = np.array(arrays.offsets)
    out = dict(F=arrays.triangles, E_st=arrays.stitches, flat=arrays.flat, offs=offs)
    if 'stitch_off' in pat and len(pat['stitch_off']):
        so = pat['stitch_off']
        out['E_st_off'] = np.stack([offs[so[:, 0]] + so[:, 1], offs[so[:, 2]] + so[:, 3]], 1)
    return out


def _stop():
    """The kept plan process ends when its stdin closes; killed if it does not within a moment."""
    p = _STATE.get('process')
    _STATE['process'] = None
    if p is not None and p.poll() is None:
        try:
            p.stdin.close()
            p.wait(timeout=0.5)
        except Exception:                           # noqa: BLE001
            try:
                p.kill()
            except OSError:
                pass


def _send(values, request):
    """One request line to the kept plan process, started on first use (on this thread: starting a process from
    the interpreter's drive took 1-5.5 s at times, REVIEW_fable_plan_ahead)."""
    import json
    line = (json.dumps(request) + '\n').encode('utf-8')
    for _attempt in range(2):
        p = _ensure(values)
        try:
            p.stdin.write(line)
            p.stdin.flush()
            return True
        except OSError:
            with _LOCK:
                if _STATE.get('process') is p:
                    _STATE['process'] = None
    return False


def _ensure(values):
    """The kept plan process, started now if there is none running (one starter at a time: threads only, the main
    thread never waits on this lock)."""
    from . import dress as DR
    python, env, _folder = values
    with _START:
        with _LOCK:
            p = _STATE.get('process')
        if p is None or p.poll() is not None:
            from .solver.runtime_guard import before_launch
            before_launch(env)
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'solver', 'native_three_ahead.py')
            DR._trace('plan_ahead_launch')
            p = subprocess.Popen([python, script, '--serve'], env=env, stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            DR._trace('plan_ahead_launched')
            with _LOCK:
                _STATE['process'] = p
    return p


def warm(context):
    """Start the kept plan process ahead of the first edit (when a run stops): it takes a while to import the
    solver's modules (13.8 s from a USB drive), and an edit's plan needs it within about 2 s."""
    if not enabled():
        return
    try:
        values = _launch_values(context)
    except Exception:                               # noqa: BLE001
        return
    if values is not None:
        threading.Thread(target=lambda: _quiet(_ensure, values), name='AC9 plan ahead warm', daemon=True).start()


def _quiet(f, *args):
    try:
        f(*args)
    except Exception:                               # noqa: BLE001 -- optional
        pass


def _launch_values(context):
    """(python, environment, folder): read on the main thread once per preference set and kept (the lookup touches
    the interpreter's drive, and a press stalled 1.15 s here once, Fable REVIEW_fable_plan_ahead must 1)."""
    from . import dress as DR
    from . import job_archive as JA
    prefs = DR.addon_prefs(context)
    key = (getattr(prefs, 'newton_python', '') if prefs else '', getattr(prefs, 'simulation_work_dir', '') if prefs else '',
           os.environ.get('AC9_CLOTH_SIM_PYTHON', ''))
    kept = _STATE.get('launch')
    if kept is not None and kept[0] == key:
        return kept[1]
    python = DR.newton_python(context)
    if python is None:
        return None
    env = DR.solver_process_env(python, {})         # the press's worker's environment: the same plan store
    env['CUDA_VISIBLE_DEVICES'] = '-1'
    values = (python, env, os.path.join(JA.worker_temp(context), 'ac9_plan_ahead'))
    _STATE['launch'] = (key, values)
    return values


def start(context, pat, tris, last_job):
    """Start the edited pattern's plan: the main thread only reads values; the structure, its file and the process
    are made on a thread (quiet: an optional head start)."""
    if not enabled() or not last_job:
        return None
    from . import dress as DR
    DR._trace('plan_ahead_enter')
    values = _launch_values(context)
    if values is None:
        return None
    try:
        from .draft_tool import _simulated_root
        last_job = _simulated_root(last_job) or last_job   # an edit carried without a run: the run it came from
    except Exception:                               # noqa: BLE001
        pass
    with _LOCK:
        _STATE['gen'] += 1
        gen = _STATE['gen']
    threading.Thread(target=_run, args=(gen, values, pat, tris, str(last_job)), name='AC9 plan ahead',
                     daemon=True).start()
    return gen


def _run(gen, values, pat, tris, last_job):
    from . import dress as DR
    python, env, folder = values
    try:
        s = _structure(pat, tris)
        h = hashlib.sha256()
        for k in ('F', 'E_st', 'E_st_off'):
            if k in s:
                h.update(k.encode())
                h.update(np.ascontiguousarray(s[k], np.int64).tobytes())
        h.update(str(len(s['flat'])).encode())
        digest = h.hexdigest()[:20]
        if gen != _STATE['gen'] or digest == _STATE.get('digest'):
            return                                  # a newer edit, or this structure's plan made / being made
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f'{digest}.npz')
        out = os.path.join(folder, f'{digest}.json')
        np.savez(path, **s)
        DR._trace('plan_ahead_written', digest=digest)
        if gen != _STATE['gen']:
            return
        _send(values, [path, last_job, out])
        DR._trace('plan_ahead_start', digest=digest)
        with _LOCK:
            _STATE.update(digest=digest, out=out, started=time.monotonic())
        files = sorted((os.path.join(folder, f) for f in os.listdir(folder)), key=os.path.getmtime)
        for f in files[:-2 * KEEP]:                 # the older structures: only the last few are kept
            os.remove(f)
    except Exception:                               # noqa: BLE001 -- optional: the press makes its own plan
        pass


def unregister():
    with _LOCK:
        _STATE['gen'] += 1
        _stop()
