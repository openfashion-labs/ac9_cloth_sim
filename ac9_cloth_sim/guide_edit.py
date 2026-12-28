# SPDX-License-Identifier: GPL-3.0-or-later
"""Edit Guides: the placement guides (core/body_axes.py, spec['guides']) as objects to move, turn and scale by hand,
for a body Detect Guides read a little off (a scan, an unusual pose) (user 2026-10-14).

Edit Guides makes one wire cylinder object per guide (collection GUIDE_COLL): its location is the guide's origin o,
its rotation the guide's frame R (rows ex, ey, ez), its scale x / y the radius and z the length (h0, h1 scaled about
o). G / R / S move them like any object. With Mirror on (the default), moving one of a left / right pair (the arms,
the legs) moves the other as its mirror image about the body's center plane (the torso guide's axis x, as the placed
pairs use, placed_view.center_x); the torso and the neck are left free.

What is moved is written to the spec a moment after the move stops (WRITE_S), so Place and the overlay read it.
Done removes the cylinders; the placed objects, made on the old guides, are made again on the new ones (their hand
moves kept), as after Detect Guides.
"""
from . import messages as MSG
from . import prepare_build as PB
import json
from .i18n import CTX, tx

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import overlay
from . import placed_view as PLV
from . import store
from .core import guide_kind as GK
from .core import guide_shape as GS
from .core import spec as S

GUIDE_COLL = "AC9_ClothSim_Guides"
PROP = "ac9_guide"             # the guide's name on its object
MM = 0.001
WRITE_S = 0.4                  # s after the last move before the spec is written
_state = {'mat': {}, 'dirty': False, 'busy': False, 'owner': None, 'kept': [], 'g_start': None}


def objects():
    """{guide name: object}."""
    coll = bpy.data.collections.get(GUIDE_COLL)
    return {ob[PROP]: ob for ob in coll.objects if PROP in ob} if coll is not None else {}


def editing():
    """Edit Guides is on: its cylinders are there, or every one was deleted in the 3D view (the collection still
    holds the names made, and Done removes their guides)."""
    if objects():
        return True
    coll = bpy.data.collections.get(GUIDE_COLL)
    return coll is not None and 'ac9_guide_made' in coll


def pivot(name, g):
    """Where along its axis (mm from o) a guide's cylinder is held, its gizmo drawn and its length scaled from: the
    root of a left / right guide (its h1 end: the shoulder, the hip, the first of two points clicked), the bottom of a
    new guide (New Guide), the middle of the others (the torso, the neck, one on the center; user 2026-12-11). Only the cylinder's
    origin moves: the guide's own o is kept (placed pieces are measured from it)."""
    if GK.side(name, g) in ('L', 'R'):
        return float(g['h1'])
    if GK.source(name, g) == 'cursor':
        return float(g['h0'])           # a new guide stands on its bottom: held and lengthened from there
    return 0.5 * (float(g['h0']) + float(g['h1']))


PICK_PX = 12.0              # how near a cylinder's drawn line a click picks it


def _on_screen(region, rv3d, pts):
    """World points (m) -> (their pixels (n, 2), which are in front of the view)."""
    H = np.c_[np.asarray(pts, float).reshape(-1, 3), np.ones(len(pts))] @ np.array(rv3d.perspective_matrix).T
    w = H[:, 3]
    ok = w > 1e-6
    q = H[:, :2] / np.where(ok, w, 1.0)[:, None]
    return (q * 0.5 + 0.5) * (region.width, region.height), ok


def _drawn_lines(context, name, g, on):
    """The segments (world m) the overlay draws of guide g in this view: all of a picked one's (on), else those on the
    side seen. The pick measures these (user 2026-12-24: a click on a line drawn did nothing, and one on a hidden line
    picked)."""
    ev = overlay.view_eye(context)
    if on or ev is None:
        return overlay.guide_lines(g, floor=False) + overlay.floor_lines(name, g)
    cols = dict.fromkeys(('ring', 'diag', 'fb', 'sd', 'floor', 'outline'))
    return overlay.view_guide_lines([(name, g, cols)], ev[0], ev[1], overlay.place_inside_now(context))[0]


