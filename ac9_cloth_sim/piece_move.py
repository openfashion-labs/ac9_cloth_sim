# SPDX-License-Identifier: GPL-3.0-or-later
"""Move Piece: after a Dress, a piece is moved or turned on the garment itself (user 2026-10-14, DECISIONS
cloth-sim-one-mesh-after-dress-2026-10-14 b-A): a click on the garment with the Place or Edit Pieces tool picks the
piece (toolbar.garment_piece) and puts a handle (an Empty, collection HANDLE_COLL) at its center, selected. G / R /
the gizmo / typed numbers move the handle as any object, and the piece's part of the garment's mesh follows it
rigidly. Shift+click adds a piece to the handle.

The first move freezes the garment (dress.freeze: the result's last shape becomes its mesh, the frames off), as a
Reset does; Simulate goes on from the shape on screen. The move is a fix of the result: it is not written to the
placement (b-C), so a Reset still puts the piece back to its adjusted shape. The handle goes when it is no longer
selected, when another piece is picked, and before a Reset or a Simulate.
"""
from . import messages as MSG
import bpy
import json
import numpy as np
from mathutils import Matrix

from . import pattern_view as PV
from . import store
from . import selection as SEL
from .core import piece_table as PT

HANDLE_COLL = "AC9_ClothSim_Move"
NAMES_PROP = PT.HANDLE_NAMES       # legacy value retained; PT.HANDLE_IDS is the explicit collection
_state = {}                        # handle name -> {'idx', 'base' (n, 3) m, 'M0' (4x4), 'last'}
_busy = [False]
_behind = [False]                   # shapes a running Simulate wrote that the handles' sources do not have yet
_restoring = [False]                # native history/load owns the scene until its source is rebuilt
SOURCE = 'ac9_move_source'
RECORD = 'ac9_move_record'


def _matrix(h):
    # Controls created here are parentless Empties. Their stored transform is
    # available during load_post before the dependency graph evaluates world.
    return h.matrix_basis if h.parent is None else h.matrix_world


def _capture(context, h, g):
    """Publish an immutable movement source BEFORE Blender records a transform.

    The undoable state is the source plus the handle matrix. Runtime arrays are
    only an acceleration; undo/load never depend on their previous contents.
    """
    from . import dress as D, control_basis as CB
    raw = np.empty((len(g.data.vertices), 3), np.float64)
    g.data.vertices.foreach_get('co', raw.ravel())
    shown = D.garment_co(context, g).astype(np.float64)
    names = list(PT.handle_names(h))
    contexts = CB.contexts(context, store.get(context)[0])
    targets = CB.transform_targets(context, names)
    placed = {n: [contexts[n]['object'].name, [list(r) for r in contexts[n]['object'].matrix_world]]
              for n, _l, _m in targets if contexts[n]['storage'] == 'placed'}
    record = {'raw': raw.tolist(), 'shown': shown.tolist(), 'origin': [list(r) for r in _matrix(h)],
              'frame': ['ac9_from_frame' in g, g.get('ac9_from_frame')],
              'cache': [[m.name, m.show_viewport, m.show_render] for m in g.modifiers if m.type == 'MESH_CACHE'],
              'pose': g.data.get(CB.POSES), 'placed': placed,
              'placement': (CB.project_pose(context, store.get(context)[0]) or store.get(context)[0]).get('placement', {}),
              'cache_signature': [[m.name, m.filepath, m.frame_start] for m in g.modifiers if m.type == 'MESH_CACHE'],
              'view_frame': context.scene.frame_current}
    h[SOURCE] = g.data
    h[RECORD] = json.dumps(record, separators=(',', ':'))
    state = _state.setdefault(h.name, {})
    state.clear()
    state.update(_bound(context, h, g))


def _bound(context, h, g):
    r = json.loads(h[RECORD])
    return {'idx': piece_verts(g, PT.handle_names(h)), 'base': None, 'M0': None,
            'last': tuple(map(tuple, r['origin'])), 'binding': _binding(context, g), 'record': r}


