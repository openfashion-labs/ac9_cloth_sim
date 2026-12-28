# SPDX-License-Identifier: GPL-3.0-or-later
"""Resident Live (DECISIONS cloth-sim-hstar-resident-2026-11-16; part of Preferences > Fast Simulation Start):
the session worker runs newton_vbd.py statement by statement and keeps the last job's model. The next job of the same
structure (same mesh, seams, body and settings; another start shape or other fabric numbers) is begun on it instead of
built again (T-shirt 6 mm, GUI: press after a piece move 3.4 -> 1.5 s to the first drawn frame).

begin(job) on the kept run (measured: RESULT_other_breakdown sections 9 and 13-15):
  1. module values of this solver folder back to the kept run's (after its setup);
  2. statements before the builder again, as written (the start shape, the log, the runtime for live.npy);
  3. the builder segment is not run: its plain values are the kept run's, except the H* switches worked out again;
  4. the model's arrays back to the kept run's finalize, the ones the start shape and the fabric numbers decide from
     finalize_values(); the coloring (particle_color*) is left as it is (Native 3 replaced it after finalize);
  5. the solver's / pipeline's arrays back to the snapshot taken after their statements, the solver's dict as built;
  6. every statement after finalize again, except the heavy ones (solver, pipeline, Native 3 block): in their place
     the names, solver attributes and log entries they set are put back.
Built as today and not kept: another structure, folds or a drape's rest angles (no H* rows), a layer above 0 (no
Native 3), the shapes in NOT_KEPT. A begin that fails builds the same job fresh; a cancel or an exit drops the kept
model and is passed on.
"""
import ast, copy, hashlib, itertools, json, os, sys, time
import numpy as np

VALUE_KEYS = {'edge_ke', 'edge_kd', 'density', 'tri_ke', 'tri_ka', 'tri_kd'}      # finalize_values reads them
# where this job reads and writes its own files: a new place every job, never the model
PATH_KEYS = {'grab_file', 'params_file', 'native_runtime_dir', 'native_runtime_token', 'checkpoint_in', 'checkpoint_out'}
# the same, but whether the file is given at all changes what the model builds (newton_vbd: pin_move_file makes the
# pin walk); only that stays in the key. Their places were left in it, so every press after the first built the
# model again (a 49k-point garment: 2.7-2.9 s instead of a begin)
PRESENCE_KEYS = {'pin_move_file', 'pin_state_file'}
SHAPE_ARRAYS = ('particle_q', 'particle_mass', 'particle_inv_mass', 'tri_poses', 'tri_areas', 'edge_rest_angle',
                'edge_rest_length', 'edge_bending_properties', 'spring_rest_length')
HEAVY = ('solver = newton.solvers.SolverVBD(', 'pipe = newton.CollisionPipeline(',
         'if NATIVE_THREE:' + chr(10) + '    if not solver.device.is_cuda')     # the Native 3 block, not the checkpoint branch
FILTER_OUTPUTS = ('tri_of', 'ring', 'R', 'R_int', 'vfilter', 'GATE_ROWS', 'efilter', 'SEAM_TRI')
# 1-D (review 2026-11-16): shapes a begin was never checked on -> not kept (built as today)
NOT_KEPT = (('BOUND_COUPLING', lambda g: bool(g.get('BOUND_COUPLING')), 'one layer (bound coupling)'),
            ('WELD', lambda g: g.get('WELD') is not None, 'weld'),
            ('anchor_ke', lambda g: bool(g['cfg'].get('anchor_ke')), 'particles outside the cloth (anchor)'),
            ('seam_paths', lambda g: bool(g['cfg'].get('seam_paths')), 'particles outside the cloth (Pull Round)'),
            ('sym_color', lambda g: bool(g['cfg'].get('sym_color') and g['cfg'].get('mirror_map')), 'mirror coloring'),
            ('pins', lambda g: bool(g['cfg'].get('pins')), 'particles outside the cloth (pins)'),
            ('ghost_pieces', lambda g: bool(g['cfg'].get('ghost_pieces')), 'two worlds (ghost pieces)'),
            # fold options that read the start shape to set their hinges (test switches): the start shape is not in the key
            ('fold_shape', lambda g: any(g['cfg'].get(k) for k in ('fold_ramp', 'fold_turn', 'fold_profile', 'iron', 'fold_from_drape')),
             'a fold option that reads the start shape'))


try:from .file_memo import kept as _kept
except ImportError:from file_memo import kept as _kept


def _digest(path, skip=()):
    return _kept(('digest', tuple(skip)), path, lambda p: _digest_made(p, skip))


def _digest_made(path, skip=()):
    z = np.load(path); h = hashlib.sha256()
    for k in sorted(z.files):
        if k in skip: continue
        a = z[k]; h.update(k.encode()); h.update(str(a.dtype).encode()); h.update(str(a.shape).encode()); h.update(a.tobytes())
    return h.hexdigest()


def structure_key(idx, avatar, cfg):
    try:from .prepared_live import literal_config_field
    except ImportError:from prepared_live import literal_config_field
    c = {k: v for k, v in cfg.items() if k not in PATH_KEYS and k not in VALUE_KEYS}
    for k in PRESENCE_KEYS & set(c):
        c[k] = bool(c[k])
    c.pop('live_keep', None)            # which frames frames.npy keeps: the output only, never the model
    for k, v in list(c.items()):          # a file the job folder holds (pattern.npz): its contents, not where it is
        if isinstance(v, str) and not literal_config_field((k,)) and len(v) < 1024 and os.path.isfile(v):
            c[k] = 'file:' + (_digest(v) if v.endswith('.npz') else _kept('sha', v, _sha_file))
    sb = dict(c.get('seam_bend') or {}); sb.pop('ke', None); c['seam_bend'] = sb
    # a fabric's numbers act after finalize (newton_vbd 'fabric_pieces' / 'mi' blocks, re-run by begin); only which
    # pieces have their own fabric and which fields are set stay in the key (2026-11-16 night, GUI fabric change)
    if c.get('fabric_pieces'): c['fabric_pieces'] = {n: sorted(f) for n, f in c['fabric_pieces'].items()}
    if c.get('mi'): c['mi'] = {k: (bool(v) if k == 'D' else v) for k, v in c['mi'].items()}
    return json.dumps(dict(idx=_digest(idx, ('Xinit', 'Xclo')), avatar=_digest(avatar), cfg=c), sort_keys=True, default=str)


def _values(cfg):
    """The settings the structure key leaves out or keeps only by name (fabric numbers): a continue needs them equal."""
    return json.dumps(dict({k: cfg.get(k) for k in sorted(VALUE_KEYS)}, fabric_pieces=cfg.get('fabric_pieces'),
                           mi=cfg.get('mi'), seam_bend=cfg.get('seam_bend')), sort_keys=True, default=str)


# A "ready" build (experiments/claude_start_resume_2026-12-20 DESIGN_ready_build.md, Fable REVIEW_fable_ready_build.md):
# the build runs every statement up to the loop's last few (i_loop_tail) on its own inputs and waits there. A press
# whose every input is the build's (the idx and avatar files whole, the settings but where the job's files go) starts
# from that state as a continue does from a Stop, at frame 0: only where the outputs go and the job's own entries
# change. Anything else is begun as before.
READY_RUNTIME_KEYS = {'native_runtime_dir', 'native_runtime_token'}     # a build never has them; a press's are its own


def _rmark(event):
    try:
        import lifecycle_trace
        lifecycle_trace.mark(event)
    except Exception:
        pass


def _file_value(k, v):
    try:from .prepared_live import literal_config_field
    except ImportError:from prepared_live import literal_config_field
    if isinstance(v, str) and not literal_config_field((k,)) and len(v) < 1024 and os.path.isfile(v):
        if v.endswith('.npz'):
            return 'file:' + _digest(v)
        return 'file:' + _kept('sha', v, _sha_file)
    return v


