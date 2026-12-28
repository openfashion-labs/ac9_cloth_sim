# SPDX-License-Identifier: GPL-3.0-or-later
"""The Native 3 batch plan of a garment, made from its structure alone before the press needs it.

python native_three_ahead.py <structure.npz> <last job folder> <out.json>
python native_three_ahead.py --serve   (one kept process: a JSON line [structure, last job, out] per edit on stdin)

After a pattern edit the press's fresh build spent about 1.1 s of its 2.6-2.9 s making the three-batch plan
(native_three_automatic.AutomaticThreeBatchPlan), which reads only the model's indices: the triangles, the stitches
(E_st, then E_st_off), the cloth's hinges and the seam hinge rows (hstar_rows on, every candidate). Those follow from
the mesh and the seams, not from the 3D shape, so the plan is made here as soon as the edited pattern is meshed and
triangulated, with the same functions (input_key, ColoringPlan, model_stencils, find_three) on a holder of the same
index arrays, and saved where the press's build reads its plans (native_three_cache). The press's build is not
changed: it reads the plan, checks it against its own every row as it does any kept plan, and makes its own if
that does not hold. A plan made here that is wrong is a miss, never a wrong answer.

The gate in place of copying the press's settings: the same functions on the last result folder must give the key
and the seam hinge row count its run logged (a garment whose structure is not its mesh and seams alone -- folds held
as one sheet, a partial run, welds, pins, anchors -- fails here and nothing is made). The seam hinge rows are listed
as newton_vbd lists them with hstar_rows on (its candidates, before the start shape switches some on): the one
listing written a third time (newton_vbd, resident_runner._hstar_structure); a difference makes a miss.
Design: experiments claude_start_resume_2026-12-20 DESIGN_fable_plan_ahead.md (the key and plan of a real garment's
fresh run made again from its scene.idx alone: the same key, the same membership, 2026-12-21)."""
import json
import os
import sys
import time

os.environ.setdefault('CUDA_VISIBLE_DEVICES', '-1')        # indices only: no GPU memory taken from the running Live
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


class _Arr:
    def __init__(self, a):
        self.a = a

    def numpy(self):
        return self.a

    @property
    def size(self):
        return self.a.size


class StructureModel:
    """The model's index arrays, as AutomaticThreeBatchPlan reads them (Native 3: every point independent)."""
    def __init__(self, n, tri, edge, spring):
        import numpy as np
        self.particle_count = int(n)
        self.tri_count, self.edge_count, self.spring_count, self.tet_count = len(tri), len(edge), len(spring), 0
        self.tri_indices, self.edge_indices = _Arr(tri), _Arr(edge)
        self.spring_indices = _Arr(spring.reshape(-1))
        self.tet_indices = None
        self.particle_colors = None
        self.particle_color_groups = [_Arr(np.arange(n, dtype=np.int32))]


def hstar_rows(HM, F, E):
    """Every seam hinge row (oA, oB, k, l) in newton_vbd's order, hstar_rows on (all candidates)."""
    import numpy as np
    bnd = HM.boundary_edges(F)
    partner = {}
    for a_, b_ in E:
        partner.setdefault(int(a_), []).append(int(b_))
        partner.setdefault(int(b_), []).append(int(a_))
    bnd_at = {}
    for x_, y_, o_ in bnd.values():
        bnd_at.setdefault(x_, []).append((y_, o_))
        bnd_at.setdefault(y_, []).append((x_, o_))
    seen, rows = set(), []

    def add(k3, oA, oB, k, l):
        if k3 not in seen and len({oA, oB, k, l}) == 4:
            seen.add(k3)
            rows.append((oA, oB, k, l))
    for k, l, oA in bnd.values():
        for bk in partner.get(k, []):
            for bl in partner.get(l, []):
                if frozenset((bk, bl)) in bnd:
                    oB = bnd[frozenset((bk, bl))][2]
                    add((frozenset((k, l)), bk, oB), oA, oB, k, l)
                else:
                    for _y, oB2 in sorted(bnd_at.get(bk, [])):
                        add((frozenset((k, l)), bk, oB2), oA, oB2, k, l)
    return np.asarray(rows, np.int32).reshape(-1, 4)