class ControlSelectionBackup:
    """Restore control intent after geometry rollback, never transient move caches.

    Geometry restoration may replace Objects/Meshes. Project logical selection
    first, then restore pivots and bind fresh caches to the final live controls.
    """
    def __init__(self, context):
        from . import placed_view as PLV
        active = context.view_layer.objects.active
        self.active = active.name if active is not None else None
        self.selected = [ob.name for ob in SEL.objects(context)]
        self.names, self.lead = SEL.piece_selection(context)
        self.view = 'world' if active is not None and (NAMES_PROP in active or PLV.PROP in active) else 'pattern'
        self.controls = {frozenset(PT.handle_names(h)): h.matrix_world.copy() for h in handles()}
        self.active_control = next((frozenset(PT.handle_names(h)) for h in handles() if h == active), None)

    def restore(self, context):
        previous_busy = _busy[0]
        _busy[0] = True
        try:
            SEL.project(context, self.names, active=self.lead, view=self.view, others=True)
            current = handles()
            for name in self.selected:
                ob = context.scene.objects.get(name)
                if ob is not None and name in context.view_layer.objects:
                    ob.select_set(True)
            g = _garment(context)
            _state.clear()
            for h in current:
                names = tuple(PT.handle_names(h))
                if frozenset(names) in self.controls:
                    h.matrix_world = self.controls[frozenset(names)]
            # Blender normalizes a rotated Object's assigned matrix on update.
            # Read that final matrix while the handler is suppressed, otherwise
            # normalization alone can look like a new G and freeze/move a piece.
            context.view_layer.update()
            for h in current:
                names = tuple(PT.handle_names(h))
                if g is not None:
                    _capture(context, h, g)
            context.view_layer.objects.active = (
                next((h for h in current if frozenset(PT.handle_names(h)) == self.active_control), None)
                if self.active_control is not None else context.scene.objects.get(self.active) if self.active else None)
        finally:
            _busy[0] = previous_busy


def handles():
    coll = bpy.data.collections.get(HANDLE_COLL)
    return [ob for ob in coll.objects if NAMES_PROP in ob] if coll is not None else []


def _garment(context):
    from . import dress as D
    spec = store.get(context)[0]
    ob = D.garment(spec) if spec is not None else None
    return ob if ob is not None and ob.get('ac9_garment_spec', store.text(context)) == store.text(context) else None


def piece_verts(g, names):
    """The garment's vertex indices of pieces `names` (its face attribute ac9_piece and ac9_piece_names)."""
    import json
    me = g.data
    a = me.attributes.get('ac9_piece')
    try:
        pn = json.loads(g.get('ac9_piece_names', '[]'))
    except ValueError:
        pn = []
    ks = [pn.index(n) for n in names if n in pn]
    if a is None or not ks:
        return np.zeros(0, np.int64)
    fp = np.empty(len(me.polygons), np.int32)
    a.data.foreach_get('value', fp)
    lt = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get('loop_total', lt)
    lv = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get('vertex_index', lv)
    # a mesh keeps its faces' corners one face after another, in the faces' order
    used = np.zeros(len(me.vertices), bool)
    used[lv[np.repeat(np.isin(fp, ks), lt)]] = True
    return np.nonzero(used)[0].astype(np.int64)


def _shown(context, g):
    """The garment's vertices as seen (m, world)."""
    # pieces Reset and hidden on the frozen garment (a Mask): its own vertices, indexed as the pieces are
    # (dress.garment_co: the solver's vertices whatever modifiers a person put on the garment)
    from . import dress as DR
    co = DR.garment_co(context, g).astype(np.float64)
    Mw = np.array(g.matrix_world)
    return co @ Mw[:3, :3].T + Mw[:3, 3]