def _sha_file(path):
    with open(path, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def ready_inputs(idx, avatar, cfg):
    """Every input a ready state was made from, as parts to compare: the idx and avatar files whole, the settings
    whole but the places of the job's own files (PATH_KEYS, PRESENCE_KEYS: whether they are given), a file a setting
    names by its contents."""
    c = {}
    for k, v in cfg.items():
        if k in READY_RUNTIME_KEYS:
            continue
        if k in PATH_KEYS or k in PRESENCE_KEYS:
            c['given:' + k] = bool(v)
            continue
        c[k] = _file_value(k, v)
    return dict(idx=_digests(idx), avatar=_digests(avatar), cfg=json.loads(json.dumps(c, sort_keys=True, default=str)))


def _digests(path):
    """Each array of an npz by name: which one differs is said, not only that the file does."""
    return _kept('digests', path, _digests_made)


def _digests_made(path):
    out = {}
    with np.load(path) as z:
        for k in sorted(z.files):
            a = z[k]; h = hashlib.sha256(); h.update(str(a.dtype).encode()); h.update(str(a.shape).encode()); h.update(a.tobytes())
            out[k] = h.hexdigest()
    return out


def ready_differs(a, b):
    """The parts of two ready_inputs that differ (idx, avatar, cfg:<key>)."""
    out = [f'{k}:{n}' for k in ('idx', 'avatar') for n in sorted(set(a[k]) | set(b[k])) if a[k].get(n) != b[k].get(n)]
    out += ['cfg:' + k for k in sorted(set(a['cfg']) | set(b['cfg'])) if a['cfg'].get(k) != b['cfg'].get(k)]
    return out


_LEAF_TYPES = (int, float, bool, type(None), bytes)

# newton_vbd's seam and contact tables: vertex, edge and triangle numbers only (sets, tuples and lists of ints), never a
# string. Most of the ready walk's visits went to them (0.17 s on a 49k-point garment); the walk leaves them out.
# AC9_VERIFY_READY_WALK=1 walks them too and fails if one ever holds the folder.
READY_WALK_SKIP = frozenset(('GATE_ROWS', 'SEAM_TRI', 'vfilter', 'efilter', 'tri_of', 'ring', 'bnd', 'partner',
                             'HSTAR_IDX'))


def _strings_with(obj, needle, path='', depth=0, seen=None, found=None, limit=20):
    """The places (dotted names) under obj whose string holds needle: plain containers and plain objects' attributes.
    Exactly _strings_with_ref's answer (the same places in the same order): a container's plain values (str, int,
    float, bool, None, bytes, arrays) are looked at in its own loop instead of one call each, and a long list is not
    copied whole to read its first 2000 (0.36 s of every ready build on a 49k-point garment went to those calls).
    AC9_VERIFY_READY_WALK=1 works it out the old way too and fails on any difference."""
    found = [] if found is None else found; seen = set() if seen is None else seen
    if os.environ.get('AC9_VERIFY_READY_WALK') == '1' and depth == 0:
        got = _strings_with_fast(obj, needle, path, depth, seen, found, limit)
        want = _strings_with_ref(obj, needle, path, depth, set(), [], limit)
        if got != want:
            raise AssertionError('the ready walk differs from the reference: %r' % (sorted(set(got) ^ set(want))[:5],))
        return got
    if os.environ.get('AC9_READY_WALK_TYPES') and depth == 0:
        global _WALK_TYPES
        _WALK_TYPES = {}
        try:
            return _strings_with_fast(obj, needle, path, depth, seen, found, limit)
        finally:
            with open(os.environ['AC9_READY_WALK_TYPES'], 'a', encoding='utf8') as fh:
                fh.write(json.dumps(sorted(_WALK_TYPES.items(), key=lambda kv: -kv[1])[:40]) + '\n')
            _WALK_TYPES = None
    return _strings_with_fast(obj, needle, path, depth, seen, found, limit)


_WALK_TYPES = None       # development (AC9_READY_WALK_TYPES=<file>): which types the walk visits, how often


def _strings_with_fast(obj, needle, path, depth, seen, found, limit):
    if _WALK_TYPES is not None:
        k = type(obj).__module__ + '.' + type(obj).__qualname__ + ' d%d' % depth
        _WALK_TYPES[k] = _WALK_TYPES.get(k, 0) + 1
    if depth > 4 or id(obj) in seen or len(found) > limit:
        return found
    if isinstance(obj, str):
        if needle in os.path.normcase(obj): found.append(path)
        return found
    if isinstance(obj, (int, float, bool, type(None), bytes, np.ndarray)) or callable(obj) or type(obj).__module__ in ('builtins',) and not isinstance(obj, (dict, list, tuple, set)):
        return found
    seen.add(id(obj))
    if isinstance(obj, dict):
        items = ((f'{path}.{k}' if path else str(k), v) for k, v in list(obj.items()))
    elif isinstance(obj, (list, tuple, set)):
        items = ((f'{path}[{i}]', v) for i, v in enumerate(itertools.islice(obj, 2000)))
    elif hasattr(obj, '__dict__') and not isinstance(obj, type) and type(obj).__name__ != 'module':
        items = ((f'{path}.{k}', v) for k, v in list(vars(obj).items()))
    else:
        return found
    child = depth + 1
    if child > 4:
        return found                      # every child call would return at once (depth > 4)
    if isinstance(obj, (list, tuple, set)):
        # the names are only made for the values that need them (a list of 2000 numbers makes none)
        for i, v in enumerate(itertools.islice(obj, 2000)):
            if isinstance(v, _LEAF_TYPES) or isinstance(v, np.ndarray):
                continue
            if isinstance(v, str):
                if len(found) <= limit and needle in os.path.normcase(v): found.append(f'{path}[{i}]')
                continue
            _strings_with_fast(v, needle, f'{path}[{i}]', child, seen, found, limit)
        return found
    for name, v in items:
        if isinstance(v, _LEAF_TYPES) or isinstance(v, np.ndarray):
            continue
        if isinstance(v, str):
            if len(found) <= limit and needle in os.path.normcase(v): found.append(name)
            continue
        _strings_with_fast(v, needle, name, child, seen, found, limit)
    return found


def _strings_with_ref(obj, needle, path='', depth=0, seen=None, found=None, limit=20):
    """The places (dotted names) under obj whose string holds needle: plain containers and plain objects' attributes."""
    found = [] if found is None else found; seen = set() if seen is None else seen
    if depth > 4 or id(obj) in seen or len(found) > limit:
        return found
    if isinstance(obj, str):
        if needle in os.path.normcase(obj): found.append(path)
        return found
    if isinstance(obj, (int, float, bool, type(None), bytes, np.ndarray)) or callable(obj) or type(obj).__module__ in ('builtins',) and not isinstance(obj, (dict, list, tuple, set)):
        return found
    seen.add(id(obj))
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            _strings_with_ref(v, needle, f'{path}.{k}' if path else str(k), depth + 1, seen, found, limit)
    elif isinstance(obj, (list, tuple, set)):
        for i, v in enumerate(list(obj)[:2000]):
            _strings_with_ref(v, needle, f'{path}[{i}]', depth + 1, seen, found, limit)
    elif hasattr(obj, '__dict__') and not isinstance(obj, type) and type(obj).__name__ != 'module':
        for k, v in list(vars(obj).items()):
            _strings_with_ref(v, needle, f'{path}.{k}', depth + 1, seen, found, limit)
    return found


def ready_holders(g, needle):
    """The places in a run's globals whose strings hold needle, READY_WALK_SKIP left out; with AC9_VERIFY_READY_WALK=1
    the whole walk too, failing if a skipped root holds needle."""
    held = _strings_with({k: v for k, v in g.items() if not k.startswith('__') and k not in READY_WALK_SKIP},
                         needle, limit=100000)
    if os.environ.get('AC9_VERIFY_READY_WALK') == '1':
        whole = _strings_with_ref({k: v for k, v in g.items() if not k.startswith('__')}, needle, limit=100000)
        if sorted(whole) != sorted(held):
            raise AssertionError('a skipped root holds the folder: %r' % (sorted(set(whole) ^ set(held))[:5],))
    return held


CONTINUE_TOL_M = 1e-6     # the start shape against the kept run's last shape (float32 round trips only; live_resume's 0.001 mm)


class Resident:
    def __init__(self, path, source):
        import warp as wp
        self.wp = wp; self.path = str(path); self.source = os.path.abspath(str(source))
        tree = ast.parse(open(self.path, encoding='utf8').read())
        self.loop_i = next(i for i, n in enumerate(tree.body) if isinstance(n, ast.For) and isinstance(n.target, ast.Name)
                           and n.target.id == 'f' and 'frames' in ast.unparse(n.iter))
        body = tree.body; self.heads = [ast.unparse(x) for x in body[:self.loop_i]]
        self.codes = [compile(ast.Module(body=[s], type_ignores=[]), self.path, 'exec') for s in body]
        h = self.heads
        self.i_builder = next(i for i, x in enumerate(h) if x.startswith('builder = newton.ModelBuilder('))
        self.i_final = next(i for i, x in enumerate(h) if x == 'model = builder.finalize()')
        self.i_heavy = {i for i, x in enumerate(h) if x.startswith(HEAVY) and i > self.i_final}
        self.i_filters = h.index('tri_of = None')
        self.i_filters_end = next(i for i in range(self.i_filters, len(h)) if h[i].startswith("if cfg.get('layer_order'):"))
        self.used_after = {n.id for s in body[self.i_final + 1:] for n in ast.walk(s) if isinstance(n, ast.Name)}
        # the last statements before the loop (the frame lists, the loop clock, the job's 'loop' phase): a continue
        # runs them again as written
        self.i_loop_tail = next(i for i in range(self.i_final, self.loop_i) if h[i] == "log['grab'] = []")
        self.g = None; self.key = None; self.last = None; self.runtime = None; self.stopped = None; self.ready = None

    # ------------------------------------------------------------------ helpers
    def _arrays(self, obj, prefix, depth=0, out_=None, seen=None):
        wp = self.wp; out_ = {} if out_ is None else out_; seen = set() if seen is None else seen
        if id(obj) in seen or depth > 4: return out_
        seen.add(id(obj))
        if isinstance(obj, wp.array): out_[prefix] = obj; return out_
        if isinstance(obj, dict): it = [(f'{prefix}[{k!r}]', v) for k, v in obj.items()]
        elif isinstance(obj, list): it = [(f'{prefix}[{i}]', v) for i, v in enumerate(obj)]
        elif hasattr(obj, '__dict__') and type(obj).__module__.split('.')[0] in ('newton', '__main__', 'bound_constraints', 'native_experimental_sparse_contacts'):
            try: it = [(f'{prefix}.{a}', v) for a, v in vars(obj).items()]
            except TypeError: it = []
        else: it = []
        for p, v in it: self._arrays(v, p, depth + 1, out_, seen)
        return out_

    def _plain_ok(self, v):
        wp = self.wp
        return not (callable(v) or isinstance(v, type) or type(v).__name__ == 'module' or isinstance(v, wp.array)
                    or type(v).__module__.split('.')[0] in ('warp', 'newton'))

    def _model_arrays(self, model):
        a = {k: v.numpy().copy() for k, v in vars(model).items() if isinstance(v, self.wp.array)}
        return a

    def _mods(self):
        return [m for n, m in list(sys.modules.items()) if m is not None and n != '__main__' and
                n.rsplit('.',1)[-1] not in ('job_cancel','lifecycle_trace') and
                os.path.abspath(getattr(m, '__file__', '') or '').startswith(self.source)]

    def _hstar_structure(self, g):
        bnd, partner, IDX = g['bnd'], g['partner'], g['HSTAR_IDX']; bnd_at = g['bnd_at']; out_ = []
        for e, (k, l, oA) in bnd.items():
            for bk in partner.get(k, []):
                for bl in partner.get(l, []):
                    key = (frozenset((k, l)), bk)
                    if frozenset((bk, bl)) in bnd:
                        oB = bnd[frozenset((bk, bl))][2]
                        # None: a hinge newton_vbd never made (hinge_ok: not four different points)
                        out_.append(('F', key, IDX.get((frozenset((k, l)), bk, oB)), (oA, oB, k, l)))
                    else:
                        cand = bnd_at.get(bk, [])
                        if not cand: continue
                        rows = [(y_, IDX.get((frozenset((k, l)), bk, oB_)), (oA, oB_, k, l)) for y_, oB_ in cand]
                        out_.append(('N', key, bk, bl, rows))
        return out_

    @staticmethod
    def _hstar_switch(S, X0m, Xc, dih):
        on = {}; seen = set(); added = skipped = dropped = 0
        # Batch the geometric test, retaining the exact scalar predicate at
        # its decision boundary. Row selection and duplicate precedence below
        # stay in their original order.
        hinges = list(dict.fromkeys(tuple(q) for s in S
                      for q in ([s[3]] if s[0] == 'F' and s[2] is not None else
                                [r[2] for r in s[4] if r[1] is not None] if s[0] != 'F' else [])))
        accepted = {}
        if hinges:
            H = np.asarray(hinges, np.int64)
            a, b, k, l = (Xc[H[:, i]] for i in range(4))
            n1 = np.cross(k-a, l-a); n2 = np.cross(l-b, k-b)
            cosine = (n1*n2).sum(1)/(np.linalg.norm(n1,axis=1)*np.linalg.norm(n2,axis=1)+1e-18)
            angles = np.degrees(np.arccos(np.clip(cosine,-1,1)))
            for hinge, angle in zip(hinges, angles):
                if not np.isfinite(angle) or abs(angle-120) <= 1e-7:
                    angle = dih(*hinge, Xc)
                accepted[hinge] = bool(angle <= 120)
        ok_ = lambda q: accepted[tuple(q)]
        for s in S:
            if s[0] == 'F':
                _, key, row, ok = s
                if key not in seen:
                    seen.add(key)
                    if row is None: dropped += 1       # never made (newton_vbd counts it as dropped)
                    elif ok_(ok): on[row] = True; added += 1
                    else: skipped += 1
            else:
                _, key, bk, bl, rows = s
                dist = [np.linalg.norm(X0m[y_] - X0m[bl]) for y_, _, _ in rows]
                j = min(range(len(rows)), key=lambda q: dist[q])
                if key not in seen and not (dist[j] > np.linalg.norm(X0m[bk] - X0m[bl])):
                    seen.add(key)
                    if rows[j][1] is None: dropped += 1  # never made (newton_vbd counts it as dropped)
                    elif ok_(rows[j][2]): on[rows[j][1]] = True; added += 1
                    else: skipped += 1
        return on, seen, added, skipped, dropped

    def _fixed_structure(self, g, model):
        import newton
        from resident_values import builder_identity,verified_warp_lengths
        cfg = g['cfg']
        st = dict(tri=model.tri_indices.numpy().copy(), edges=model.edge_indices.numpy().copy(),
                  springs=model.spring_indices.numpy().reshape(-1, 2).copy(), e0=int(g['_hstar_e0']),
                  n_particles=int(model.particle_count), rest_s=float(g['rest_s']))
        st['hstar'] = self._hstar_structure(g); st['dihedral'] = g['dihedral']
        st['array_values'],st['builder_identity']=builder_identity(newton.ModelBuilder)
        st['warp_lengths_verified']=st['array_values'] and verified_warp_lengths(self.wp)
        return st

    def _finalize_values(self, X0, Xc, st, cfg):
        import newton
        wp = self.wp; X0 = np.asarray(X0)
        if st['n_particles'] != len(X0): raise RuntimeError('particles outside the cloth')
        P32 = X0.astype(np.float32)
        T = st['tri']; nt = len(T)
        E = st['edges']; e0 = st['e0']
        kw = dict(density=cfg.get('density', 0.14), tri_ke=cfg['tri_ke'], tri_ka=cfg['tri_ka'], tri_kd=cfg['tri_kd'])
        if st.get('array_values'):
            from resident_values import geometry_values
            areas,poses,base_angles,base_lengths=geometry_values(P32,T,E[:e0])
            model_areas=areas
            materials=np.tile(np.array([kw['tri_ke'],kw['tri_ka'],kw['tri_kd'],0.,0.]),(nt,1))
        else:
            sc = newton.ModelBuilder(); sc.particle_q = P32.astype(np.float64)
            areas = sc.add_triangles(T[:, 0], T[:, 1], T[:, 2], tri_ke=[kw['tri_ke']] * nt, tri_ka=[kw['tri_ka']] * nt,
                                 tri_kd=[kw['tri_kd']] * nt, tri_drag=[0.0] * nt, tri_lift=[0.0] * nt)
            if len(sc.tri_areas) != nt: raise RuntimeError('a degenerate triangle at this start shape')
            sc.add_edges(E[:e0, 0], E[:e0, 1], E[:e0, 2], E[:e0, 3])
            poses=sc.tri_poses;materials=sc.tri_materials;model_areas=sc.tri_areas
            base_angles=np.asarray(sc.edge_rest_angle);base_lengths=np.asarray(sc.edge_rest_length)
        spring_positions=P32 if st.get('array_values') else np.asarray(sc.particle_q,dtype=np.float32)
        m = np.zeros(len(X0))
        np.add.at(m, T.reshape(-1), np.repeat(kw['density'] * np.asarray(areas, dtype=np.float64) / 3.0, 3))
        rest_ang = np.concatenate((base_angles,np.full(len(E)-e0,st['rest_s']))).astype(np.float32)
        rl = base_lengths.tolist()
        # Match Warp's float32 length arithmetic and its addition order. A
        # generic dot/norm can contract/reorder operations and differ by a bit.
        extra=E[e0:]
        if st.get('array_values') and st.get('warp_lengths_verified'):
            dd=P32[extra[:,3]]-P32[extra[:,2]]
            lengths=np.sqrt((dd[:,0]*dd[:,0]+dd[:,1]*dd[:,1])+dd[:,2]*dd[:,2])
            rl.extend(lengths.tolist())
        else:
            for i,j,k,l in extra:rl.append(wp.length(wp.vec3(*P32[l])-wp.vec3(*P32[k])))
        sl = []
        for a, b in st['springs']:
            p = spring_positions[a]; q = spring_positions[b]
            dd = np.subtract(p, q); sl.append(np.sqrt(np.dot(dd, dd)))
        on, seen, added, skipped, dropped = self._hstar_switch(st['hstar'], X0, Xc, st['dihedral'])
        sb = cfg.get('seam_bend') or {}
        bp = np.zeros((len(E), 2)); bp[:e0] = (cfg['edge_ke'], cfg['edge_kd'])
        for r in on: bp[r] = (float(sb.get('ke', cfg['edge_ke'])), cfg['edge_kd'])
        ms = m.astype(np.float32)
        vals = dict(particle_q=P32, particle_mass=ms, particle_inv_mass=np.divide(1.0, ms, out=np.zeros_like(ms), where=ms != 0.0),
                    tri_poses=np.array(poses, dtype=np.float32), tri_areas=np.array(model_areas, dtype=np.float32),
                    edge_rest_angle=rest_ang, edge_rest_length=np.array(rl, dtype=np.float32),
                    edge_bending_properties=bp.astype(np.float32), spring_rest_length=np.array(sl, dtype=np.float32))
        if st.get('tri_uniform'):          # 1-A: the stretch (tri_ke / ka / kd) of this job, not the kept one's
            vals['tri_materials'] = np.array(materials, dtype=np.float32)
        elif tuple(cfg[k] for k in ('tri_ke', 'tri_ka', 'tri_kd')) != st.get('tri_cfg'):
            raise RuntimeError('the stretch changed and the build wrote per-triangle values')
        return vals, dict(seen=seen, added=added, skipped=skipped, dropped=dropped)

    # ------------------------------------------------------------------ the two paths
    def vram(self):
        """GPU memory after the job: device used (all processes) and warp's pool in this process, MB."""
        out = {}
        try:
            d = self.wp.get_device('cuda:0'); out['device_used_mb'] = round((d.total_memory - d.free_memory) / 2**20, 1)
        except Exception as exc: out['device_err'] = repr(exc)[:80]
        try: out['pool_mb'] = round(self.wp.get_mempool_used_mem_current('cuda:0') / 2**20, 1)
        except Exception as exc: out['pool_err'] = repr(exc)[:80]
        return out

    def drop(self):
        # the job's Native runtime outlives the namespace: the worker marks it done on a cancel before frame 1 (1-C)
        if self.g is not None:
            self.runtime = self.g.get('_NATIVE_RUNTIME')
            self._close_inputs(self.g)
            self.g.clear()
        self.g = None; self.key = None; self.snap = None; self.stopped = None; self.ready = None

    @staticmethod
    def _close_inputs(g):
        # Kept arrays do not need the NPZ zip handles after a completed job.
        # Keeping those open also keeps a consumed prepared job's folder locked
        # on Windows. The next begin reloads its own inputs before the builder.
        for value in list(g.values()):
            if isinstance(value, np.lib.npyio.NpzFile):
                value.close()

    def run(self, idx, avatar, cfg, init_globals, mark=lambda *a, **k: None, build_only=False):
        try:
            return self._run(idx,avatar,cfg,init_globals,mark,build_only)
        except BaseException:
            self.drop()
            raise

    def _run(self, idx, avatar, cfg, init_globals, mark=lambda *a, **k: None, build_only=False):
        """-> dict(mode='fresh'|'begin', setup_s, ...). Runs the whole script (setup + loop + writing).

        build_only (REVIEW_fable_edit_time_begin_2026-11-21, step 2): a job sent while the user edits. It builds the
        model up to the loop (the same statements a fresh job runs), keeps it under its key and returns: no frame, no
        result files. The press is an ordinary job; its key decides begin or fresh. A model of the same key is already
        kept -> nothing to do ('kept')."""
        key = None; self.runtime = None
        if os.environ.get('AC9_TEST_RESIDENT_KEEP_MAIN_MODULE') != '1':
            # warp's '__main__' module keeps every kernel the earlier jobs defined, so its hash depended on the history
            # (871d6d6 / e4f8715 / 4103bd2 ...) and each new history paid a ~1 s compile (GUI 11/16 night). A new
            # module per job: the kept kernels still hold the module they were built in
            try:
                from warp._src import context as _wc
                _wc.user_modules.pop('__main__', None)
            except Exception: pass
        try: key = structure_key(idx, avatar, cfg)
        except Exception as exc: self.last = dict(key_error=str(exc))
        _rmark('resident_key_done')
        self.why = None
        if self.g is not None and key is not None and self.key is not None and key != self.key:
            a, b = json.loads(self.key), json.loads(key)
            self.why = [k for k in ('idx', 'avatar') if a[k] != b[k]] + sorted(
                k for k in set(a['cfg']) | set(b['cfg']) if a['cfg'].get(k) != b['cfg'].get(k))
        elif self.g is None: self.why = 'nothing kept' if self.last is None else ('not keepable: ' + str((self.last or {}).get('why_not')))
        if build_only:
            # a build never owns Live output (live_session_worker refuses one with a runtime): a ready state may not
            # hold a runtime or a gate of its own (Fable REVIEW_fable_ready_build must 8)
            assert not (READY_RUNTIME_KEYS & set(cfg)) and '_AC9_PREPARED_GATE' not in init_globals
            ready_on = os.environ.get('AC9_RESIDENT_READY', '1') != '0'
            inputs = None
            if ready_on:
                try: inputs = ready_inputs(idx, avatar, cfg)
                except Exception as exc: inputs = None; self.last = dict(ready_error=repr(exc)[:200])
            same_key = self.g is not None and key is not None and key == self.key
            ready = getattr(self, 'ready', None)
            if same_key and (not ready_on or inputs is None or (ready is not None and ready['inputs'] == inputs)):
                info = dict(mode='kept', setup_s=0.0, keepable=True, why_not=None)
            else:
                self.ready = None
                # ready on: every statement up to the loop's last few (graph, guard, jitter, start check: 0.6 s of a
                # press's begin on a 49k-point garment, 2026-12-20). Off: up to the last heavy one only, as before
                # (2026-11-26: begin runs the later ones again)
                upto = self.i_loop_tail if ready_on else (max(self.i_heavy) + 1 if self.i_heavy else None)
                if same_key and ready_on:
                    try:
                        info = self._begin(init_globals, mark, upto=upto); info['mode'] = 'build_begin'
                    except Exception as exc:
                        self.drop()
                        if type(exc).__name__ == 'CanceledJob':     # a cancel is passed on, as a press's begin does
                            raise
                        err = repr(exc)[:300]
                        info = self._fresh(init_globals, mark, upto=upto); info['mode'] = 'build'; info['begin_error'] = err
                        self.key = key if (key is not None and info.get('keepable')) else None
                else:
                    self.drop(); info = self._fresh(init_globals, mark, upto=upto); info['mode'] = 'build'
                    self.key = key if (key is not None and info.get('keepable')) else None
                self.stopped = None                       # the kept namespace is this build's now, not a stopped run's
                _rmark('build_upto_done')
                if ready_on and self.key is not None and inputs is not None:
                    why = self._not_ready(cfg, init_globals)
                    _rmark('build_not_ready_done')
                    if why is None:
                        with np.load(idx) as z:
                            x0 = np.asarray(z['Xinit'], np.float64)
                        # the files a press would find in its folder before the loop (start_check.json): their bytes
                        # now, the build's folder may be gone at the press (Fable must 3)
                        files = {}
                        for name in ('start_check.json', 'anomaly.json'):
                            f = os.path.join(str(self.g['out']), name)
                            if os.path.isfile(f):
                                with open(f, 'rb') as fh: files[name] = fh.read()
                        _rmark('build_files_done')
                        # the globals that hold the build's preparation folder (a whole walk, 0.37 s on a 49k-point
                        # garment: here, not at the press). The press looks at these again after its own are in
                        out_n = os.path.normcase(os.path.abspath(str(self.g['out'])))
                        held = ready_holders(self.g, os.path.dirname(out_n))
                        roots = sorted({h.split('.')[0].split('[')[0] for h in held})
                        self.ready = dict(inputs=inputs, out=out_n, xinit=x0, files=files, roots=roots)
                        _rmark('build_walk_done')
                    info['not_ready'] = why
            if self.g is not None: self._close_inputs(self.g)
            _rmark('build_inputs_closed')
            info.update(why_fresh=self.why, vram=self.vram(), ready=self.ready is not None)
            _rmark('build_vram_done')
            if self.key is None: self.drop()
            self.last = info
            return info
        why_not_continue = 'nothing kept' if self.g is None else 'another structure'
        ready_rejected = None; info = None
        if getattr(self, 'ready', None) is not None:
            if key is None or key != self.key:
                ready_rejected = 'another structure'
            elif cfg.get('checkpoint_in'):
                ready_rejected = 'checkpoint_in'
            else:
                try:
                    diff = ready_differs(self.ready['inputs'], ready_inputs(idx, avatar, cfg))
                    _rmark('resident_ready_inputs_done')
                    ready_rejected = ('inputs: ' + ', '.join(diff)[:300]) if diff else None
                    if 'idx:Xinit' in diff:
                        with np.load(idx) as z:
                            x1 = np.asarray(z['Xinit'], np.float64)
                        x0 = self.ready['xinit']
                        if x0.shape == x1.shape:
                            e = np.abs(x1 - x0).max(axis=1)
                            ready_rejected += ' (start shape: max %.6g mm, %d of %d points)' % (float(e.max()), int((e > 0).sum()), len(e))
                except Exception as exc:
                    ready_rejected = 'inputs failed: ' + repr(exc)[:200]
            if ready_rejected is None:
                self.ready_why = None
                info = self._ready(idx, avatar, cfg, init_globals, mark)
                if info is not None:
                    why_not_continue = 'ready'
                else:
                    ready_rejected = 'fallback: ' + str(self.ready_why)
            self.ready = None                             # one press only, whatever came of it (must 7)
        if info is not None:
            mode = info.pop('mode')
        elif self.g is not None and key is not None and key == self.key:
            try:
                why_not_continue = self._continue_check(idx, cfg)
            except Exception as exc:
                why_not_continue = 'check failed: ' + repr(exc)[:200]
        if info is not None:
            pass
        elif why_not_continue is None:
            # nothing edited since the kept run's Stop: the same calculation goes on (positions, velocities, contacts)
            info = self._continue(idx, avatar, cfg, init_globals); mode = 'continue'
        elif self.g is not None and key is not None and key == self.key:
            try:
                ff = os.environ.get('AC9_TEST_RESIDENT_FAIL_FILE')       # tests: make this one begin fail
                if ff and os.path.isfile(ff):
                    os.remove(ff); raise RuntimeError('injected begin failure')
                info = self._begin(init_globals, mark); mode = 'begin'
            except BaseException as exc:
                runtime=self.g.get('_NATIVE_RUNTIME') if self.g is not None else None
                claimed=runtime is not None and getattr(runtime,'claimed',False) and not getattr(runtime,'closed',False)
                # 1-C: a cancel (job_cancel.CanceledJob) or an exit is not a failed begin: nothing kept, passed on
                if claimed or type(exc).__name__ == 'CanceledJob' or not isinstance(exc, Exception):
                    self.drop(); raise
                # a failed begin never ends the job: drop what is kept and build this job from scratch
                err = repr(exc)[:300]; self.drop()
                info = self._fresh(init_globals, mark); mode = 'fresh_after_begin_error'; info['begin_error'] = err
                self.key = key if info.get('keepable') else None
        else:
            self.drop(); info = self._fresh(init_globals, mark); mode = 'fresh'
            self.key = key if (key is not None and info.get('keepable')) else None
        g = self.g
        if init_globals.get('_AC9_TEST_FRAMES'): g['frames'] = int(init_globals['_AC9_TEST_FRAMES'])   # headless tests only
        t = time.perf_counter()
        try:
            for c in self.codes[self.loop_i:]: exec(c, g)
        except BaseException:
            self.drop(); raise
        finally:
            self._close_inputs(g)
        info.update(mode=mode, run_s=round(time.perf_counter() - t, 3), why_fresh=self.why, vram=self.vram(),
                    why_not_continue=None if mode == 'continue' else why_not_continue, ready_rejected=ready_rejected)
        # what a later job needs to go on from here: this Live ended at a Stop (no error, the frame it stopped at is
        # the last one), and the values the structure key leaves out (fabric numbers) as they were
        lg = g.get('log') or {}; gc_ = g.get('cfg') or {}
        self.stopped = (dict(values=_values(gc_)) if gc_.get('live') and 'error' not in lg
                        and lg.get('stopped_at') is not None and lg.get('stopped_at') == g.get('f') else None)
        if self.key is None: self.drop()
        self.last = info
        return info

    # ------------------------------------------------------------------ continue (a Stop, nothing edited, Simulate)
    def _current_full(self):
        """The kept run's shape now, full size in metres, as the stage output writes it (live.npy / frames.npy)."""
        g = self.g
        cur = (g['X_full'] / 1000.0).astype(np.float32)
        cur[g['sel']] = g['s0'].particle_q.numpy()[:g['N_G']]
        if g.get('BIND') is not None:
            g['_rebuild_bound'](cur)
        return cur

    def _continue_check(self, idx, cfg):
        """None when this job is the kept run's Stop going on, else why not (the job is then begun as before).
        Called before anything of the new job is claimed: it only reads."""
        if os.environ.get('AC9_RESIDENT_CONTINUE', '1') == '0':
            return 'off (AC9_RESIDENT_CONTINUE=0)'
        g = self.g
        if self.stopped is None:
            return 'the kept run did not end at a Stop'
        if not cfg.get('live') or not g.get('NATIVE_THREE'):
            return 'not a Native 3 Live'
        if g.get('WELD') is not None:
            return 'weld'
        if _values(cfg) != self.stopped['values']:
            return 'fabric numbers changed'
        with np.load(idx) as z:
            X = np.asarray(z['Xinit'], np.float64) / 1000.0
            # the add-on writes Xclo = Xinit (the shape the seams' hinge angles are read from): a job whose two differ
            # asks for something a continue does not do
            if 'Xclo' in z.files and not np.array_equal(np.asarray(z['Xclo']), np.asarray(z['Xinit'])):
                return 'Xclo is not the start shape'
        cur = self._current_full()
        if X.shape != cur.shape:
            return 'another number of points'
        diff = float(np.abs(X - cur.astype(np.float64)).max()) if len(X) else 0.0
        self.continue_diff_m = diff
        if not np.isfinite(diff) or diff > CONTINUE_TOL_M:
            return 'start shape differs from the stopped shape by %.4f mm' % (diff * 1000.0)
        return None

    def _continue(self, idx, avatar, cfg, init_globals):
        """The kept run goes on from its Stop as one calculation: the state (positions, velocities, contacts, the
        graph) is not touched; only where the outputs go and the job's own log entries change. The order follows
        prepared_live.Gate: the cancel check, then the new runtime is claimed, then nothing that can raise."""
        import lifecycle_trace, shutil
        g = self.g; t0 = time.perf_counter()
        cancel = init_globals.get('_AC9_CANCEL')
        if cancel is not None:
            cancel()
        cfg_path, stage = sys.argv[3], sys.argv[4]
        runtime = None
        if 'native_runtime_dir' in cfg or 'native_runtime_token' in cfg:
            from native_runtime_io import WorkerRuntime
            runtime = WorkerRuntime(cfg, stage)
            init_globals['_AC9_CLEANUP'](runtime.close)
            runtime.start()
        # ---- from here nothing may raise: the new job's runtime is claimed
        self._job_globals(g, init_globals)
        g['_trace'] = lifecycle_trace.mark
        g['_T0'] = t0
        timing = g['TIMING']; timing.clear(); timing['wall0'] = round(time.time(), 3)
        # the structure key and the fabric numbers were found the same (_continue_check): the job's own keys and
        # which frames it keeps differ
        cfg_kept = self._job_cfg(g['cfg'], cfg, PATH_KEYS | PRESENCE_KEYS | READY_RUNTIME_KEYS | {'live_keep'})
        old_out = g['out']
        g.update(idx_f=str(idx), av_f=str(avatar), cfg_f=str(cfg_path), out=str(stage))
        if g.get('LIVEP') is not None:
            g['LIVEP']['path'] = cfg.get('params_file') or os.path.join(stage, 'params.json')
        g['_NATIVE_RUNTIME'] = runtime
        g['LIVE_OUT'] = str(runtime.directory) if runtime is not None else str(stage)
        log = g['log']
        F = int(g['f'])
        for k in ('stopped_at', 'checkpoint', 't_total', 'timing', 'live_keep', 'graph', 'active_verts', 'frozen_verts',
                  'checkpoint_resume'):
            log.pop(k, None)
        if hasattr(log.get('frame_s'), 'clear'):
            log['frame_s'].clear()
        log['cfg'] = cfg_kept
        if runtime is not None:
            log['native_runtime_io'] = dict(directory=str(runtime.directory), job_directory=str(stage))
        log['continued_from'] = dict(frame=F, start_diff_mm=round(getattr(self, 'continue_diff_m', 0.0) * 1000.0, 6))
        for name in ('start_check.json', 'anomaly.json'):
            try:
                if os.path.isfile(os.path.join(old_out, name)):
                    shutil.copy2(os.path.join(old_out, name), os.path.join(stage, name))
            except OSError:
                pass
        # the frame list starts at the stopped shape; the frame before the first new one is that shape too (the
        # jitter and the quiet checks read res[f - 1]). recent[] directly: n stays 1, so a Stop before any frame
        # still writes the one start frame
        first = g['s0'].particle_q.numpy()[:g['N_G']].astype(np.float32)
        res = g['_LastFrames'](first, cfg.get('live_keep'))
        res.recent[F] = first.copy()
        g['res'] = res
        g['_RESUME_FRAME'] = F; g['_RESUME_FIRST'] = None
        g['frames'] = 10 ** 9
        for i in range(self.i_loop_tail, self.loop_i):
            exec(self.codes[i], g)
        self.stopped = None
        return dict(setup_s=round(time.perf_counter() - t0, 3), keepable=True, why_not=None, continued_from=F)

    @staticmethod
    def _job_cfg(kept, cfg, keys):
        """The kept run's settings with this job's own keys (where its files go, its runtime): the rest stays as the
        kept run's statements left it. newton_vbd changes cfg while it builds (stitch_cap_N and air_damp from the
        sewing frames, untangle_free and deep_push dropped for a layered garment): putting the job's raw settings in
        their place made the loop read others than a begin or a fresh run of the same job (AC9_VERIFY_READY, a
        49k-point garment: stitch_cap_N None instead of 5.4, 2026-12-20)."""
        for k in keys:
            if k in cfg: kept[k] = cfg[k]
            else: kept.pop(k, None)
        return kept

    @staticmethod
    def _job_globals(g, init_globals):
        """The job's callbacks into the kept namespace: the last job's _AC9_* go first (a callback this job does not
        pass would stay the last job's), and newton_vbd's alias of the gate follows (Fable REVIEW_fable_ready_build
        must 5)."""
        for k in [k for k in g if k.startswith('_AC9_')]:
            del g[k]
        g.update(init_globals)
        g['_PREPARED_GATE'] = g.get('_AC9_PREPARED_GATE')

    def _not_ready(self, cfg, init_globals):
        """Why the build's state may not be started from by a press (None: it may). Must 2 and 6."""
        g = self.g
        if g is None: return 'nothing kept'
        if 'error' in (g.get('log') or {}): return 'error: ' + str(g['log']['error'])[:120]
        if g.get('frames') == 0: return 'frames 0 (start check stop)'
        if g.get('FAST_LIVE'): return 'fast live'
        if g.get('_PREPARED_GATE') is not None or '_AC9_PREPARED_GATE' in init_globals: return 'prepared gate'
        if g.get('_NATIVE_RUNTIME') is not None: return 'a runtime'
        if cfg.get('checkpoint_in'): return 'checkpoint_in'
        if cfg.get('attach'): return 'attach (reads a file the inputs do not hold)'
        if 'out' not in g or 'res' not in g: return 'not built to the loop'
        return None

    def _ready_swap(self, idx, avatar, cfg, init_globals, cfg_path, stage, t0):
        """The job's own entries into the ready namespace (nothing claimed yet). False: a place of the build's is left."""
        import lifecycle_trace
        g = self.g; build_out = self.ready['out']
        # the build's files before the loop (start_check.json), as read when it ended: written whole or the press is
        # begun (must 3)
        try:
            for name, data in self.ready.get('files', {}).items():
                with open(os.path.join(stage, name), 'wb') as fh: fh.write(data)
        except OSError as exc:
            self.ready_why = ('files: ' + repr(exc)[:120]); return False
        self._job_globals(g, {k: v for k, v in init_globals.items()})
        g['_trace'] = lifecycle_trace.mark
        g['_T0'] = t0
        timing = g['TIMING']; timing.clear(); timing['wall0'] = round(time.time(), 3)
        # a setting that names a file (pattern.npz) was compared by its contents: this job's own file in its place
        files = {k for k, v in cfg.items() if str(_file_value(k, v)).startswith('file:')}
        cfg_kept = self._job_cfg(g['cfg'], cfg, PATH_KEYS | PRESENCE_KEYS | READY_RUNTIME_KEYS | files)
        g.update(idx_f=str(idx), av_f=str(avatar), cfg_f=str(cfg_path), out=str(stage))
        with open(cfg_path, encoding='utf-8') as fh:           # newton_vbd's first read of the settings, as a begin reads it
            g['_cfg0'] = json.load(fh)
        if g.get('LIVEP') is not None:
            g['LIVEP']['path'] = cfg.get('params_file') or os.path.join(stage, 'params.json')
        g['LIVE_OUT'] = str(stage)
        log = g['log']; log['cfg'] = cfg_kept
        log.pop('resident', None)
        # the build's preparation folder (its stage, pattern.npz, the index), not only the stage
        left = [n for n in _strings_with({k: g[k] for k in self.ready.get('roots', ()) if k in g}, os.path.dirname(build_out))
                if not n.startswith(('__builtins__',))]
        _rmark('resident_ready_scan_done')
        if left:                                      # must 4: a place of the build's is still held
            self.ready_why = ('build folder left in: ' + ', '.join(left[:8])); return False
        if os.environ.get('AC9_TEST_READY_SWAP_FAIL') == '1':          # tests: a swap that raises
            raise RuntimeError('injected swap failure')
        return True

    def _ready(self, idx, avatar, cfg, init_globals, mark):
        """A press on the ready build's state: the outputs and the job's own entries are this job's, the rest as built.
        None when something of the build's place is left or the swap fails before the runtime is claimed (the press is
        then begun as before; a cancel is passed on)."""
        import lifecycle_trace
        g = self.g; t0 = time.perf_counter()
        cancel = init_globals.get('_AC9_CANCEL')
        if cancel is not None:
            cancel()
        cfg_path, stage = sys.argv[3], sys.argv[4]
        verify = os.environ.get('AC9_VERIFY_READY') == '1'
        try:
            if not self._ready_swap(idx, avatar, cfg, init_globals, cfg_path, stage, t0):
                return None
        except Exception as exc:                      # Fable REVIEW_fable_ready_build2 must 3
            if type(exc).__name__ == 'CanceledJob':
                raise
            self.ready_why = 'swap failed: ' + repr(exc)[:160]; return None
        log = g['log']
        state_a = self._ready_state(g) if verify else None
        runtime = None
        if 'native_runtime_dir' in cfg or 'native_runtime_token' in cfg:
            if verify:
                runtime = None                        # the begin below claims it, as a begin does
            else:
                from native_runtime_io import WorkerRuntime
                runtime = WorkerRuntime(cfg, stage)
                init_globals['_AC9_CLEANUP'](runtime.close)
                runtime.start()
        # ---- from here nothing may raise: the new job's runtime is claimed (as _continue)
        if verify:
            # Fable must B: the same g begun as a press would, its state against the ready one
            info = self._begin(init_globals, mark, upto=self.i_loop_tail)
            state_b = self._ready_state(g)
            g['log']['verify_ready'] = v = self._ready_compare(state_a, state_b)
            out_info = dict(info, mode='ready_verified',
                            verify_ready=dict(n_arrays=v['n_arrays'], n_values=v['n_values'], arrays=v['arrays'], plain=v['plain'][:40],
                                             log=v['log']))
        else:
            g['_NATIVE_RUNTIME'] = runtime
            g['LIVE_OUT'] = str(runtime.directory) if runtime is not None else str(stage)
            if runtime is not None:
                log['native_runtime_io'] = dict(directory=str(runtime.directory), job_directory=str(stage))
            log['resident'] = dict(ready=True, setup_s=round(time.perf_counter() - t0, 4))
            out_info = dict(setup_s=round(time.perf_counter() - t0, 3), keepable=True, why_not=None, mode='ready')
        for i in range(self.i_loop_tail, self.loop_i):
            exec(self.codes[i], g)
        return out_info

    def _ready_state(self, g):
        """What the loop starts from: every warp array under the model, solver, states and pipeline (bytes digest),
        the plain globals, the log without its seconds."""
        wp = self.wp; wp.synchronize(); arrays = {}
        for root in ('model', 'solver', 's0', 's1', 'control', 'pipe', 'contacts'):
            if root in g and g[root] is not None:
                for p, a in self._arrays(g[root], root).items():
                    try: arrays[p] = hashlib.sha256(a.numpy().tobytes()).hexdigest()
                    except Exception: pass
        plain = {}
        for k, v in g.items():
            if k.startswith('__') or callable(v): continue
            if isinstance(v, (int, float, bool, str, type(None))):
                plain[k] = v
            elif isinstance(v, np.ndarray) and v.size < 5_000_000:
                raw = (json.dumps(v.tolist(), default=str).encode() if v.dtype == object       # object: by contents, not pointers
                       else np.ascontiguousarray(v).tobytes())
                plain[k] = 'nd:%s %s %s' % (v.dtype, v.shape, hashlib.sha256(raw).hexdigest()[:16])
        # everything else under g (Fable REVIEW_fable_ready_build2 must 1): dicts, lists and plain objects (LIVEP,
        # PINMV, GUARD, BF2, res, the filters ...) and the arrays in them, by path
        deep = {}
        for k, v in g.items():
            if k.startswith('__') or k in ('model', 'solver', 's0', 's1', 'control', 'pipe', 'contacts', 'log', 'cfg'):
                continue
            if isinstance(v, (dict, list, tuple, set)) or (hasattr(v, '__dict__') and not callable(v)
                                                           and type(v).__name__ != 'module'):
                self._values_under(v, k, 0, set(), deep)
        plain.update({'~' + p_: d_ for p_, d_ in deep.items()})
        def _no_s(o):
            if isinstance(o, dict): return {k: _no_s(v) for k, v in o.items() if not (k.endswith('_s') or k in ('s', 't', 't_s', 'wall0', 'resident', 'timing'))}
            if isinstance(o, list): return [_no_s(v) for v in o]
            return o
        log = json.loads(json.dumps(_no_s(g.get('log') or {}), default=str))
        return dict(arrays=arrays, plain=plain, log=log)

    def _values_under(self, obj, path, depth, seen, out):
        """path -> a digest of each value under obj: numbers and strings as they are, numpy and warp arrays by bytes
        (object arrays by contents), containers and plain objects walked (4 deep)."""
        wp = self.wp
        if len(out) > 200000:
            return
        if isinstance(obj, (bool, int, float, str, type(None))):
            out[path] = repr(obj)[:200]; return
        if isinstance(obj, np.ndarray):
            raw = json.dumps(obj.tolist(), default=str).encode() if obj.dtype == object else np.ascontiguousarray(obj).tobytes()
            out[path] = '%s %s %s' % (obj.dtype, obj.shape, hashlib.sha256(raw).hexdigest()[:16]); return
        if isinstance(obj, wp.array):
            try: out[path] = 'wp %s' % hashlib.sha256(obj.numpy().tobytes()).hexdigest()[:16]
            except Exception: out[path] = 'wp ?'
            return
        if depth > 4 or id(obj) in seen or callable(obj) or isinstance(obj, (bytes, type)):
            return
        seen.add(id(obj))
        if isinstance(obj, dict):
            for k, v in list(obj.items()):
                self._values_under(v, f'{path}.{k}', depth + 1, seen, out)
        elif isinstance(obj, (list, tuple)):
            if len(obj) > 2000 or all(isinstance(x, (bool, int, float, str, type(None))) for x in obj):
                out[path] = 'seq %d %s' % (len(obj), hashlib.sha256(json.dumps(list(obj), default=str).encode()).hexdigest()[:16])
            else:
                for i, v in enumerate(obj):
                    self._values_under(v, f'{path}[{i}]', depth + 1, seen, out)
        elif isinstance(obj, set):
            out[path] = 'set %d %s' % (len(obj), hashlib.sha256(json.dumps(sorted(map(str, obj))).encode()).hexdigest()[:16])
        elif hasattr(obj, '__dict__') and type(obj).__name__ != 'module':
            for k, v in list(vars(obj).items()):
                self._values_under(v, f'{path}.{k}', depth + 1, seen, out)

    @staticmethod
    def _ready_compare(a, b):
        out = {}
        for part in ('arrays', 'plain'):
            out[part] = sorted(k for k in set(a[part]) | set(b[part]) if a[part].get(k) != b[part].get(k))[:200]
        out['log'] = sorted(k for k in set(a['log']) | set(b['log']) if a['log'].get(k) != b['log'].get(k))[:60]
        out['n_arrays'] = len(a['arrays'])
        out['n_values'] = len(a['plain'])
        # what differed, short: the ready value, then the begun one
        out['values'] = {k: [str(a['plain'].get(k))[:160], str(b['plain'].get(k))[:160]] for k in out['plain'][:20]}
        for k in out['log'][:20]:
            x, y = a['log'].get(k), b['log'].get(k)
            if isinstance(x, dict) and isinstance(y, dict):    # a dict: only its keys that differ
                x, y = ({n: d.get(n) for n in sorted(set(x) | set(y)) if x.get(n) != y.get(n)} for d in (x, y))
            out['values']['log.' + k] = [json.dumps(x, default=str)[:400], json.dumps(y, default=str)[:400]]
        return out

    def _fresh(self, init_globals, mark, upto=None):
        """upto (a build only): the statements before it, not up to the loop. Only for a model kept for a begin,
        which runs every statement after finalize except the heavy ones again."""
        wp = self.wp; g = dict(__name__='__main__', __file__=self.path, **init_globals); self.g = g
        g['_AC9_TOPOLOGY_CACHE'] = {}
        S = dict(heavy_snap={}, heavy_solver={}, heavy_globals={}, heavy_log={})
        t0 = time.perf_counter(); keepable = True
        for i in range(self.loop_i if upto is None else min(upto, self.loop_i)):
            if i == self.i_builder:
                pre_ids = {k: id(v) for k, v in g.items()}; pre_log = copy.deepcopy(g['log'])
            heavy = i in self.i_heavy
            pre_sd = dict(vars(g['solver'])) if heavy and 'solver' in g else None
            pre_g = dict(g) if heavy else None
            pre_hlog = dict(g['log']) if heavy and 'log' in g else None
            t1 = time.perf_counter()
            cpf = None
            if os.environ.get('AC9_RESIDENT_CPROFILE_FRESH') and self.heads[i].startswith(
                    ('solver = newton.solvers.SolverVBD(', 'model = builder.finalize()', 'if N_MOVE < len(X0):',
                     "if cfg.get('stitch_edge_filter')", "if cfg.get('finalize_arrays', True) and os.environ.get('AC9_FINALIZE_ARRAYS', '1') != '0'")):
                import cProfile; cpf = cProfile.Profile(); cpf.enable()
            exec(self.codes[i], g)
            if cpf is not None:
                cpf.disable(); import pstats, io
                sio = io.StringIO(); pstats.Stats(cpf, stream=sio).sort_stats('cumulative').print_stats(45)
                with open(os.environ['AC9_RESIDENT_CPROFILE_FRESH'] + f'_{i}_{time.time_ns()}.txt', 'w', encoding='utf-8') as f:
                    f.write(sio.getvalue())
            if os.environ.get('AC9_RESIDENT_PROFILE') == '1':
                S.setdefault('fresh_slow', []).append((round(time.perf_counter() - t1, 4), i, self.heads[i][:60].replace(chr(10), ' ')))
            if i == self.i_filters_end - 1:
                # S: only mesh/seam/config topology, before shape-dependent
                # contact state. Clone on every begin: later stages may add
                # layer exclusions to these maps.
                # The maps are read only after this point except vfilter / efilter, which the layer blocks
                # extend (the same rule _restore_stitch_filters relies on): those two get their own sets, the
                # rest (tri_of, ring, GATE_ROWS, SEAM_TRI ...) is kept by reference: a later statement of newton_vbd
                # that writes into one of those would change this kept copy too. A deepcopy of the whole Python graph took 0.4 s per fresh build
                # (6-piece T-shirt, 2026-11-21).
                S['stitch_filters'] = {k: g[k] for k in FILTER_OUTPUTS}
                for key in ('vfilter', 'efilter'):
                    S['stitch_filters'][key] = {k: set(v) for k, v in g[key].items()}
                S['stitch_filter_log'] = copy.deepcopy(g['log'].get('stitch_edge_filter'))
                S['stitch_group_log'] = copy.deepcopy(g['log'].get('stitch_group_filter'))
            if pre_sd is not None: S['heavy_solver'][i] = {k: v for k, v in vars(g['solver']).items() if k not in pre_sd or pre_sd[k] is not v}
            if pre_hlog is not None: S['heavy_log'][i] = {k: copy.deepcopy(v) for k, v in g['log'].items() if k not in pre_hlog or pre_hlog[k] is not v}
            if pre_g is not None: S['heavy_globals'][i] = {k: v for k, v in g.items() if k not in pre_g or pre_g[k] is not v}
            if i == self.i_final:
                try:
                    if not g.get('HSTAR_ROWS'):
                        raise RuntimeError('H* rows off: ' + (g['log'].get('hstar_rows_off') or ('no hstar_rows in the settings' if 'HSTAR_ROWS' in g else 'no seam bending')))
                    S['final'] = self._model_arrays(g['model'])
                    S['model_plain'] = {a: copy.deepcopy(v) for a, v in vars(g['model']).items() if isinstance(v, (int, float, bool, str, type(None)))}
                    names = [k for k, v in g.items() if not k.startswith('__') and (k not in pre_ids or pre_ids[k] != id(v))
                             and k not in ('builder', 'model') and k in self.used_after]
                    seg = {}
                    for k in names:
                        v = g[k]
                        if self._plain_ok(v):
                            try: seg[k] = copy.deepcopy(v)
                            except Exception: seg[k] = v
                        else: seg[k] = v
                    S['seg'] = seg
                    S['seg_log'] = {k: copy.deepcopy(v) for k, v in g['log'].items() if k not in pre_log or pre_log[k] != v}
                    S['st'] = self._fixed_structure(g, g['model'])
                    tm = S['final'].get('tri_materials'); c = g['cfg']
                    S['st']['tri_cfg'] = tuple(c[k] for k in ('tri_ke', 'tri_ka', 'tri_kd'))
                    S['st']['tri_uniform'] = bool(tm is not None and len(tm) and np.allclose(
                        tm[:, :3], np.array(S['st']['tri_cfg'], np.float32)[None], rtol=0, atol=0) and not tm[:, 3:].any())
                    for _n, test, why in NOT_KEPT:
                        if test(g): raise RuntimeError('not kept: ' + why)
                except Exception as exc:
                    keepable = False; S['why_not'] = repr(exc)
            if heavy and keepable:
                if self.heads[i].startswith('solver = '): S['solver_dict0'] = dict(vars(g['solver']))
                for root in ('solver', 'pipe'):
                    if root in g:
                        for p, a in self._arrays(g[root], root).items():
                            if a.is_contiguous and p not in S['heavy_snap']: S['heavy_snap'][p] = (a, wp.clone(a))
        if keepable:
            S['mod_state'] = [(m, a, copy.deepcopy(v)) for m in self._mods() for a, v in list(vars(m).items())
                              if not a.startswith('__') and isinstance(v, (int, float, bool, str, type(None), tuple, list, dict))]
        self.snap = S if keepable else None
        if S.get('fresh_slow'):
            g['log']['resident_fresh_slowest'] = sorted(S.pop('fresh_slow'), reverse=True)[:25]
        return dict(setup_s=round(time.perf_counter() - t0, 3), keepable=keepable, why_not=S.get('why_not'))

    def _begin(self, init_globals, mark, upto=None):
        """upto (a ready build): the statements after finalize before it, not up to the loop."""
        wp = self.wp; g = self.g; S = self.snap; T = {}; t0 = t = time.perf_counter()
        for m, a, v in S['mod_state']: setattr(m, a, copy.deepcopy(v))
        g.update(init_globals)
        prof = os.environ.get('AC9_RESIDENT_PROFILE') == '1'; slow_pre = []
        for i in range(self.i_builder):
            t1 = time.perf_counter()
            exec(self.codes[i], g)
            if prof: slow_pre.append((round(time.perf_counter() - t1, 4), i, self.heads[i][:50].replace(chr(10), ' ')))
        if prof: T['slowest_before_builder'] = sorted(slow_pre, reverse=True)[:6]
        T['before_builder'] = time.perf_counter() - t; t = time.perf_counter()
        vals, sw = self._finalize_values(g['X0'], g['d']['Xclo'] / 1000.0, S['st'], g['cfg'])
        T['finalize_values'] = time.perf_counter() - t; t = time.perf_counter()
        for k, v in S['seg'].items():
            g[k] = v.copy() if isinstance(v, np.ndarray) else copy.deepcopy(v) if self._plain_ok(v) else v
        g['X0m'] = g['X0']; g['Xc'] = g['d']['Xclo'] / 1000.0
        g['seen'] = sw['seen']; g['added'] = sw['added']; g['skipped'] = sw['skipped']
        for k, v in S['seg_log'].items(): g['log'][k] = copy.deepcopy(v)
        if 'seam_bend' in g['log']: g['log']['seam_bend'].update(active=sw['added'], skipped_opposite=sw['skipped'], dropped_degenerate=sw['dropped'])
        mdl = g['model']
        for p, h in S['final'].items():
            if p.startswith('particle_color') or p == 'shape_source_ptr': continue
            a = getattr(mdl, p, None)
            if not isinstance(a, wp.array) or tuple(a.shape) != h.shape[:len(a.shape)]: raise RuntimeError('model array changed: ' + p)
            a.assign(vals[p] if p in vals else h)
        ids = {id(a) for a in self._arrays(mdl, 'model').values()}
        for p, (a, saved) in S['heavy_snap'].items():
            if id(a) not in ids: wp.copy(a, saved)
        sd = vars(g['solver']); sd.clear(); sd.update(S['solver_dict0'])
        for a, v in S['model_plain'].items(): setattr(mdl, a, v)
        wp.synchronize()          # the restores land before the statements after finalize (first begins took 1.6 s without)
        T['values'] = time.perf_counter() - t; t = time.perf_counter()
        prof = os.environ.get('AC9_RESIDENT_PROFILE') == '1'; slow = []
        cprof = None
        if os.environ.get('AC9_RESIDENT_CPROFILE'):           # a measuring run: where the statements after finalize go
            import cProfile; cprof = cProfile.Profile(); cprof.enable()
        for i in range(self.i_final + 1, self.loop_i if upto is None else min(upto, self.loop_i)):
            if self.i_filters <= i < self.i_filters_end:
                if i == self.i_filters:
                    tf = time.perf_counter()
                    self._restore_stitch_filters(g, S)
                    T['stitch_filters'] = time.perf_counter() - tf
                continue
            if i in self.i_heavy:
                g.update(S['heavy_globals'].get(i, {}))
                if i in S['heavy_solver']: vars(g['solver']).update(S['heavy_solver'][i])
                for k, v in S['heavy_log'].get(i, {}).items(): g['log'][k] = copy.deepcopy(v)
                if self.heads[i].startswith('solver = '):
                    # The solver built its self-contact trees on the kept job's start shape; a refit keeps that
                    # tree's layout, so the contacts came in another order (a fresh job differed by 7 um after one
                    # frame, build-only begins 10/10, kept begins 4/10; RESULT edit-time-begin 2026-11-21). Build
                    # them on this job's shape, as the constructor did (its vertex_positions: model.particle_q).
                    det = getattr(g['solver'], 'trimesh_collision_detector', None)
                    if det is not None: det.rebuild(g['model'].particle_q)
                continue
            t1 = time.perf_counter()
            exec(self.codes[i], g)
            # wait after each statement: without it a begin now and then took 1.6 s instead of 0.5 (GUI, 11/16)
            wp.synchronize()
            if prof: slow.append((round(time.perf_counter() - t1, 4), i, self.heads[i][:50].replace(chr(10), ' ')))
        wp.synchronize()
        if cprof is not None:
            cprof.disable(); import pstats, io
            sio = io.StringIO(); pstats.Stats(cprof, stream=sio).sort_stats('cumulative').print_stats(60)
            with open(os.environ['AC9_RESIDENT_CPROFILE'] + f'_{os.getpid()}_{time.time_ns()}.txt', 'w', encoding='utf-8') as f:
                f.write(sio.getvalue())
        if prof: T['slowest'] = sorted(slow, reverse=True)[:6]
        T['after_finalize'] = time.perf_counter() - t; T['total'] = time.perf_counter() - t0
        g['log']['resident'] = dict(begin_s={k: (round(v, 4) if isinstance(v, float) else v) for k, v in T.items()}, hstar_active=sw['added'])
        return dict(begin=T)

    @staticmethod
    def _restore_stitch_filters(g, snapshot):
        """Restore structure-only exclusions; never carry a frame's filter state."""
        # All consumers only read adjacency, gate rows and seam membership.
        # Only the layer blocks below this stage extend vfilter/efilter; give
        # those blocks their own maps. Copying the full Python graph per begin
        # costs more than building it.
        g.update(snapshot['stitch_filters'])
        if g['cfg'].get('layer_order') or len(g['OL_KIN']):
            for key in ('vfilter', 'efilter'):
                g[key] = {k: set(v) for k, v in snapshot['stitch_filters'][key].items()}
        if snapshot['stitch_filter_log'] is not None:
            g['log']['stitch_edge_filter'] = copy.deepcopy(snapshot['stitch_filter_log'])
        if snapshot.get('stitch_group_log') is not None:
            g['log']['stitch_group_filter'] = copy.deepcopy(snapshot['stitch_group_log'])