def pick(context, mx, my, shapes=False):
    """The guide a click at (mx, my) in this 3D view is on, or None: the one whose drawn line is nearest within
    PICK_PX; shapes: else the one the click is inside of -- of several, the smallest on the screen (the arms and legs
    lie in front of the torso, a bag inside it: the torso keeps the rest of its area). The objects have no points
    (Blender drew them as black dots) and the overlay draws the lines, so no tool's ray hits them: the tools' clicks
    ask this first while editing (Fable 2026-12-10 r1 §1, 2026-12-24)."""
    from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d
    from mathutils.geometry import convex_hull_2d
    from . import view_visibility as VV
    region, rv3d = context.region, context.region_data
    if region is None or rv3d is None:
        return None
    obs = {n: ob for n, ob in objects().items() if VV.object_decoration_allowed(context, ob) and not ob.hide_get()}
    gs = {n: _read(ob, json.loads(ob['ac9_g0'])) for n, ob in obs.items() if 'ac9_g0' in ob}
    m = np.array([mx, my], float)
    best, near = None, PICK_PX
    for name in sorted(gs, key=lambda n: obs[n].select_get()):      # a line two share: the one not picked yet
        L = _drawn_lines(context, name, gs[name], obs[name].select_get())
        if not L:
            continue
        q, ok = _on_screen(region, rv3d, L)
        a, d, on = q[0::2], q[1::2] - q[0::2], ok[0::2] & ok[1::2]
        t = np.clip(((m - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0.0, 1.0)
        dist = np.where(on, np.linalg.norm(a + t[:, None] * d - m, axis=1), np.inf)
        if len(dist) and dist.min() < near:
            best, near = name, float(dist.min())
    if best is not None or not shapes:
        return best
    o = np.array(region_2d_to_origin_3d(region, rv3d, (mx, my))) / MM
    v = np.array(region_2d_to_vector_3d(region, rv3d, (mx, my)))
    small = np.inf
    for name, g in gs.items():
        if not GS.passes_through(g, o, v, rv3d.is_perspective):
            continue
        q, ok = _on_screen(region, rv3d, overlay.guide_lines(g, floor=False))
        area = np.inf
        if ok.all():                        # part of it behind the eye: larger than the screen
            h = q[convex_hull_2d([tuple(p) for p in q])]
            n = np.roll(h, -1, axis=0)
            area = 0.5 * abs(float((h[:, 0] * n[:, 1] - h[:, 1] * n[:, 0]).sum()))
        if best is None or area < small:
            best, small = name, area
    return best


GIZMO_ARM, GIZMO_PLANE = 1.4, 0.7      # x the gizmo size: the arrows' tips, the squares between two of them
GIZMO_NEAR, GIZMO_RING = 26.0, 115.0   # px at size 75: beside an arrow / round the center, the rotate gizmo's disk


def on_gizmo(context, mx, my):
    """True when (mx, my) is on the picked guides' gizmo or just beside it: a press a little off an arrow picked the
    guide behind it and the gizmo jumped there (user 2026-12-24). Blender does not tell a script what its gizmo
    highlights; the sizes are measured (it takes a drag up to 110 px along an arrow and 16 px beside it, at size 75)."""
    sp, rv3d, sel = context.space_data, context.region_data, [ob for ob in objects().values() if ob.select_get()]
    if not sel or rv3d is None or not getattr(sp, 'show_gizmo', False):
        return False
    move, turn = sp.show_gizmo_object_translate, sp.show_gizmo_object_rotate
    if not (move or turn):
        return False
    sc, act, prefs = context.scene, context.view_layer.objects.active, context.preferences
    at = np.array([ob.matrix_world.translation for ob in sel])
    pivot = sc.tool_settings.transform_pivot_point
    if pivot == 'CURSOR':
        c = np.array(sc.cursor.location)
    elif pivot == 'ACTIVE_ELEMENT' and act in sel:
        c = np.array(act.matrix_world.translation)
    elif pivot == 'BOUNDING_BOX_CENTER':
        c = (at.min(0) + at.max(0)) / 2
    else:
        c = at.mean(0)
    q, ok = _on_screen(context.region, rv3d, [c])
    if not ok[0]:
        return False
    size = prefs.view.gizmo_size * prefs.system.ui_scale
    k, m = size / 75.0, np.array([mx, my], float) - q[0]
    if np.linalg.norm(m) < (GIZMO_RING if turn else GIZMO_NEAR) * k:
        return True
    if not move:
        return False
    slot = sc.transform_orientation_slots[0]
    if sc.transform_orientation_slots[1].use:
        slot = sc.transform_orientation_slots[1]
    if slot.custom_orientation is not None:
        axes = np.array(slot.custom_orientation.matrix).T
    elif slot.type in ('GLOBAL', 'PARENT'):
        axes = np.eye(3)
    elif slot.type == 'VIEW':
        axes = np.array(rv3d.view_matrix.inverted().to_3x3()).T
    elif slot.type == 'CURSOR':
        axes = np.array(sc.cursor.matrix.to_3x3()).T
    else:
        axes = np.array((act if act in sel else sel[0]).matrix_world.to_3x3().normalized()).T
    arms = (axes @ np.array(rv3d.view_matrix.to_3x3()).T)[:, :2] * size      # each axis on the screen
    for i, a in enumerate(arms):
        tip, n = a * GIZMO_ARM, float(a @ a) * GIZMO_ARM ** 2
        t = min(max(float(m @ tip) / n, 0.0), 1.0) if n > 1e-9 else 0.0
        if np.linalg.norm(m - t * tip) < GIZMO_NEAR * k:
            return True
        if np.linalg.norm(m - (a + arms[i - 1]) * GIZMO_PLANE) < GIZMO_NEAR * k:
            return True
    return False


def unpick(context):
    """A click on nothing: no guide picked (user 2026-12-24, as the other AC9 tools). The pieces selected in the
    pattern view stay."""
    if not picked():
        return
    from . import selection as SEL
    obs = objects().values()
    for ob in obs:
        ob.select_set(False)
    if context.view_layer.objects.active in obs:
        context.view_layer.objects.active = None        # Blender draws the active object's origin, a dot, still
    SEL._remember(context)                  # Blender's select after this click must not put it back
    overlay.invalidate()


def select(context, name, extend=False):
    """Pick guide `name`'s cylinder (the gizmo and G / R / S move it; the overlay draws it orange)."""
    ob = objects().get(name)
    if ob is None:
        return False
    from . import toolbar as TB
    TB.select_object(context, ob, extend=extend)
    overlay.invalidate()
    return True


def picked():
    """The names of the guides whose cylinders are selected."""
    return sorted(n for n, ob in objects().items() if ob.select_get())


def _matrix(g, sz=1.0, hp=0.0):
    """The cylinder object's matrix: its origin at hp along the axis (pivot)."""
    R = np.asarray(g['R'], float)              # rows ex, ey, ez = the object's axes (columns)
    at = np.asarray(g['o'], float) + R[2] * hp
    M = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            M[i][j] = R[j][i]
        M[i][3] = float(at[i]) * MM
    a, b = GS.half(g)
    return M @ Matrix.Diagonal((a * MM, b * MM, sz, 1.0))


MIN_SCALE = 1e-6       # m: an axis of a cylinder shorter than this is scaled to nothing (_read)


def _read(ob, g0):
    """The guide as the object now holds it, from the guide it was made from (g0: its h0, h1, points)."""
    M = np.array(ob.matrix_world)
    A = M[:3, :3]
    sx, sy, sz = (float(np.linalg.norm(A[:, k])) for k in range(3))
    if min(sx, sy, sz) < MIN_SCALE or not np.all(np.isfinite(M)):
        # scaled to nothing (S 0, or one axis 0): the guide as it was, never a NaN written into the pattern (Fable
        # 2026-12-11 A-3)
        return dict(g0)
    ex, ey = A[:, 0] / sx, A[:, 1] / sy
    ez = np.cross(ex, ey)
    ez /= np.linalg.norm(ez)
    ey = np.cross(ez, ex)
    if np.dot(ez, A[:, 2]) < 0:                # a negative scale: keep the frame right-handed, the axis as drawn
        ez, ex = -ez, -ex
    k = sz / max(float(ob.get('ac9_sz', 1.0)), 1e-9)   # the length's scale since the object was made
    hp = float(ob.get('ac9_hp', 0.0))         # the origin's place along the axis (pivot): o is hp behind it
    g = dict(g0)
    if hp == 0.0:
        g['o'] = [round(float(v) / MM, 3) for v in M[:3, 3]]
    else:
        g['o'] = [round(float(v) / MM - hp * float(e), 3) for v, e in zip(M[:3, 3], ez)]
    g['R'] = [[round(float(v), 6) for v in row] for row in (ex, ey, ez)]
    if GS.is_box(g0):
        g['r'], g['ry'] = round(sx / MM, 3), round(sy / MM, 3)
    else:
        g['r'] = round(0.5 * (sx + sy) / MM, 3)
    g['h0'], g['h1'] = round(hp + (g0['h0'] - hp) * k, 3), round(hp + (g0['h1'] - hp) * k, 3)
    g['points'] = [dict(p, h=round(hp + (p['h'] - hp) * k, 3)) for p in g0.get('points', [])]
    if 'full' in g0:
        # the arm's full axis moves with it, rigidly (core/measure.py, dress.py read it)
        R0, R1 = np.asarray(g0['R'], float), np.asarray(g['R'], float)
        Q = R1.T @ R0                          # world rotation old -> new
        o0, o1 = np.asarray(g0['o'], float), np.asarray(g['o'], float)
        g['full'] = {'o': [round(float(v), 3) for v in Q @ (np.asarray(g0['full']['o'], float) - o0) + o1],
                     'R': [[round(float(v), 6) for v in row] for row in (np.asarray(g0['full']['R'], float) @ Q.T)]}
    return g


def mirror(g, cx):
    """g's mirror image about the plane x = cx (mm): the frame S R S (ex flipped, ey / ez mirrored), so a point at
    theta on g is at 180 - theta on the mirror image (a 'front' point stays front)."""
    S_ = np.diag([-1.0, 1.0, 1.0])

    def pt(o):
        o = np.asarray(o, float).copy()
        o[0] = 2 * cx - o[0]
        return [round(float(v), 3) for v in o]

    def fr(R):
        R = np.asarray(R, float)
        return [[round(float(v), 6) for v in row] for row in (-(S_ @ R[0]), S_ @ R[1], S_ @ R[2])]
    m = dict(g, o=pt(g['o']), R=fr(g['R']))
    m['points'] = [dict(p, theta=round(((180.0 - p['theta'] + 180.0) % 360.0) - 180.0, 3)) for p in g.get('points', [])]
    if 'full' in g:
        m['full'] = {'o': pt(g['full']['o']), 'R': fr(g['full']['R'])}
    return m


def live():
    """{name: guide} as the objects hold them now (the overlay draws these while editing: the spec is written a
    moment after a move)."""
    return {n: _read(ob, json.loads(ob['ac9_g0'])) for n, ob in objects().items()}


def start(context, spec):
    """Make the guide objects (Edit Guides)."""
    _state['owner'] = store.edit_owner(context)
    coll = bpy.data.collections.get(GUIDE_COLL)
    if coll is None:
        coll = bpy.data.collections.new(GUIDE_COLL)
        context.scene.collection.children.link(coll)
        from . import view_setup
        view_setup.refresh(context)
    coll['ac9_guide_scene'] = context.scene
    coll['ac9_guide_text'] = store.text(context)
    _lock_others(context, coll)
    return _make(coll, spec)


LOCK = 'ac9_guide_lock'      # on an object made unselectable while editing guides (_lock_others)


def _lock_others(context, coll):
    """The scene's other objects made unselectable while editing (user 2026-12-11: a click on the body picked it and
    the gizmo moved the body, not a guide). Each one marked (LOCK, a saved file keeps it): Done gives back the marked
    ones, and a file or undo step with the mark but no edit gives them back too (unlock_stray: the collection deleted,
    an object renamed, Fable 2026-12-11 A-4)."""
    for ob in context.scene.objects:
        if not ob.hide_select and ob.name not in coll.objects and PROP not in ob:
            ob.hide_select = True
            ob[LOCK] = 1


def _unlock_others(coll=None):   # noqa: ARG001 -- coll kept for the callers
    for ob in bpy.data.objects:
        if LOCK in ob:
            ob.hide_select = False
            del ob[LOCK]


def unlock_stray():
    """The objects locked for an edit that is no longer on given back (a flag only: no datablock changes, safe in a
    handler)."""
    if not editing():
        _unlock_others()


def _make(coll, spec):
    made = []
    # an empty mesh each: its edges showed the far side through the body (2026-12-12), its points alone were black dots
    # (user 2026-12-24). The overlay draws the guide, pick() finds it, the object only carries its place and size
    for name, g in spec.get('guides', {}).items():
        hp = pivot(name, g)
        ob = bpy.data.objects.new("Guide_" + name, bpy.data.meshes.new("Guide_" + name))
        ob[PROP] = name
        ob['ac9_sz'] = 1.0
        ob['ac9_hp'] = hp
        ob['ac9_g0'] = json.dumps(g)
        ob.display_type = 'WIRE'
        ob.show_in_front = True
        ob.matrix_world = _matrix(g, hp=hp)
        coll.objects.link(ob)
        made.append(name)
    # the names made, kept on the collection (a saved file keeps them): a cylinder gone from here was deleted in the
    # 3D view (X), and its guide goes too at the next write by an operator
    coll['ac9_guide_made'] = json.dumps(sorted(made))
    _state['mat'] = {n: tuple(map(tuple, ob.matrix_world)) for n, ob in objects().items()}
    return made


def _deleted(obs):
    """The guides whose cylinders were made and are gone now (deleted in the 3D view)."""
    coll = bpy.data.collections.get(GUIDE_COLL)
    if coll is None:
        return []
    try:
        made = json.loads(coll.get('ac9_guide_made', '[]'))
    except ValueError:
        return []
    return [n for n in made if n not in obs]


def _write(context, deleted=False):
    """The cylinders written to the spec. deleted (an operator, not the timer): the guides of cylinders deleted in the
    3D view removed too, with their partners as Remove Guide does; those pieces are placed round stay, and why goes to
    _state['kept']. The pattern changed by another operation since the edit began (a piece placed meanwhile) is no
    reason to refuse: the guides are written on the pattern as it is now (user 2026-12-11: Done could not be left)."""
    owner = _state['owner']
    if owner is None:
        _guide_history()
        owner = _state['owner']
    if owner is None:
        raise store.EditChanged("Start Edit Guides again before saving")
    owner.require(context, content=False)       # another scene or document: still refused
    owner = _state['owner'] = store.edit_owner(context)
    spec, _ = store.get(context)
    obs = objects()
    gone = _deleted(obs) if deleted else []
    if spec is None or not (obs or gone):
        return False
    sp = S.loads(S.dumps(spec))
    for name, ob in obs.items():
        sp.setdefault('guides', {})[name] = _read(ob, json.loads(ob['ac9_g0']))
    if gone:
        from . import guide_add as GA
        kept = []
        for name in gone:
            if name in sp.get('guides', {}):
                _keys, why = GA.remove(sp, name)
                if why:
                    kept.append(why)
        _state['kept'] = kept
    if json.dumps(sp.get('guides'), sort_keys=True) == json.dumps(spec.get('guides'), sort_keys=True) \
            and json.dumps(sp.get('body'), sort_keys=True) == json.dumps(spec.get('body'), sort_keys=True):
        return False
    _state['owner'], note = store.commit(context, sp, owner=owner)
    if note:
        MSG.set_status(context.scene.ac9_cloth_sim, note)
    overlay.invalidate()
    return True


def _remember_on_body(context):
    """The garment's guides kept on the body set, when they were found on that body (not guides of another body
    carried over). Once, at Done: the drags write the spec from a timer, which does not read the body."""
    from . import placement as PL
    return PL.remember_body_default(context, store.get(context)[0])


def finish(context):
    """Done: the spec written, the cylinders removed, the placed objects made again on the new guides. The guides
    corrected here become the body's default too, for the next garment started on it (user 2026-11-28 b-2: other
    garments already there keep theirs)."""
    _state['kept'] = []
    _write(context, deleted=True)
    _remember_on_body(context)
    coll = bpy.data.collections.get(GUIDE_COLL)
    # every object of the edit, copies made with Blender's Shift+D too (Fable 2026-12-11 A-6: one left kept the edit on)
    names = {ob.name for ob in objects().values()} | ({ob.name for ob in coll.objects} if coll is not None else set())
    for n in sorted(names):
        ob = bpy.data.objects.get(n)
        if ob is None:
            continue
        me = ob.data
        bpy.data.objects.remove(ob)
        if me is not None and getattr(me, 'users', 1) == 0:
            bpy.data.meshes.remove(me)
    _unlock_others(coll)
    if coll is not None:
        for k in ('ac9_guide_made', 'ac9_guide_tool'):
            if k in coll:
                del coll[k]
        if not coll.objects:
            bpy.data.collections.remove(coll)
    _state['mat'] = {}
    spec, _ = store.get(context)
    obs = PLV.objects(spec)
    # which placed pieces were hidden (after a Dress, user b-3): made again, they stay hidden
    hidden = sorted(n for n, o in obs.items() if o.hide_get())
    _state['owner'] = None
    return sorted(obs), hidden


@bpy.app.handlers.persistent         # kept when a file is opened (a plain handler is dropped then, 2026-10-14)
def _mirror_moved(scene):
    """The depsgraph handler: a moved guide of a pair moves its partner as its mirror image."""
    owner = _state['owner']
    if _state['busy'] or owner is None or scene.session_uid != owner.scene:
        return
    obs = objects()
    if not obs:
        return
    props = scene.ac9_cloth_sim
    moved = [n for n, ob in obs.items() if _state['mat'].get(n) != tuple(map(tuple, ob.matrix_world))]
    if not moved:
        return
    _state['busy'] = True
    try:
        if props.guide_mirror:
            done = set()
            g0s = {k: json.loads(ob['ac9_g0']) for k, ob in obs.items()}
            for n in moved:
                p = GK.partner(g0s, n)
                if p is None or p not in obs or n in done:
                    continue
                # the body's center kept with the guides (not the torso cylinder: it may be gone or moved)
                cx = PLV.center_x(store.get(bpy.context)[0] or {})
                g = _read(obs[n], json.loads(obs[n]['ac9_g0']))
                # the partner takes the mirror image's shape only: what it is (its side, its partner, the bones it
                # is measured from) stays its own (a mirror of the whole dict made the right guide say it was the left)
                m = {**{k: v for k, v in g0s[p].items() if k not in GK.SHAPE_KEYS}, **GK.shape_of(mirror(g, cx))}
                pob = obs[p]
                # the partner becomes the mirror image: its cylinder made again at the mirror's length
                hp = pivot(p, m)
                pob['ac9_sz'] = 1.0
                pob['ac9_hp'] = hp
                pob['ac9_g0'] = json.dumps(m)
                pob.matrix_world = _matrix(m, hp=hp)
                done |= {n, p}
        _state['mat'] = {n: tuple(map(tuple, ob.matrix_world)) for n, ob in obs.items()}
    finally:
        _state['busy'] = False
    _state['dirty'] = True
    if not bpy.app.timers.is_registered(_flush):
        bpy.app.timers.register(_flush, first_interval=WRITE_S)


def _flush():
    if not _state['dirty']:
        return None
    _state['dirty'] = False
    try:
        _write(bpy.context)
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:
                if a.type == 'VIEW_3D':
                    a.tag_redraw()
    except store.EditChanged as exc:
        MSG.set_status(bpy.context.scene.ac9_cloth_sim, str(exc))
    return None


@bpy.app.handlers.persistent
def _guide_history(*_args):
    """Drop old delayed work; restore a saved edit session only for its recorded document."""
    if bpy.app.timers.is_registered(_flush):
        bpy.app.timers.unregister(_flush)
    _state.update(dirty=False, busy=False, owner=None, mat={})
    unlock_stray()
    coll = bpy.data.collections.get(GUIDE_COLL)
    if (coll is not None and coll.get('ac9_guide_scene') == bpy.context.scene
            and coll.get('ac9_guide_text') == store.text(bpy.context)
            and store.text(bpy.context) is not None):
        _state['owner'] = store.edit_owner(bpy.context)
        _state['mat'] = {n: tuple(map(tuple, ob.matrix_world)) for n, ob in objects().items()}


def _restore_session():
    if _state['owner'] is None:
        _guide_history()
    return None


class AC9_OT_SimEditGuides(bpy.types.Operator):
    """Edit the placement guides by hand: click a cylinder to pick it (orange), move and turn it with the gizmo, set
    its thickness and length in the Tool tab. With Mirror on, a left / right pair follows as its mirror image (light
    orange). Done puts the adjusted shapes back on the new guides"""
    bl_idname = "ac9_cloth_sim.edit_guides"
    bl_label = "Edit Guides"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if editing():
            return True             # Done always (Fable 2026-12-11 A-8: the locks must be given back)
        spec = store.get(context)[0]
        if spec is None:
            cls.poll_message_set(tx("No pattern yet: Import BOM, or draw a piece"))
            return False
        return True                 # no guides yet is fine: guides are added in the edit (user 2026-12-11)

    def execute(self, context):
        spec, _ = store.get(context)
        if editing():
            back = _tool_before(context)
            try:
                had, hidden = finish(context)
            except store.EditChanged as exc:
                self.report({'WARNING'}, MSG.exception_message(exc))
                return {'CANCELLED'}
            from . import dress as D
            sp = store.get(context)[0]
            rebuilt = False
            had = only_changed(sp, had)
            if had:
                # dressed with pieces put back by a Reset: those alone again, not every piece's over the garment
                # (Fable docs/reviews/REVIEW_fable_move_by_hand_unified_2026-10-22.md §1-e)
                try:
                    with PB.operation(context) as preparation:
                        res = D.prepare(context, context.scene.ac9_cloth_sim.sim_mm, shapes_only=True, placed_only=True, preparation=preparation)
                        g = D.garment(sp)
                        from . import placement
                        placement.replace_prepared(context, sp, res, reset=had,
                                                   only=set(had) if D.has_result(g) else None)
                        for n, ob in PLV.objects(sp).items():
                            if n in hidden:
                                ob.hide_set(True)
                        rebuilt = True
                except ValueError as exc:
                    self.report({'WARNING'}, MSG.exception_message(exc))
            _use_tool(context, back)
            for why in _state['kept']:
                self.report({'WARNING'}, why)
            self.report({'INFO'}, MSG.message("Guides written") + (MSG.message("; adjusted shapes made again on them") if rebuilt else ""))
            return {'FINISHED'}
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        from . import toolbar as TB
        was = TB.active_tool(context)
        spec = keep_center(context, spec)
        _state['g_start'] = json.dumps(spec.get('guides') or {})     # Done makes again only what is on a changed one
        made = start(context, spec)
        if was != TB.WHOLE_PIECES_ID and _use_tool(context, TB.WHOLE_PIECES_ID):
            # Whole Pieces while editing: its gizmo moves the picked guide (user 2026-12-11: with 3D Placement on,
            # no gizmo showed); the tool before is set again at Done
            bpy.data.collections[GUIDE_COLL]['ac9_guide_tool'] = was or ''
        from . import selection as SEL
        SEL.deselect_all(context)
        self.report({'INFO'}, MSG.message("{0} guides: click one to pick it, move it with the gizmo, then Done", len(made)))
        return {'FINISHED'}


def only_changed(spec, names):
    """Of the placed pieces `names`, those round a guide changed since Edit Guides began (Fable 2026-12-11 A-9: every
    placed piece was made again at each Done). All of them when the start is not known (a file opened mid-edit)."""
    g0 = _state.get('g_start')
    if g0 is None:
        return names
    _state['g_start'] = None
    before, now = json.loads(g0), json.loads(json.dumps(spec.get('guides') or {}))
    changed = {k for k in set(before) | set(now) if before.get(k) != now.get(k)}
    pl, _ = S.mirror_twins(spec)
    return [n for n in names if (pl.get(n) or {}).get('guide') in changed]


def _tool_before(context):
    """The tool to set again at Done: the one before Edit Guides, when Whole Pieces (set by the edit) is still on."""
    from . import toolbar as TB
    coll = bpy.data.collections.get(GUIDE_COLL)
    was = coll.get('ac9_guide_tool', '') if coll is not None else ''
    return was if was and TB.active_tool(context) == TB.WHOLE_PIECES_ID else ''


def _use_tool(context, idname):
    """The 3D views' tool set to idname (an AC9 tool only while the pattern tools are shown). True when set."""
    from . import toolbar as TB
    if not idname or (idname in TB.ALL_TOOL_IDS and not context.scene.ac9_cloth_sim.pattern_tools):
        return False
    area = context.area if context.area is not None and context.area.type == 'VIEW_3D' else next(
        (a for a in context.screen.areas if a.type == 'VIEW_3D'), None) if context.screen else None
    if area is None:
        return False
    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
    try:
        with context.temp_override(area=area, region=region):
            bpy.ops.wm.tool_set_by_id(name=idname, space_type='VIEW_3D')
    except Exception:                               # noqa: BLE001 -- a tool not registered: the edit goes on
        return False
    return True


# ---------------------------------------------------------------- the picked guide in the Tool tab (user 2026-12-11)

def _change(context, fn, pick=None):
    """The cylinders written to the spec, fn(spec copy) -> why not ('' when done) applied, the cylinders made again
    from the result, `pick` (a guide name) picked. Returns why not."""
    _state['kept'] = []
    try:
        _write(context, deleted=True)
        owner = _state['owner']
        spec = store.get(context)[0]
        sp = S.loads(S.dumps(spec))
        why = fn(sp)
        if why:
            return why
        _state['owner'], note = store.commit(context, sp, owner=owner)
    except store.EditChanged as exc:        # another scene or document: said, not an error window (Fable A-8)
        return MSG.exception_message(exc)
    if note:
        MSG.set_status(context.scene.ac9_cloth_sim, note)
    coll = bpy.data.collections.get(GUIDE_COLL)
    for ob in list(objects().values()):
        me = ob.data
        bpy.data.objects.remove(ob)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)
    _make(coll, store.get(context)[0])
    _state['mat'] = {n: tuple(map(tuple, ob.matrix_world)) for n, ob in objects().items()}
    if pick is not None:
        select(context, pick)
    overlay.invalidate()
    return ''


def pair_of(gs, name):
    """[name, its partner] (only name when it has none)."""
    return [name] + [p for p in [GK.partner(gs, name)] if p is not None]


def _follow(spec, moves):
    """What names a guide by its key follows moves {old key: new}: the pieces placed round it, the seams pulled round
    it (core/seam_path; two guides may have traded keys, so a key left behind would name the other: Fable 2026-12-24)."""
    for at in list((spec.get('placement') or {}).values()) + [sm.get('path') or {} for sm in spec.get('seams') or ()]:
        if at.get('guide') in moves:
            at['guide'] = moves[at['guide']]


def _relabel(spec, new):
    """core/guide_kind.relabel on the spec, what names the guides following."""
    _follow(spec, GK.relabel(spec['guides'], new))


def rename(spec, name, new):
    """Guide `name` (and its partner) named `new` in spec (in place). Of the part 'other' the number is counted among
    the guides of one name: the first free one. Returns why not, or ''."""
    gs = spec.get('guides') or {}
    new = (new or '').strip()
    if name not in gs or GK.is_auto(name):
        return MSG.message("Fixed on a guide found on the Body: duplicate it to change this")
    g, keys = gs[name], pair_of(gs, name)
    if new == GK.shown_name(name, g):
        return ''
    part, no = GK.part(name, g), GK.part_no(name, g)
    if part == 'other':
        no = GK.next_no(gs, part, new, {GK.side(k, gs[k]) for k in keys}, skip=keys)
    for k in keys:
        sd = GK.side(k, gs[k])
        why = 'empty' if not new else GK.valid_name(new + (f"_{no}" if no > 1 else "") + (f"_{sd}" if sd else ""))
        if why:
            return MSG.message("{0} cannot be a guide's name ({1})", new, why)
    _relabel(spec, {k: (new, part, no) for k in keys})
    return ''


def set_part(spec, name, part):
    """Guide `name` (and its partner) made the body's `part` (core/guide_kind.PARTS), with its first free number."""
    gs = spec.get('guides') or {}
    if name not in gs or GK.is_auto(name):
        return MSG.message("Fixed on a guide found on the Body: duplicate it to change this")
    if part == GK.part(name, gs[name]):
        return ''
    keys, shown = pair_of(gs, name), GK.shown_name(name, gs[name])
    no = GK.next_no(gs, part, shown, {GK.side(k, gs[k]) for k in keys}, skip=keys)
    _relabel(spec, {k: (shown, part, no) for k in keys})
    return ''


def set_part_no(spec, name, no):
    """Guide `name` (and its partner) given number `no`, the guide that has it taking the old one (user 2026-12-24)."""
    gs = spec.get('guides') or {}
    if name not in gs or GK.is_auto(name):
        return MSG.message("Fixed on a guide found on the Body: duplicate it to change this")
    new = GK.renumber(gs, name, int(no))
    if new is None:
        return MSG.message("Number {0} belongs to a guide found on the Body: it cannot be exchanged", int(no))
    _relabel(spec, {k: (GK.shown_name(k, gs[k]), GK.part(k, gs[k]), n) for k, n in new.items()})
    return ''


def make_pair(spec, name):
    """Guide `name`'s mirror image about the body's center added as its partner; the two share its name, part and
    number (the first free one when the other side has it), each with the side it is on. Returns (the new key, why
    not)."""
    gs = spec.get('guides') or {}
    g = gs.get(name)
    if g is None or GK.is_auto(name) or GK.partner(gs, name) is not None:
        return None, MSG.message("{0} already has a partner", name)
    cx = PLV.center_x(spec)
    if abs(float(g['o'][0]) - cx) < 1.0 and abs(float(np.asarray(g['R'])[2][0])) < 1e-3:
        return None, MSG.message("{0} lies on the center: its mirror image is itself", name)
    side = 'L' if float(g['o'][0]) > cx else 'R'
    other = 'R' if side == 'L' else 'L'
    shown, part, no = GK.shown_name(name, g), GK.part(name, g), GK.part_no(name, g)
    rest = {k: v for k, v in gs.items() if k != name}
    if any(GK.find(rest, (part, shown if part == 'other' else '', no, sd)) for sd in ('L', 'R')):
        no = GK.next_no(rest, part, shown, ('L', 'R'))
    k1 = GK.key_of(shown, no, side, rest)
    k2 = GK.key_of(shown, no, other, dict(rest, **{k1: None}))
    m = {**{k: v for k, v in g.items() if k not in GK.SHAPE_KEYS}, **GK.shape_of(mirror(g, cx))}
    del gs[name]
    gs[k1] = GK.labeled(dict(g, side=side, mirror=k2), k1, shown, part, no)
    gs[k2] = GK.labeled(dict(m, side=other, mirror=k1), k2, shown, part, no)
    for k in (k1, k2):
        gs[k].pop('trim', None)         # a new pair: Trim Guides at Center on from the start (user 2026-12-17)
    _follow(spec, {name: k1})
    return k1, ''


def unpair(spec, name):
    """Guide `name` and its partner set apart, in place: each keeps its shape, name, part, number and side (user
    2026-12-24). Not while a pair of pieces is placed on both sides of them: the mirrored piece finds its guide by the
    partner, and would jump to the other's. Returns why not, or ''."""
    gs = spec.get('guides') or {}
    if name not in gs or GK.partner(gs, name) is None:
        return MSG.message("Works on a pair of guides")
    if GK.is_auto(name):
        return MSG.message("Fixed on a guide found on the Body: duplicate it to change this")
    keys = pair_of(gs, name)
    before = {n: p.get('guide') for n, p in S.mirror_twins(spec)[0].items()}
    for k in keys:
        gs[k] = {x: v for x, v in gs[k].items() if x not in ('mirror', 'trim')}
    after = {n: p.get('guide') for n, p in S.mirror_twins(spec)[0].items()}
    on = sorted(n for n in after if after[n] != before.get(n))
    if on:
        return MSG.message("Mirrored pieces are placed round {0}: {1}. Unplace them or place them round another guide "
                           "first", " / ".join(keys), ", ".join(on[:4]) + (" ..." if len(on) > 4 else ""))
    return ''


def _in_place(fn):
    """fn(spec copy) -> why not, written with the cylinders kept (a field's set: no operator, so no datablock is made or
    freed): each cylinder takes its guide's key and attributes. For what changes no shape."""
    if len(picked()) != 1:
        return
    context = bpy.context
    context.view_layer.update()         # a size set just before (a script): its matrix, and the partner's
    try:
        _write(context)
    except store.EditChanged as exc:    # another scene or document: said, not an error window (as _change)
        MSG.set_status(context.scene.ac9_cloth_sim, MSG.exception_message(exc))
        return
    sp = S.loads(S.dumps(store.get(context)[0]))
    for k, g in sp['guides'].items():
        g['_was'] = k                   # the key it had: two guides may trade theirs
    why = fn(sp)
    if why:
        MSG.set_status(context.scene.ac9_cloth_sim, why)
        return
    now = {g.pop('_was'): k for k, g in sp['guides'].items()}
    _state['owner'], note = store.commit(context, sp, owner=_state['owner'])
    obs = objects()
    for old, ob in obs.items():
        if now[old] != old:
            ob.name = "Guide_~" + old   # out of the way of another that takes its name
    for old, ob in obs.items():
        g, g0 = sp['guides'][now[old]], json.loads(ob['ac9_g0'])
        ob['ac9_g0'] = json.dumps({**{k: v for k, v in g.items() if k not in GK.SHAPE_KEYS}, **GK.shape_of(g0)})
        if now[old] != old:
            ob[PROP] = now[old]
            ob.name = "Guide_" + now[old]
    coll = bpy.data.collections.get(GUIDE_COLL)
    if coll is not None and 'ac9_guide_made' in coll:
        coll['ac9_guide_made'] = json.dumps(sorted(now.get(k, k) for k in json.loads(coll['ac9_guide_made'])))
    _state['mat'] = {k: tuple(map(tuple, ob.matrix_world)) for k, ob in objects().items()}
    overlay.invalidate()
    if note:
        MSG.set_status(context.scene.ac9_cloth_sim, note)


def _picked_attrs():
    """(key, its guide as its cylinder carries it), or ('', None)."""
    n = picked()
    return (n[0], json.loads(objects()[n[0]]['ac9_g0'])) if len(n) == 1 else ('', None)


def _get_name(self):
    k, g = _picked_attrs()
    return GK.shown_name(k, g) if g is not None else ''


def _set_name(self, value):
    if value != _get_name(self):
        _in_place(lambda sp: rename(sp, picked()[0], value))


def _get_part(self):
    k, g = _picked_attrs()
    return GK.PARTS.index(GK.part(k, g) if g is not None else 'other')


def _set_part(self, value):
    if value != _get_part(self):
        _in_place(lambda sp: set_part(sp, picked()[0], GK.PARTS[value]))


def _get_part_no(self):
    k, g = _picked_attrs()
    return GK.part_no(k, g) if g is not None else 1


def _set_part_no(self, value):
    if value != _get_part_no(self):
        _in_place(lambda sp: set_part_no(sp, picked()[0], value))


def _get_trim(self):
    n = picked()
    return len(n) == 1 and trim_status(bpy.context, n[0])['state'] not in ('off', 'no_pair', 'box')


def _set_trim(self, value):
    if value != _get_trim(self):
        _in_place(lambda sp: set_trim(sp, picked()[0], value))


def _picked_ob():
    n = picked()
    return objects()[n[0]] if len(n) == 1 else None


def _get_radius(self):
    ob = _picked_ob()
    return 0.0 if ob is None else 0.5 * (abs(ob.scale.x) + abs(ob.scale.y))


def _set_radius(self, value):
    ob = _picked_ob()
    if ob is not None and value > 0:
        ob.scale.x = ob.scale.y = value


def _get_width(self):
    ob = _picked_ob()
    return 0.0 if ob is None else 2.0 * abs(ob.scale.x)


def _set_width(self, value):
    ob = _picked_ob()
    if ob is not None and value > 0:
        ob.scale.x = 0.5 * value


def _get_depth(self):
    ob = _picked_ob()
    return 0.0 if ob is None else 2.0 * abs(ob.scale.y)


def _set_depth(self, value):
    ob = _picked_ob()
    if ob is not None and value > 0:
        ob.scale.y = 0.5 * value


def _get_length(self):
    ob = _picked_ob()
    if ob is None:
        return 0.0
    g0 = json.loads(ob['ac9_g0'])
    return (g0['h1'] - g0['h0']) * MM * abs(ob.scale.z) / max(float(ob.get('ac9_sz', 1.0)), 1e-9)


def _set_length(self, value):
    """The length from the cylinder's origin: a pair's root (the shoulder) stays, the middle of the others."""
    ob = _picked_ob()
    if ob is None or value <= 0:
        return
    g0 = json.loads(ob['ac9_g0'])
    ob.scale.z = float(ob.get('ac9_sz', 1.0)) * value / max((g0['h1'] - g0['h0']) * MM, 1e-9)


# translation_context: not class annotations, so i18n.own_context() does not reach them -- Blender's own words won
# (Depth would read as the depth buffer's word; Fable 2026-12-11 A-10)
PART_NAMES = {'torso': "Torso", 'neck': "Neck Area", 'head': "Head", 'arm': "Arm", 'leg': "Leg", 'tail': "Tail",
              'wing': "Wing", 'other': "Other"}


def ident_text(ident):
    """core/guide_kind.ident as shown, the side last as bones are named (user 2026-12-24): "Arm · 2 · Left"."""
    part, name, no, side = ident
    what = name if part == 'other' else tx(PART_NAMES[part])
    if not side:
        return tx("{0} · {1}", what, no)
    return tx("{0} · {1} · {2}", what, no, tx("Left") if side == 'L' else tx("Right"))


PROPS = {
    'ac9_guide_name': bpy.props.StringProperty(
        name="Name", translation_context=CTX, get=_get_name, set=_set_name,
        description="The guide's name (a left / right pair: the name both share, _L and _R added)"),
    'ac9_guide_part': bpy.props.EnumProperty(
        name="Part", translation_context=CTX, get=_get_part, set=_set_part,
        items=[(p, PART_NAMES[p], "") for p in GK.PARTS],
        description="Which part of a body the guide is, told apart by this, its number and its side, not by its name "
                    "(Other: by its name, number and side)"),
    'ac9_guide_no': bpy.props.IntProperty(
        name="Number", translation_context=CTX, get=_get_part_no, set=_set_part_no, min=1, max=999, soft_max=9,
        description="Which one of that part and side it is (Other: of that name), given when it is made. A number "
                    "another guide has is exchanged with it"),
    'ac9_guide_trim': bpy.props.BoolProperty(
        name="Trim Guides at Center", translation_context=CTX, get=_get_trim, set=_set_trim,
        description="Where the pieces of a left and right pair cross the center, keep each to its own side (the guides "
                    "trimmed at the center). On for a pair from the start"),
    'ac9_guide_radius': bpy.props.FloatProperty(
        name="Radius", translation_context=CTX, get=_get_radius, set=_set_radius, subtype='DISTANCE', unit='LENGTH', min=0.001, soft_max=0.5,
        description="How thick the guide is: its radius"),
    'ac9_guide_width': bpy.props.FloatProperty(
        name="Width", translation_context=CTX, get=_get_width, set=_set_width, subtype='DISTANCE', unit='LENGTH', min=0.002, soft_max=1.0,
        description="The box's width (along its own x)"),
    'ac9_guide_depth': bpy.props.FloatProperty(
        name="Depth", translation_context=CTX, get=_get_depth, set=_set_depth, subtype='DISTANCE', unit='LENGTH', min=0.002, soft_max=1.0,
        description="The box's depth (along its own y)"),
    'ac9_guide_length': bpy.props.FloatProperty(
        name="Length", translation_context=CTX, get=_get_length, set=_set_length, subtype='DISTANCE', unit='LENGTH', min=0.005, soft_max=2.0,
        description="How long the guide is, from its root (a pair) or its middle (the others)"),
}


def draw_tool_tab(layout, context):
    """The picked guide: its name, radius and length, Remove and Make a Pair."""
    n = picked()
    if not n:
        return
    if len(n) > 1:
        layout.label(text=tx("{0} guides picked", len(n)), icon='INFO')
        return
    from . import tool_tab as TT
    name = n[0]
    sc = context.scene
    g = live()[name]
    auto = GK.is_auto(name)
    # which one is picked, first: the fields under it are shared by a left / right pair (user 2026-12-24)
    title = tx("{0} (found on the Body)", name) if auto else name
    row = layout.row(align=True)
    row.label(text=title, translate=False,
              icon='MESH_CUBE' if GS.is_box(g) else 'MESH_CYLINDER')
    sub = row.row(align=True)
    sub.alignment = 'RIGHT'
    sub.label(text=ident_text(GK.ident(name, g)), translate=False)
    if auto:
        TT.info_mark(row, 'guide_auto')
    # what it is: on every guide, grayed on the six (one mark, on the first row: user 2026-12-24)
    col = layout.column()
    col.use_property_split = True
    col.use_property_decorate = False
    col.enabled = not auto
    col.prop(sc, "ac9_guide_name")
    col.prop(sc, "ac9_guide_part")
    col.prop(sc, "ac9_guide_no")
    # a cylinder (pieces wrap round it) or a box (each face a floor to lay a piece on), user 2026-12-11
    split = col.split(factor=0.4, align=True)       # lined up with the fields
    sub = split.row()
    sub.alignment = 'RIGHT'
    sub.label(text_ctxt=CTX, text="Shape")
    row = split.row(align=True)
    op = row.operator("ac9_cloth_sim.guide_set_shape", text="Cylinder", text_ctxt=CTX, icon='MESH_CYLINDER',
                      depress=not GS.is_box(g))
    op.shape = GS.CYLINDER
    op = row.operator("ac9_cloth_sim.guide_set_shape", text="Box", text_ctxt=CTX, icon='MESH_CUBE',
                      depress=GS.is_box(g))
    op.shape = GS.BOX
    col = layout.column()
    col.use_property_split = True
    col.use_property_decorate = False
    if GS.is_box(g):
        col.prop(sc, "ac9_guide_width")
        col.prop(sc, "ac9_guide_depth")
        col.prop(sc, "ac9_guide_length", text="Height")
    else:
        col.prop(sc, "ac9_guide_radius")
        col.prop(sc, "ac9_guide_length")
    # on every guide, grayed where it cannot work; the mark outside the gray (docs/design/DESIGN_ui_rules_2026-12-17.md)
    st = trim_status(context, name)
    row = col.row(align=True)
    sub = row.row(align=True)
    sub.use_property_split = False          # the whole width: its label is long
    sub.enabled = st['state'] not in ('no_pair', 'box')
    sub.prop(sc, "ac9_guide_trim")
    if st['state'] not in ('on', 'off'):    # grayed, or on and not working (rule 2, user 2026-12-24)
        row.operator("ac9_cloth_sim.guide_trim_info", text="", emboss=False, icon='INFO')
    # two to a row (more are cut off in a narrow sidebar), those of every guide first (user 2026-12-24)
    flow = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
    flow.operator("ac9_cloth_sim.guide_duplicate", icon='DUPLICATE')
    flow.operator("ac9_cloth_sim.guide_remove_picked", icon='X')
    flow.operator("ac9_cloth_sim.guide_make_pair", icon='MOD_MIRROR')
    flow.operator("ac9_cloth_sim.guide_unpair", icon='UNLINKED')
    flow.operator("ac9_cloth_sim.guide_center", icon='ANCHOR_CENTER')


def trim_status(context, name):
    """core/guide_kind.split_status for guide `name` as it is now (live, the guides being edited), about the body's
    center plane as the 3D placement takes it (placed_view.center_x)."""
    return GK.split_status(live(), name, PLV.center_x(store.get(context)[0] or {}))


def trim_note(st, tx=tx):
    """The info mark's tooltip (tx: i18n.tip for a tooltip) for a split_status: why the guides are not trimmed, with the
    next step or the value and its limit (docs/design/DESIGN_ui_rules_2026-12-17.md §3)."""
    s = st['state']
    if s in ('on', 'off'):
        return ""                           # as asked: no mark
    if s in ('no_pair', 'box'):
        return tx("Works on a pair of cylinder guides")
    def two(v, lim):
        # whole numbers, unless that shows the value as its own limit (Fable 2026-12-18: "30° (up to 30°)")
        return (round(v), round(lim)) if round(v) != round(lim) else (round(v, 1), round(lim, 1))
    if s == 'tilt':
        return tx("Not trimmed: tilt {0}° (up to {1}°)", *two(st['value'], st['limit']))
    if s == 'side':
        return tx("Not trimmed: the two guides are on the same side of the center")
    if s == 'place':
        return tx("Not trimmed: left and right positions differ by {0} mm (up to {1} mm)", *two(st['value'], st['limit']))
    if s == 'radius':
        return tx("Not trimmed: left and right radii differ by {0} mm (up to {1} mm)", *two(st['value'], st['limit']))
    return tx("Not trimmed: left and right tilts differ by {0}° (up to {1}°)", *two(st['value'], st['limit']))


def set_trim(spec, name, on):
    """"Trim Guides at Center" on guide `name` and its partner, in place (always both: either one off is off, and the
    same answer comes from either, Fable 2026-12-17). On is the absence of the key. Returns why not, or ''."""
    gs = spec.get('guides') or {}
    p = GK.partner(gs, name)
    if name not in gs or p is None:
        return MSG.message("Works on a pair of cylinder guides")
    for k in (name, p):
        g = dict(gs[k])
        if on:
            g.pop('trim', None)
        else:
            g['trim'] = False
        gs[k] = g
    return ''


class AC9_OT_SimGuideTrimInfo(bpy.types.Operator):
    """Why Trim Guides at Center does not work on this guide"""
    bl_idname = "ac9_cloth_sim.guide_trim_info"
    bl_label = "Trim Guides at Center"
    bl_options = {'INTERNAL'}

    @classmethod
    def description(cls, context, props):
        n = picked()
        if len(n) != 1 or n[0] not in live():
            return ""
        from .i18n import tip
        return trim_note(trim_status(context, n[0]), tip)

    def execute(self, context):
        return {'CANCELLED'}           # the mark only says; its tooltip is the point


class AC9_OT_SimGuideRemovePicked(bpy.types.Operator):
    """Remove the picked guide and its left / right partner (the six found on the Body too: Rebuild Auto Guides
    makes those again). Not while pieces are placed round them"""
    bl_idname = "ac9_cloth_sim.guide_remove_picked"
    bl_label = "Remove Guide"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return editing() and len(picked()) == 1

    def execute(self, context):
        from . import guide_add as GA
        name = picked()[0]
        out = {}

        def fn(sp):
            keys, why = GA.remove(sp, name)
            out['keys'] = keys
            return why
        why = _change(context, fn)
        if why:
            self.report({'WARNING'}, why)
            return {'CANCELLED'}
        self.report({'INFO'}, MSG.message("Guide {0} removed", ", ".join(out['keys'])))
        return {'FINISHED'}


class AC9_OT_SimGuideMakePair(bpy.types.Operator):
    """Add the picked guide's mirror image on the other side of the body as its partner (named _L / _R); the two then
    move together with L/R together on"""
    bl_idname = "ac9_cloth_sim.guide_make_pair"
    bl_label = "Make a Pair"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not editing() or len(picked()) != 1:
            return False
        n = picked()[0]
        p = GK.partner(live(), n)
        if p is not None:
            cls.poll_message_set(tx("Already a pair with {0}", p))
            return False
        if GK.is_auto(n):
            cls.poll_message_set(tx("Fixed on a guide found on the Body: duplicate it to change this"))
            return False
        return True

    def execute(self, context):
        name = picked()[0]
        out = {}

        def fn(sp):
            out['key'], why = make_pair(sp, name)
            return why
        why = _change(context, fn)
        if why:
            self.report({'WARNING'}, why)
            return {'CANCELLED'}
        select(context, out['key'])
        self.report({'INFO'}, MSG.message("Pair made: {0}", out['key']))
        return {'FINISHED'}


class AC9_OT_SimGuideUnpair(bpy.types.Operator):
    """Set the picked guide and its left / right partner apart: each stays where it is and is then moved, shaped and
    removed alone"""
    bl_idname = "ac9_cloth_sim.guide_unpair"
    bl_label = "Unpair"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not editing() or len(picked()) != 1:
            return False
        n = picked()[0]
        if GK.is_auto(n):
            cls.poll_message_set(tx("Fixed on a guide found on the Body: duplicate it to change this"))
            return False
        if GK.partner(live(), n) is None:
            cls.poll_message_set(tx("Works on a pair of guides"))
            return False
        return True

    def execute(self, context):
        name = picked()[0]
        why = _change(context, lambda sp: unpair(sp, name), pick=name)
        if why:
            self.report({'WARNING'}, why)
            return {'CANCELLED'}
        return {'FINISHED'}


def centered(g, cx, hp):
    """Guide g moved sideways to the plane x = cx (mm) and its tilt taken away, about its point hp along the axis
    (pivot), which keeps its y and z. The same for every guide, one lying down too: no case told apart (user
    2026-12-24). The end that is higher stays up; its turn about its own axis stays."""
    R = np.asarray(g['R'], float)
    ez = Vector(R[2]).normalized()
    turn = np.array(ez.rotation_difference(Vector((0.0, 0.0, -1.0 if ez.z < 0.0 else 1.0))).to_matrix())
    new = R @ turn.T
    at = np.asarray(g['o'], float) + R[2] * hp
    at[0] = cx
    o = at - new[2] * hp
    r3, r6 = (lambda v: [round(float(x), 3) for x in v]), (lambda m: [[round(float(x), 6) for x in v] for v in m])
    out = dict(g, o=r3(o), R=r6(new))
    if 'full' in g:                         # the arm's full axis goes with it
        out['full'] = {'o': r3(o + turn @ (np.asarray(g['full']['o'], float) - np.asarray(g['o'], float))),
                       'R': r6(np.asarray(g['full']['R'], float) @ turn.T)}
    return out


def keep_center(context, spec):
    """At Edit Guides, a garment from before the body's center was kept with its guides (2026-12-11): kept now, while the
    torso guide it is read from is still where it was found. Without it a moved torso guide was the center: the arms'
    and legs' guides jumped to the other side of it (2026-12-24). A torso guide moved already is left as it is."""
    t = (spec.get('guides') or {}).get('torso')
    if t is None or not spec.get('body') or spec['body'].get('center') is not None:
        return spec
    at = _measured_center(context)
    if at is None or max(abs(float(t['o'][i]) - at[i]) for i in (0, 1)) > 1.0:
        return spec
    sp = S.loads(S.dumps(spec))
    sp['body']['center'] = [float(v) for v in t['o'][:2]]       # the very value read until now: nothing else changes
    store.put(context, sp)
    return store.get(context)[0]


def body_center_x(context, spec):
    """World x (mm) of the body's center for Align to Center: the one kept with the guides; a garment without one
    (keep_center) is measured now (there it is read from the torso guide, the very one that was moved)."""
    at = None if (spec.get('body') or {}).get('center') is not None else _measured_center(context)
    return PLV.center_x(spec) if at is None else at[0]


def _measured_center(context):
    """World mm (x, y) of the center of the body as it is now, as Rebuild Auto Guides finds it; None with no body."""
    ob = context.scene.ac9_cloth_sim.body
    if ob is None or ob.type != 'MESH':
        return None
    from . import placement as PL
    from .core import body_axes as BA
    co, tri = PL.body_arrays(context, ob)
    try:
        return [float(v) for v in BA.guides(BA.Body(co, tri))[0]['torso']['o'][:2]]
    except Exception:                       # not a person standing: as detect() takes it
        return PL.body_center(co)


class AC9_OT_SimGuideCenter(bpy.types.Operator):
    """Move the picked guide sideways to the body's center and stand it straight. Its height, front-back position and
    size stay"""
    bl_idname = "ac9_cloth_sim.guide_center"
    bl_label = "Align to Center"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not editing() or len(picked()) != 1:
            return False
        if GK.partner(live(), picked()[0]) is not None:
            cls.poll_message_set(tx("Works on a guide without a pair"))
            return False
        return True

    def execute(self, context):
        name = picked()[0]

        def fn(sp):
            g = sp['guides'][name]
            sp['guides'][name] = centered(g, body_center_x(context, sp), pivot(name, g))
            return ''
        why = _change(context, fn, pick=name)
        if why:
            self.report({'WARNING'}, why)
            return {'CANCELLED'}
        return {'FINISHED'}


def set_shape(spec, name, shp):
    """Guide `name` (and its partner) made a cylinder or a box, in place. Not while pieces are wrapped round them (a box
    is not wrapped round). Returns why not, or ''."""
    from . import guide_add as GA
    gs = spec.get('guides') or {}
    if name not in gs or GK.is_auto(name):
        return MSG.message("The six found on the Body stay cylinders")
    keys = [name] + [p for p in [GK.partner(gs, name)] if p is not None]
    if shp == GS.BOX:
        pl = spec.get('placement') or {}
        on = sorted(n for k in keys for n in GA.placed_on(spec, k) if not S.is_flat(pl.get(n)))
        if on:
            return MSG.message("Pieces are wrapped round {0}: {1}. A box is not wrapped round: place them elsewhere first",
                               " / ".join(keys), ", ".join(on[:4]))
    for k in keys:
        g = dict(gs[k])
        if shp == GS.BOX:
            g['shape'] = GS.BOX
            g.setdefault('ry', g['r'])
        else:
            for x in ('shape', 'ry', 'lid'):        # lid: files from before boxes were closed
                g.pop(x, None)
        gs[k] = g
    return ''


class AC9_OT_SimGuideSetShape(bpy.types.Operator):
    """Make the picked guide (and its partner) a cylinder, which pieces wrap round, or a box, each of whose faces is a
    floor a piece is laid flat on (its face out; with Inside, in)"""
    bl_idname = "ac9_cloth_sim.guide_set_shape"
    bl_label = "Guide Shape"
    bl_options = {'REGISTER', 'UNDO'}
    shape: bpy.props.EnumProperty(items=((GS.CYLINDER, "Cylinder", ""), (GS.BOX, "Box", "")), options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return editing() and len(picked()) == 1 and not GK.is_auto(picked()[0])

    def execute(self, context):
        name = picked()[0]
        why = _change(context, lambda sp: set_shape(sp, name, self.shape), pick=name)
        if why:
            self.report({'WARNING'}, why)
            return {'CANCELLED'}
        return {'FINISHED'}


DUPLICATE_GAP = 20.0        # mm between a guide and its copy


def _extent(g, axis):
    """How long guide g is along world axis 0 (x) or 1 (y), mm."""
    e = np.abs(np.asarray(g['R'], float)[:, axis])
    a, b = GS.half(g)
    across = 2.0 * (a * e[0] + b * e[1]) if GS.is_box(g) else 2.0 * a * float(np.hypot(e[0], e[1]))
    return across + (float(g['h1']) - float(g['h0'])) * float(e[2])


def beside(gs, keys, right):
    """{key: shift (mm)} that puts a copy of guide keys[0] (and of its partner keys[1]) beside it as the view shows it:
    along x or y alone, whichever `right` (the view's right, world) is nearer to, never in height (user 2026-12-24). A
    pair goes along x as mirror images, both away from the center."""
    axis = 0 if abs(right[0]) >= abs(right[1]) else 1
    far = max(_extent(gs[k], axis) for k in keys) + DUPLICATE_GAP
    out = {}
    for k in keys:
        sign = 1.0 if right[axis] >= 0 else -1.0
        if axis == 0 and len(keys) > 1:
            sign = 1.0 if GK.side(k, gs[k]) == 'L' else -1.0
        out[k] = np.zeros(3)
        out[k][axis] = sign * far
    return out


def view_right(context):
    """The right of the 3D view (world): the one pressed in, else the screen's; not the pattern view. The front view's
    when there is none."""
    spaces = [context.space_data] + [a.spaces.active for a in getattr(context.screen, 'areas', ())]
    for sp in spaces:
        rv = getattr(sp, 'region_3d', None) if sp is not None and sp.type == 'VIEW_3D' else None
        if rv is not None and not rv.lock_rotation:
            return tuple(rv.view_matrix.inverted().col[0][:3])
    return (1.0, 0.0, 0.0)


def duplicate(spec, name, right=(1.0, 0.0, 0.0)):
    """A copy of guide `name` (and of its partner, as a new pair) added beside it (`right`: the view's), of the same
    name and part with the next number. A copy of one of the six is a guide of the person's, on the body like the
    original. Returns (the copy of `name`, why not)."""
    gs = spec.get('guides') or {}
    g = gs.get(name)
    if g is None:
        return None, MSG.message("No guide {0}", name)
    keys = pair_of(gs, name)
    shift = beside(gs, keys, right)
    shown, part = GK.shown_name(name, g), GK.part(name, g)
    no = GK.next_no(gs, part, shown, {GK.side(k, gs[k]) for k in keys})
    new = {}
    for x in keys:
        new[x] = GK.key_of(shown, no, GK.side(x, gs[x]), set(gs) | set(new.values()))
    for x in keys:
        c = json.loads(json.dumps(gs[x]))
        for at in [c] + ([c['full']] if 'full' in c else []):       # the arm's full axis goes with it
            at['o'] = [round(float(v), 3) for v in np.asarray(at['o'], float) + shift[x]]
        c['kind'] = GK.kind(x, gs[x])
        c['side'] = GK.side(x, gs[x])
        if GK.source(x, gs[x]) == 'detect':
            c['source'] = 'points'          # on the body, as the six (attached); not made again by Rebuild
        if len(keys) > 1:
            c['mirror'] = new[keys[1] if x == name else name]
        else:
            c.pop('mirror', None)
        gs[new[x]] = GK.labeled(c, new[x], shown, part, no)
    return new[name], ''


class AC9_OT_SimGuideDuplicate(bpy.types.Operator):
    """Add a copy of the picked guide (a left / right pair: of both) beside it as the 3D view shows it, to move into
    place with the gizmo"""
    bl_idname = "ac9_cloth_sim.guide_duplicate"
    bl_label = "Duplicate Guide"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return editing() and len(picked()) == 1

    def execute(self, context):
        name = picked()[0]
        out = {}

        def fn(sp):
            out['key'], why = duplicate(sp, name, view_right(context))
            return why
        why = _change(context, fn)
        if why:
            self.report({'WARNING'}, why)
            return {'CANCELLED'}
        select(context, out['key'])
        self.report({'INFO'}, MSG.message("Guide {0} duplicated: {1}", name, out['key']))
        return {'FINISHED'}


_menu = {'on': False}       # the right-click menu open: on a guide (the picked one), or on none


def open_menu(context, mx, my):
    """The right-click menu at (mx, my) while editing guides: the guide there is picked first; on the picked one's gizmo
    it stays the one meant. On none, what is picked stays (as a right click on nothing does for pieces)."""
    if on_gizmo(context, mx, my) and len(picked()) == 1:
        _menu['on'] = True
    else:
        name = pick(context, mx, my, shapes=True)
        if name is not None and picked() != [name]:
            select(context, name)
        _menu['on'] = name is not None
    bpy.ops.wm.call_menu(name=AC9_MT_SimGuideContext.bl_idname)


class AC9_MT_SimGuideContext(bpy.types.Menu):
    # the Tool tab's operations of a guide, those that can run now; on none, adding one and Done. Trim Guides at Center
    # stays in the tab alone: a setting hardly ever changed (user 2026-12-24)
    bl_idname = "AC9_MT_sim_guide_context"
    bl_label = "AC9 Guide"

    def draw(self, context):
        lay = self.layout
        if not _menu['on']:
            lay.operator("ac9_cloth_sim.add_guide_points", icon='CURVE_PATH')
            lay.operator("ac9_cloth_sim.add_guide_cursor", icon='PIVOT_CURSOR')
            lay.separator()
            lay.operator("ac9_cloth_sim.edit_guides", text="Done", text_ctxt=CTX, icon='CHECKMARK')
            return
        n = picked()
        g = live().get(n[0]) if len(n) == 1 else None
        if g is None:
            return
        ops = bpy.ops.ac9_cloth_sim
        lay.operator("ac9_cloth_sim.guide_duplicate", text=tx("Duplicate Guide") + "   Shift+D", icon='DUPLICATE')
        lay.operator("ac9_cloth_sim.guide_remove_picked", text=tx("Remove Guide") + "   X", icon='X')
        if not GK.is_auto(n[0]):
            lay.separator()
        if ops.guide_make_pair.poll():
            lay.operator("ac9_cloth_sim.guide_make_pair", icon='MOD_MIRROR')
        if ops.guide_unpair.poll():
            lay.operator("ac9_cloth_sim.guide_unpair", icon='UNLINKED')
        if ops.guide_set_shape.poll():
            box = GS.is_box(g)
            lay.operator("ac9_cloth_sim.guide_set_shape", text="Change to Cylinder" if box else "Change to Box", text_ctxt=CTX,
                         icon='MESH_CYLINDER' if box else 'MESH_CUBE').shape = GS.CYLINDER if box else GS.BOX


CLASSES = (AC9_OT_SimEditGuides, AC9_MT_SimGuideContext, AC9_OT_SimGuideRemovePicked, AC9_OT_SimGuideMakePair, AC9_OT_SimGuideSetShape,
           AC9_OT_SimGuideUnpair, AC9_OT_SimGuideCenter, AC9_OT_SimGuideTrimInfo,
           AC9_OT_SimGuideDuplicate)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    for k, v in PROPS.items():
        setattr(bpy.types.Scene, k, v)
    if _mirror_moved not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_mirror_moved)
    for name in ('undo_post', 'redo_post', 'load_post'):
        handlers = getattr(bpy.app.handlers, name)
        if _guide_history not in handlers:
            handlers.append(_guide_history)
    if not bpy.app.timers.is_registered(_restore_session):
        bpy.app.timers.register(_restore_session, first_interval=0.0)


def unregister():
    if bpy.app.timers.is_registered(_restore_session):
        bpy.app.timers.unregister(_restore_session)
    for name in ('undo_post', 'redo_post', 'load_post'):
        handlers = getattr(bpy.app.handlers, name)
        for handler in list(handlers):
            if getattr(handler, '__name__', '') == '_guide_history' and getattr(handler, '__module__', '') == __name__:
                handlers.remove(handler)
    for h in list(bpy.app.handlers.depsgraph_update_post):
        if getattr(h, '__name__', '') == '_mirror_moved' and getattr(h, '__module__', '') == __name__:
            bpy.app.handlers.depsgraph_update_post.remove(h)
    if bpy.app.timers.is_registered(_flush):
        bpy.app.timers.unregister(_flush)
    _state.update(dirty=False, busy=False, owner=None, mat={})
    for k in PROPS:
        if hasattr(bpy.types.Scene, k):
            delattr(bpy.types.Scene, k)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