def _remove_handles(obs):
    """Unselect before removing RNA so the layer does not retain a selected empty slot."""
    for ob in obs:
        for scene in ob.users_scene:
            for layer in scene.view_layers:
                if layer.objects.get(ob.name) == ob:
                    ob.select_set(False, view_layer=layer)
        _state.pop(ob.name, None)
        bpy.data.objects.remove(ob)
    coll = bpy.data.collections.get(HANDLE_COLL)
    if coll is not None and not coll.objects:
        bpy.data.collections.remove(coll)


def clear(context=None):
    """Remove the handles (the shapes they moved stay)."""
    _remove_handles(handles())


def rebase_handles(*, pivot=False):
    """After an external result edit, the next handle move starts from that edit."""
    context = bpy.context
    _behind[0] = False
    g = _garment(context)
    if g is None:
        return
    for h in handles():
        if pivot:
            _rebind(context, h, g)
        else:
            _capture(context, h, g)


def shape_running():
    """A shape of a running Simulate was shown. A handle does not move the cloth during a run (_moved), so its source is
    written once, when the run ends (adopted) or the file is saved (_save_basis), not for every shape (33 ms each)."""
    _behind[0] = True


def adopted(context, g):
    """Only a published current shape can replace the selected controls' source."""
    if _garment(context) != g:
        return
    previous_busy = _busy[0]
    _busy[0] = True
    try:
        for h in handles():
            if len(piece_verts(g, PT.handle_names(h))):
                _rebind(context, h, g)
        _behind[0] = False
        if not _live():
            SEL.refresh_controls(context)
    finally:
        _busy[0] = previous_busy


def _live():
    """A Phase Sim / Simulate is running: the garment is being written by it."""
    from . import dress as D
    return D.AC9_OT_SimDress.running() is not None


def pick(context, g, name, extend=False):
    """A click on the garment's piece `name`: a handle at the piece's center (Shift: the piece added to the handle).
    Not while a run goes on (its first move would freeze the garment the solver is writing, Fable review
    docs/reviews/REVIEW_fable_garment_piece_select_2026-10-22.md, user OK 2026-10-22)."""
    if _live():
        return None
    previous_busy = _busy[0]
    _busy[0] = True
    try:
        return _pick(context, g, name, extend)
    finally:
        _busy[0] = previous_busy


def _pick(context, g, name, extend):
    """The garment's piece `name` picked (Shift: added, or taken out again). The pick goes through the one
    selection (selection.apply), which marks the piece in every view and puts the handle on the garment's picked
    pieces. Shift keeps the pieces picked before, adjusted shapes too (user 2026-11-15, b-4: placed and garment pieces
    picked together; Blender's own G moved a placed piece and a garment piece together by the same 50 mm)."""
    if not len(piece_verts(g, [name])):
        return None
    if extend:
        on = name in SEL.ids(context)
        SEL.apply(context, [name], 'SUB' if on else 'ADD', active=None if on else name, view='world')
    else:
        SEL.apply(context, [name], 'SET', active=name, view='world')
    hs = handles()
    return hs[0] if hs else None


def ensure_handle(context, g, names):
    """The one handle on the garment's pieces `names` (the first named it): kept when it holds them already, else
    a new one prepared before the old ones retire (a preparation error leaves the current handle as it was). The
    handle is a way to move the pieces with G / R, not a record of the selection (selection.project makes it)."""
    names = list(names)
    from . import control_basis as CB
    if any(CB.basis(g, context).get(n) == CB.UNKNOWN for n in names):
        _basis_notice(context)
        _remove_handles(handles())
        return None
    old = handles()
    if len(old) == 1 and list(PT.handle_names(old[0])) == names:
        if old[0].get(SOURCE) != g.data or RECORD not in old[0]:
            _rebind(context, old[0], g)
        return old[0]
    idx = piece_verts(g, names)
    if not len(idx):
        return None
    plan = CB.transform_targets(context, names)
    pivots = [n for n, _lead, mirrored in plan if not mirrored and n in names]
    W = _shown(context, g)[piece_verts(g, pivots)]
    h = _new_handle(context, names, W)
    _remove_handles(old)
    _capture(context, h, g)
    return h