def structure_model(z):
    """(model, hinge row count) of a structure: a scene.idx.npz or the structure file (the same names)."""
    import numpy as np
    import native_mesh_prepare as HM
    F = np.asarray(z['F'], np.int32)
    E = np.asarray(z['E_st'], np.int32).reshape(-1, 2)
    off = np.asarray(z['E_st_off'], np.int32).reshape(-1, 2) if 'E_st_off' in z.files else np.zeros((0, 2), np.int32)
    n = len(z['flat'])
    hs = hstar_rows(HM, F, E)
    spring = np.concatenate([E, off]) if len(off) else E
    return StructureModel(n, F, np.concatenate([HM.cloth_edges(F), hs]), spring), len(hs)


_GATES = {}


def gate_kept(last_job):
    """gate(), once per last result (it opens the result folder: a sweep of old runs would meet it each edit)."""
    if last_job not in _GATES:
        if len(_GATES) > 32:
            _GATES.clear()
        _GATES[last_job] = gate(last_job)
    return _GATES[last_job]


class Superseded(Exception):
    pass


def gate(last_job):
    """None when the last result's logged key and seam hinge rows come out of its structure alone, else why not."""
    import numpy as np
    import native_three_cache as cache
    try:
        log = json.load(open(os.path.join(last_job, 's1', 'run_log.json'), encoding='utf-8'))
        cfg = json.load(open(os.path.join(last_job, 's1', 'config.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return 'no run log'
    if not cfg.get('native_three') or not cfg.get('hstar_rows'):
        return 'not Native 3 with hinge rows'
    nt = log.get('native_three') or {}
    key_logged = (nt.get('cache') or {}).get('key')
    rows_logged = (log.get('seam_bend') or {}).get('hstar_rows')
    if not key_logged or rows_logged is None:
        return 'no key logged'
    with np.load(os.path.join(last_job, 'scene.idx.npz')) as z:
        m, n_rows = structure_model(z)
    if n_rows != rows_logged:
        return f'hinge rows {n_rows} != {rows_logged}'
    if cache.input_key(m, None) != key_logged:
        return 'key differs'
    return None


def main(structure, last_job, out, newer=lambda: False):
    """Make one structure's plan; newer() says a later edit came in (stops between the stages)."""
    import numpy as np
    t0 = time.perf_counter()
    res = dict(structure=structure)
    try:
        import native_three_cache as cache
        from native_experimental_coloring import ColoringPlan
        from native_stencil_arrays import model_stencils
        from native_three_automatic import find_three
        import native_coloring_neighbors  # noqa: F401 -- imported late inside ColoringPlan: the drive read up front
        res['import_s'] = round(time.perf_counter() - t0, 3)
        if not cache.enabled():
            res['skip'] = 'plan cache off'
            return res
        why = gate_kept(last_job)
        res['gate_s'] = round(time.perf_counter() - t0, 3)
        if why:
            res['skip'] = why
            return res
        t = time.perf_counter()
        with np.load(structure) as z:
            m, n_rows = structure_model(z)
        res['rows_s'] = round(time.perf_counter() - t, 3)
        if newer():
            raise Superseded
        t = time.perf_counter()
        key = cache.input_key(m, None)
        res['key_s'] = round(time.perf_counter() - t, 3)
        res.update(key=key, hstar_rows=n_rows, points=m.particle_count)
        if cache.load(key, m.particle_count) is not None:
            res['status'] = 'kept'
            return res
        t = time.perf_counter()
        proper = ColoringPlan(m, None, array_neighbors=True, reduce_steps=2000, compact_budget=2000,
                              compact_stop_at_budget=True)
        res['proper_s'] = round(time.perf_counter() - t, 3)
        if newer():
            raise Superseded
        t = time.perf_counter()
        stencils, _ = model_stencils(m, None, proper.colors >= 0, unique=True)
        res['stencils_s'] = round(time.perf_counter() - t, 3)
        if newer():
            raise Superseded
        t = time.perf_counter()
        colors, search = find_three(stencils, proper.colors)
        res['search_s'] = round(time.perf_counter() - t, 3)
        if colors is None:
            res['status'] = 'no partition'
            return res
        t = time.perf_counter()
        res.update(status='made', saved=bool(cache.save(key, colors)), save_s=None,
                   membership_sha256=search.get('membership_sha256'))
        res['save_s'] = round(time.perf_counter() - t, 3)
    except Superseded:
        res['status'] = 'superseded'
    except Exception as exc:                               # noqa: BLE001 -- the press makes its own plan
        res['error'] = repr(exc)[:400]
    finally:
        res['s'] = round(time.perf_counter() - t0, 3)
        tmp = out + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(res, fh)
        os.replace(tmp, out)
        _mark('plan_ahead_done', **{k: v for k, v in res.items() if k != 'structure'})   # the recording's log
    return res


def _mark(event, **fields):
    try:
        import lifecycle_trace
        lifecycle_trace.mark(event, **fields)
    except Exception:                                      # noqa: BLE001
        pass


def _warm_up():
    """One plan of a small made-up garment, not kept: the first real plan took 5.6 s, the next ones 1.1-1.2 s (the
    code paths' first run)."""
    import numpy as np
    import native_three_cache as cache
    from native_experimental_coloring import ColoringPlan
    from native_stencil_arrays import model_stencils
    from native_three_automatic import find_three
    n = 6
    tris = []
    for base in (0, n * n):
        for r in range(n - 1):
            for c in range(n - 1):
                a = base + r * n + c
                tris += [[a, a + 1, a + n], [a + 1, a + n + 1, a + n]]
    z = dict(F=np.array(tris, np.int32), E_st=np.array([[r * n + n - 1, n * n + r * n] for r in range(n)], np.int32),
             flat=np.zeros((2 * n * n, 2)))
    m, _ = structure_model(_Dict(z))
    cache.input_key(m, None)
    proper = ColoringPlan(m, None, array_neighbors=True, reduce_steps=2000, compact_budget=2000,
                          compact_stop_at_budget=True)
    stencils, _ = model_stencils(m, None, proper.colors >= 0, unique=True)
    find_three(stencils, proper.colors)


class _Dict(dict):
    @property
    def files(self):
        return list(self)


def serve():
    """The kept process: the latest request only (an older one waiting is dropped, one being made stops at its next
    stage); ends when stdin closes (the add-on unregistered or Blender quit)."""
    import threading
    cond = threading.Condition()
    box = dict(job=None, closed=False, seq=0)

    def read():
        while True:
            line = sys.stdin.buffer.readline()         # a line as soon as it is written (iterating sys.stdin held
            if not line:                               # the first one back until more came, 2026-12-21)
                break
            try:
                job = json.loads(line.decode('utf-8'))
            except ValueError:
                continue
            with cond:
                if box['job'] is not None:
                    _mark('plan_ahead_dropped')
                box['job'] = job
                box['seq'] += 1
                cond.notify()
        with cond:
            box['closed'] = True
            cond.notify()
    # the modules first, then the reader: the reader waits in stdin's readline holding its lock, and an import that
    # looks at sys.stdin waited behind it until a line came (the process was ready only at the first edit's line)
    import native_three_cache, native_experimental_coloring, native_stencil_arrays  # noqa: F401,E401 -- up front
    import native_three_automatic, native_coloring_neighbors  # noqa: F401,E401
    import lifecycle_trace  # noqa: F401
    try:
        _warm_up()
    except Exception:                                      # noqa: BLE001 -- only a warm-up
        pass
    _mark('plan_ahead_serve_ready')
    threading.Thread(target=read, daemon=True).start()
    while True:
        with cond:
            while box['job'] is None and not box['closed']:
                cond.wait()
            if box['job'] is None:
                return
            job, seq, box['job'] = box['job'], box['seq'], None
        main(*job[:3], newer=lambda seq=seq: box['seq'] != seq)


if __name__ == '__main__':
    # a windowless process: Windows may run it on the efficiency cores, about 1.9 times slower for this plan. The same
    # opt-out the solver processes take (process_tree.join_owned_job)
    try:
        import process_tree
        process_tree.prefer_fast_cores()
    except Exception:                               # noqa: BLE001 -- the plan is the same on any core
        pass
    if sys.argv[1:2] == ['--serve']:
        serve()
    else:
        main(*sys.argv[1:4])