def _rebind(context, h, g):
    """A published shape owns a new movement source and pivot."""
    ids = piece_verts(g, PT.handle_names(h))
    if not len(ids):
        raise ValueError('The selected piece has no control vertices')
    h.matrix_world = Matrix.Translation(_shown(context, g)[ids].mean(0).tolist())
    _capture(context, h, g)


def _basis_notice(context):
    from .i18n import tx
    MSG.set_status(context.scene.ac9_cloth_sim, MSG.message('Use Back to Adjusted Shape or Back to Placed Shape before moving this saved shape'))


def _binding(context, g):
    return (store.text(context), g.session_uid, g.data.session_uid)


def _new_handle(context, names, W):
    """Create a candidate; a preparation error leaves no candidate datablock behind."""
    coll = bpy.data.collections.get(HANDLE_COLL)
    created = coll is None
    h = None
    try:
        if created:
            coll = bpy.data.collections.new(HANDLE_COLL)
            context.scene.collection.children.link(coll)
            from . import view_setup
            view_setup.refresh(context)
        h = bpy.data.objects.new("AC9_Move_" + names[0] + ("" if len(names) == 1 else f"_+{len(names) - 1}"), None)
        # only a small cross where it turns: the gizmo is what is dragged. Axes with X / Y / Z the size of the piece
        # drew over it (user 2026-11-29: the gizmo is fine, its axes far too large)
        h.empty_display_type = 'PLAIN_AXES'
        h.empty_display_size = 0.01
        h.show_in_front = True
        # Set the matrix, not only location: the first depsgraph read must see
        # this pivot rather than the identity (the original 1.5 m jump).
        h.matrix_world = Matrix.Translation(W.mean(0).tolist())
        h[NAMES_PROP] = ",".join(names)
        h[PT.HANDLE_IDS] = PT.encode_handle_names(names)
        h[PV.PIECE_PROP] = names[0]
        spec = store.get(context)[0]
        h['ac9_handle_garment'] = spec['name'] if spec is not None else ''
        text = store.text(context)
        if text is not None:
            h['ac9_handle_spec'] = text
        coll.objects.link(h)
    except Exception:
        if h is not None:
            bpy.data.objects.remove(h)
        if created and coll is not None and not coll.objects:
            bpy.data.collections.remove(coll)
        raise
    return h


def _apply(context, h, st):
    from . import dress as D
    g = _garment(context)
    if g is None or len(g.data.vertices) <= int(st['idx'].max(initial=-1)):
        raise ValueError('The control shape changed during the move')
    from . import control_basis as CB
    from .core import spec as S
    from mathutils import Euler
    if st.get('binding', _binding(context, g)) != _binding(context, g):
        raise ValueError('The control shape changed during the move')
    from . import store as ST
    if st.get('spec_generation', ST.GEN[0]) != ST.GEN[0]:
        moved = h.matrix_world.copy()
        h.matrix_world = Matrix(st['last'])
        _capture(context, h, g)
        h.matrix_world = moved
    names = list(PT.handle_names(h))
    bs = CB.basis(g, context)
    if any(bs.get(n, CB.UNKNOWN) == CB.UNKNOWN for n in names):
        raise MSG.error(ValueError, 'Use Back to Adjusted Shape or Back to Placed Shape before moving this saved shape')
    if st['base'] is None:
        r = st['record']
        st['cancel_raw'] = np.array(r['raw'])
        st['cancel_frame'] = r['frame']
        st['cancel_cache'] = [(m, viewport, render) for name, viewport, render in r['cache']
                              if (m := g.modifiers.get(name)) is not None]
        st['cancel_pose'] = r['pose']
        co = np.array(r['shown'])
        st['base'] = co[st['idx']].copy()
        st['M0'] = np.array(r['origin'])
        st['full_base'] = co.copy()
        # Initialize adapters below from the immutable source, not a previous preview.
        st.pop('full_base', None)
    co = np.empty(len(g.data.vertices) * 3, np.float64)
    g.data.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    if 'full_base' not in st:
        st['full_base'] = np.array(st['record']['shown'])
        st['full_base'][st['idx']] = st['base']
        current = store.get(context)[0]
        st['spec'] = dict(current, placement={n: dict(p) for n, p in current.get('placement', {}).items()})
        for n, p in st['spec']['placement'].items():
            original = st['record']['placement'].get(n, {})
            if 'pose' in original:
                p['pose'] = original['pose']
            else:
                p.pop('pose', None)
        st['spec_generation'] = ST.GEN[0]
        st['targets'] = CB.transform_targets(context, names, st['spec'])
        st['binding'] = _binding(context, g)
        ctxs = CB.contexts(context, st['spec'])
        st['placed'] = {n: (ctxs[n]['object'], Matrix(st['record']['placed'][n][1]))
                        for n, _l, _m in st['targets'] if ctxs[n]['storage'] == 'placed'}
        st['indices'] = {n: piece_verts(g, [n]) for n, _l, _m in st['targets'] if n not in st['placed']}
        all_ids = np.concatenate(list(st['indices'].values())) if st['indices'] else np.array([], int)
        if len(np.unique(all_ids)) != len(all_ids):
            raise ValueError('Control pieces share vertices')
    Mg = np.array(g.matrix_world)
    co = st['full_base'].copy()
    delta = np.array(_matrix(h)) @ np.linalg.inv(st['M0'])
    if np.allclose(delta, np.eye(4), atol=1e-8) and 'cancel_raw' in st:
        g.data.vertices.foreach_set('co', st['cancel_raw'].astype(np.float32).ravel())
        for m, viewport, render in st['cancel_cache']:
            m.show_viewport, m.show_render = viewport, render
        had, value = st['cancel_frame']
        if had:
            g['ac9_from_frame'] = value
        else:
            g.pop('ac9_from_frame', None)
        if st.get('cancel_pose') is None:
            g.data.pop(CB.POSES, None)
        else:
            g.data[CB.POSES] = st['cancel_pose']
        for ob, matrix in st.get('placed', {}).values():
            ob.matrix_world = matrix
        g.data.update()
        for key in ('full_base', 'targets', 'spec', 'placed', 'indices', 'cancel_raw', 'cancel_cache', 'cancel_frame', 'cancel_pose'):
            st.pop(key, None)
        st['base'] = None
        return
    spec = dict(st['spec'], placement={n: dict(p) for n, p in st['spec'].get('placement', {}).items()})
    placed_updates = []
    written = set()
    for n, lead, mirrored in st['targets']:
        T = delta
        if mirrored:
            axis = S.axis_of(S.pair_plane(spec, lead))
            H = np.eye(4); H[axis, axis] = -1
            H[axis, 3] = 2.0 * S.mirror_center(spec, S.pair_plane(spec, lead), lead) * .001
            T = H @ delta @ H
        if n in st['placed']:
            ob, M = st['placed'][n]
            placed_updates.append((ob, Matrix(T.tolist()) @ M))
            continue
        ids = st['indices'][n]
        D_ = np.linalg.inv(Mg) @ T @ Mg
        B = st['full_base'][ids]
        co[ids] = B @ D_[:3, :3].T + D_[:3, 3]
        if bs.get(n) == CB.PLACED and n in spec.get('placement', {}):
            # Compose in a fixed canonical pose frame, not around the current gizmo origin.
            p = spec['placement'][n]
            old = p.get('pose') or {'loc': [0, 0, 0], 'rot': [0, 0, 0]}
            R0 = np.array(Euler(np.radians(old['rot']).tolist(), 'XYZ').to_matrix())
            W = (np.c_[B, np.ones(len(B))] @ Mg.T)[:, :3] * 1000
            unrot = W @ R0
            org = R0 @ (.5 * (unrot.min(0) + unrot.max(0))) - np.array(old['loc'])
            R1 = T[:3, :3] @ R0
            loc = T[:3, :3] @ (org + np.array(old['loc'])) + T[:3, 3] * 1000 - org
            rot = np.degrees(np.array(Matrix(R1.tolist()).to_euler('XYZ')))
            p['pose'] = {'loc': np.round(loc, 4).tolist(), 'rot': np.round(rot, 5).tolist()}
    # Candidates are complete before either storage adapter writes anything.
    if not np.isfinite(co).all():
        raise ValueError('Invalid control transform')
    for m, _viewport, _render in st['cancel_cache']:
        m.show_viewport = m.show_render = False
    had, value = st['cancel_frame']
    g['ac9_from_frame'] = value if had else context.scene.frame_current
    g.data.vertices.foreach_set('co', co.astype(np.float32).ravel())
    g.data.update()
    for ob, M in placed_updates:
        ob.matrix_world = M
    if any(bs.get(n) == CB.PLACED for n, _l, _m in st['targets']):
        import json
        values = json.loads(g.data.get(CB.POSES, '{}'))
        values.update({n: spec['placement'][n]['pose'] for n, _l, _m in st['targets']
                       if bs.get(n) == CB.PLACED and n in spec['placement']})
        g.data[CB.POSES] = json.dumps(values, separators=(',', ':'))


@bpy.app.handlers.persistent         # kept when a file is opened (a plain handler is dropped then, 2026-10-14)
def _moved(scene, depsgraph=None):
    """depsgraph handler: a handle moved -> its pieces follow; a handle no longer selected -> removed (a timer)."""
    if _busy[0] or _restoring[0]:
        return
    hs = handles()
    if not hs:
        return
    _busy[0] = True
    try:
        ctx = bpy.context
        gone = False
        for h in hs:
            g = _garment(ctx)
            if g is None or not len(piece_verts(g, PT.handle_names(h))):
                # Retire RNA outside this graph evaluation: later callbacks
                # still iterate the layer's object slots in the same update.
                gone = True
                continue
            if h.get(SOURCE) != g.data or RECORD not in h:
                # Publication is a boundary, never a displacement of the old source.
                _rebind(ctx, h, g)
            st = _state.get(h.name)
            if st is None:                         # a file reopened, an undo: the handle starts again from here
                st = _state[h.name] = _bound(ctx, h, g)
            signature = [[mod.name, mod.filepath, mod.frame_start] for mod in g.modifiers if mod.type == 'MESH_CACHE']
            r = st['record']
            if st['base'] is None and r['view_frame'] != ctx.scene.frame_current:
                delta = Matrix(st['last']).inverted() @ h.matrix_world
                _rebind(ctx, h, g)
                h.matrix_world = h.matrix_world @ delta
            elif signature != r.get('cache_signature', []):
                moved = h.matrix_world.copy()
                h.matrix_world = Matrix(st['last'])
                _capture(ctx, h, g)
                h.matrix_world = moved
            m = tuple(map(tuple, _matrix(h)))
            if m != st['last']:
                if not _live():                    # during a run a handle's move is dropped (the solver writes the
                    try:
                        _apply(ctx, h, st)         # the shape and basis are validated before writing
                    except ValueError:
                        h.matrix_world = Matrix(st['last'])
                        _basis_notice(ctx)
                        continue
                st['last'] = tuple(map(tuple, _matrix(h)))
            try:
                if not h.select_get():
                    gone = True
            except RuntimeError:
                pass
        if gone and not bpy.app.timers.is_registered(_drop_unselected):
            bpy.app.timers.register(_drop_unselected, first_interval=0.05)
    finally:
        _busy[0] = False


def _drop_unselected():
    gone = []
    g = _garment(bpy.context)
    for h in handles():
        try:
            sel = h.select_get()
        except RuntimeError:
            sel = True
        if not sel or g is None or not len(piece_verts(g, PT.handle_names(h))):
            gone.append(h)
    _remove_handles(gone)
    return None


@bpy.app.handlers.persistent
def _restore_begin(*_a):
    # An earlier history observer may evaluate the restored objects before our
    # post callback. Those matrices must never be interpreted using the runtime
    # source/last transform that belongs to the state being left.
    _restoring[0] = True


@bpy.app.handlers.persistent
def _restore_failed(*_a):
    # A failed open keeps the previous scene and has no successful load_post.
    _restoring[0] = False


@bpy.app.handlers.persistent
def _loaded(*_a):
    # Blender restores the transform's Object matrix. The source belongs to the
    # same undo snapshot; replay it now, before another transform can start.
    previous_busy = _busy[0]
    _busy[0] = True
    try:
        _state.clear()
        from . import control_basis as CB
        CB.invalidate()
        context = bpy.context
        context.view_layer.update()
        g = _garment(context)
        if g is not None:
            for h in handles():
                if not len(piece_verts(g, PT.handle_names(h))):
                    if not bpy.app.timers.is_registered(_drop_unselected):
                        bpy.app.timers.register(_drop_unselected, first_interval=0.05)
                    continue
                if h.get(SOURCE) != g.data or RECORD not in h:
                    _rebind(context, h, g)
                else:
                    st = _state[h.name] = _bound(context, h, g)
                    _apply(context, h, st)
                    st['last'] = tuple(map(tuple, _matrix(h)))
    finally:
        _busy[0] = previous_busy
        _restoring[0] = False


@bpy.app.handlers.persistent
def _save_basis(*_a):
    from . import control_basis as CB, dress as D
    ctx = bpy.context
    spec = store.get(ctx)[0]
    if spec is None:
        return
    projected = CB.project_pose(ctx, spec, consume=True)
    if projected is not None:
        store.put(ctx, projected)
    run = getattr(D.AC9_OT_SimDress, '_active_instance', None) if D.AC9_OT_SimDress.running() else None
    if run is not None and getattr(run, '_displayed_output', False):
        # Saving is an explicit adoption boundary for the validated frame actually on screen, not discovery of a
        # live.npy file. The executing owner must still own this exact shape generation.
        g = run._garment(ctx)
        CB.adopt(ctx, g, getattr(run, 'local', None))
        if _behind[0] and handles():
            rebase_handles()


def register():
    _restoring[0] = False
    for key in ('load_pre', 'undo_pre', 'redo_pre'):
        hs = getattr(bpy.app.handlers, key)
        if _restore_begin not in hs:
            hs.insert(0, _restore_begin)
    if _restore_failed not in bpy.app.handlers.load_post_fail:
        bpy.app.handlers.load_post_fail.append(_restore_failed)
    if _moved not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_moved)
    if _loaded not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_loaded)
    for hs in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        if _loaded not in hs:
            hs.append(_loaded)
    if _save_basis not in bpy.app.handlers.save_pre:
        bpy.app.handlers.save_pre.append(_save_basis)


def unregister():
    _restoring[0] = False
    for h in list(bpy.app.handlers.load_post_fail):
        if getattr(h, '__name__', '') == '_restore_failed' and getattr(h, '__module__', '') == __name__:
            bpy.app.handlers.load_post_fail.remove(h)
    for key in ('load_pre', 'undo_pre', 'redo_pre'):
        hs = getattr(bpy.app.handlers, key)
        for h in list(hs):
            if getattr(h, '__name__', '') == '_restore_begin' and getattr(h, '__module__', '') == __name__:
                hs.remove(h)
    for hl, nm in ((bpy.app.handlers.depsgraph_update_post, '_moved'), (bpy.app.handlers.load_post, '_loaded'),
                   (bpy.app.handlers.undo_post, '_loaded'), (bpy.app.handlers.redo_post, '_loaded')):
        for h in list(hl):
            if getattr(h, '__name__', '') == nm and getattr(h, '__module__', '') == __name__:
                hl.remove(h)
    for h in list(bpy.app.handlers.save_pre):
        if getattr(h, '__name__', '') == '_save_basis' and getattr(h, '__module__', '') == __name__:
            bpy.app.handlers.save_pre.remove(h)
    if bpy.app.timers.is_registered(_drop_unselected):
        bpy.app.timers.unregister(_drop_unselected)
