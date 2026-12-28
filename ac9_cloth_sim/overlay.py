# SPDX-License-Identifier: GPL-3.0-or-later
"""Viewport overlay on the flat pattern: seams (both sides in one color, an arrow for the
direction, a tick at the start), the active seam highlighted and joined across, flagged seams
in orange, and piece names. In 3D, the seams: both sides in the seam's color joined by rungs,
on the placed pieces before a Dress and on the garment (its current frame) after one."""
import colorsys
import json
import os

import blf
import bpy
import gpu
import numpy as np
from bpy_extras.view3d_utils import location_3d_to_region_2d, region_2d_to_origin_3d
from mathutils import Vector
from gpu_extras.batch import batch_for_shader

from . import pattern_view as PV
from . import result_reference as RR
from . import placed_view as PLV
from . import store
from . import view_visibility as VV
from .core import body_axes as BA
from .core import guide_kind as GK
from .core import overlay_policy as OP
from .core import seam_path as SPATH
from .core import spec as S
from .core.display_layout import side_points
from .core.read_cache import FileReadCache, file_version

_handles = []
_geo = {'key': None}
_geo_views = {}             # bounded caches by logical viewport membership, never saved to the scene
_jobseg = {'key': None}
_gpos = {'key': None}        # the garment's seam points, kept while the frame, the shape and the transform stay
_batch3 = {'key': None}      # the 3D seam batch, kept while the points and the view stay
_mesh_epochs = {}           # session_uid of an object or mesh -> the epoch its geometry last changed in
_mesh_epoch = 0
_generation = [0]           # bumped on undo / redo / load: datablocks swapped without a depsgraph update
_scene_index_cache = {'key': None}
_result_reads = FileReadCache()


@bpy.app.handlers.persistent
def _geometry_changed(_scene, depsgraph):
    """Only invalidate derived mesh caches; never write scene data in a handler."""
    global _mesh_epoch
    for update in depsgraph.updates:
        if update.is_updated_geometry and isinstance(update.id, (bpy.types.Mesh, bpy.types.Object)):
            _mesh_epoch += 1
            # session_uid, not the pointer: a freed datablock's address can come back for another one
            _mesh_epochs[update.id.original.session_uid] = _mesh_epoch


@bpy.app.handlers.persistent
def _datablocks_swapped(*_args):
    """Undo, redo and a file load replace datablocks without reporting their geometry as updated."""
    _generation[0] += 1
    _mesh_epochs.clear()


def watching():
    """True while the geometry handler runs: caches may trust the epochs (else they read the data whole)."""
    return _geometry_changed in bpy.app.handlers.depsgraph_update_post


def epoch(id_):
    """The epoch the object's or mesh's geometry last changed in (0: not since the handler started)."""
    return _mesh_epochs.get(id_.session_uid, 0)


_sig = {'fast': None, 'sig': None}


def _in_view_layer(ob):
    try:
        return bpy.context.view_layer.objects.get(ob.name) == ob
    except (AttributeError, ReferenceError):
        return False


def mesh_signature(ob):
    """What the garment's mesh is made of, not where its points are: the counts, the corners' points, the pieces
    (ac9_piece) and the UVs, and whether all faces are triangles. A Live writes new positions every frame and its
    epoch goes up each time; a cache keyed by this stays while only the points moved. A mesh with a face of four or
    more corners also gets its positions (_garment_tris cuts such faces by them). Read once per geometry change
    while the handler runs (the counts and epochs as a quick check), whole otherwise."""
    me = ob.data
    nv, nf, nl = len(me.vertices), len(me.polygons), len(me.loops)
    fast = (ob.session_uid, me.session_uid, epoch(ob), epoch(me), _generation[0], nv, nf, nl)
    # the epochs tell a change only for an object the depsgraph evaluates (in the view layer): any other is read
    if watching() and not me.is_editmode and _sig['fast'] == fast and _in_view_layer(ob):
        return _sig['sig']
    loops = np.empty(nl, np.int32)
    me.loops.foreach_get('vertex_index', loops)
    tri = nl == 3 * nf
    if not tri:
        sizes = np.empty(nf, np.int32)
        me.polygons.foreach_get('loop_total', sizes)
        tri = not bool((sizes > 3).any())
    piece = None
    pa = me.attributes.get('ac9_piece')
    if pa is not None:
        if pa.data_type == 'INT':
            v = np.empty(len(pa.data), np.int32)
            pa.data.foreach_get('value', v)
            piece = (pa.domain, hash(v.tobytes()))
        else:                                  # not as the add-on writes it: by the epoch, as before
            piece = (pa.domain, pa.data_type, epoch(me))
    uv = None
    layer = me.uv_layers.get('UVMap')
    if layer is not None:
        u = np.empty(nl * 2, np.float32)
        layer.data.foreach_get('uv', u)
        uv = hash(u.tobytes())
    where = None
    if not tri or me.is_editmode:
        co = np.empty(nv * 3, np.float32)
        me.vertices.foreach_get('co', co)
        where = (hash(co.tobytes()), epoch(ob), epoch(me))
    sig = (nv, nf, nl, hash(loops.tobytes()), piece, uv, tri, where)
    _sig.update(fast=fast, sig=sig)
    return sig

RUNG_MM = 10.0       # one rung about every 10 mm of seam (a ladder, not a wall)
LIFT_MM = 5.0        # 3D seam lines drawn this much towards the eye, so the cloth they lie on does not hide them
#   (a tint on the cloth itself lost the depth test at 0.3 mm and showed at 3 mm, KNOWLEDGE reference_post_view_tint_depth)

FLAG = (1.0, 0.55, 0.1, 1.0)
ACTIVE = (1.0, 1.0, 1.0, 1.0)
# Edit Guides: the cylinders blue, the picked one orange (the tools' selected color), its mirror partner light orange
GUIDE_EDIT = (0.45, 0.75, 1.0, 0.9)
GUIDE_PICKED = (1.0, 0.55, 0.1, 1.0)        # core/tool_policy.SELECTED_COLOR
GUIDE_TRIM = (1.0, 0.85, 0.2, 0.95)         # the frame where a pair is trimmed at the center (core/guide_kind.trim_frame)
GUIDE_FOLLOW = (1.0, 0.78, 0.55, 0.95)
OFF = (0.5, 0.5, 0.5, 0.6)          # a seam turned off (as on the pattern)


def light_paper(context):
    """Use the actual Solid viewport background, not a theme name or a global preference."""
    sh = getattr(getattr(context, 'space_data', None), 'shading', None)
    if sh is None or sh.type != 'SOLID':
        return False
    if sh.background_type == 'THEME':
        themes = getattr(getattr(context, 'preferences', None), 'themes', None)
        if not themes:
            return False
        # Theme gradients are gamma encoded; require both ends to be bright.
        grad = themes[0].view_3d.space.gradients
        return all(.2126*r + .7152*g + .0722*b > .735
                   for r, g, b in (grad.gradient, grad.high_gradient))
    if sh.background_type != 'VIEWPORT':
        return False
    r, g, b = sh.background_color
    return .2126*r + .7152*g + .0722*b > .5


def join_color(light):
    return (.10, .17, .22, .85) if light else (1., 1., 1., .85)


def pattern_color(sm, context, light):
    """Only the pale paper's pair colors, including hover. Preserve hue and opacity.
    Cap a weighted RGB value in shader inputs; not a measured contrast ratio."""
    color = store.seam_color(sm, context)
    if not light or not getattr(context.scene.ac9_cloth_sim, 'color_by_seam', False):
        return color
    r, g, b, a = color
    level = .2126*r + .7152*g + .0722*b
    if level <= .44:
        return color
    f = .44 / level
    return (r*f, g*f, b*f, a)


def _palette(i):
    r, g, b = colorsys.hsv_to_rgb((i * 0.61803398875) % 1.0, 0.65, 0.95)
    return (r, g, b, 1.0)


def _arrow(P, frac=0.6, size=0.012):
    """Two short segments forming an arrowhead at frac along the polyline P (world, n x 3)."""
    if len(P) < 2:
        return []
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    cum = np.r_[0, np.cumsum(seg)]
    if cum[-1] <= 0:
        return []
    s = frac * cum[-1]
    k = min(int(np.searchsorted(cum, s)) - 1, len(P) - 2)
    k = max(k, 0)
    t = (s - cum[k]) / max(seg[k], 1e-12)
    tip = P[k] + t * (P[k + 1] - P[k])
    d = (P[k + 1] - P[k]) / max(seg[k], 1e-12)
    n = np.array([-d[1], d[0], 0.0])
    return [tip, tip - size * d + 0.6 * size * n, tip, tip - size * d - 0.6 * size * n]


def _dashes(u, v, dash=0.006, gap=0.004):
    """A dotted line from u to v (world) as LINES pairs."""
    d = np.asarray(v) - np.asarray(u)
    L = float(np.linalg.norm(d))
    if L <= 1e-9:
        return []
    out, t = [], 0.0
    while t < L:
        a, b = t, min(t + dash, L)
        out += [np.asarray(u) + d * (a / L), np.asarray(u) + d * (b / L)]
        t += dash + gap
    return out


def _tick(P, size=0.008):
    if len(P) < 2:
        return []
    d = P[1] - P[0]
    L = np.linalg.norm(d)
    if L <= 0:
        return []
    d = d / L
    n = np.array([-d[1], d[0], 0.0])
    return [P[0] - size * n, P[0] + size * n]


def wrap_radii(spec, outlines, pls=None):
    """{piece: radius mm} the placed pieces are wrapped at (core/body_axes.wrap_radii, as Dress wraps them), with
    the placements pls {piece: placement} put in first (a Place being previewed)."""
    pl = dict(spec.get('placement', {}), **(pls or {}))
    on = {pc['name'] for pc in spec['pieces'] if pc.get('enabled', True)} | set(pls or ())
    pieces = {}
    for n, p in pl.items():
        if n in on and n in outlines:
            w, hgt = np.ptp(S.spun(p, outlines[n].B), axis=0)        # as placed (core/spec.spun)
            pieces[n] = (p['guide'], float(w), float(hgt))
    from .core import roles as RO
    return BA.wrap_radii(spec.get('guides', {}), pieces, RO.with_role(spec, RO.ARM_PANEL_ROLES))


WRAP_STEP_MM = 10.0


def outline_B(outlines, name):
    """A piece's outline (layout mm), or None."""
    o = (outlines or {}).get(name) if hasattr(outlines, 'get') else None
    return None if o is None else o.B


def laid_mm(spec, pl, Q, r=None, B=None):
    """Layout points Q (mm) of a placed piece in the world (mm): laid flat (core/spec.is_flat, user 2026-11-10), or
    wrapped round its guide at radius r; None when its guide is gone. B: the piece's outline (layout mm), whose top
    and bottom rows its Wrap and Wrap, Bottom are at (default Q's own: give it when Q is a part of the piece)."""
    if not pl:
        return None
    Q = S.spun(pl, Q)                            # a turn on the pattern after placing does not turn it on the body
    if S.is_flat(pl):
        return BA.lay_flat(pl['flat'], np.asarray(Q, float), pl['anchor'])
    g = spec.get('guides', {}).get(pl['guide'])
    if g is None:
        return None
    if S.inside(pl):
        r = max(float(g['r']) - S.INSIDE_GAP, 1.0)       # as Dress starts it (dress.py)
    wrp, rows = None, None
    if not BA.is_wrapped_plain(pl):              # Wrap is kept on open pieces only (placement.set_ends)
        wrp = BA.wrap_of(pl)
        rows = BA.rows_of(np.asarray(S.spun(pl, Q if B is None else B), float) - np.asarray(pl['anchor'], float))
    return BA.wrap(g, np.asarray(Q, float), pl['anchor'], pl['theta'], pl['h'], r, tilt=pl.get('tilt', 0.0),
                   wrap=wrp, rows=rows)


def wrapped_outline(spec, outlines, name, pl=None, radii=None):
    """World (m) outline of a placed piece laid round its guide (a plain cylinder wrap, for display), at the radius
    Dress starts it at so it does not lie over itself or the other pieces round an arm or leg."""
    pl = pl or spec.get('placement', {}).get(name)
    if not pl or (pl['guide'] not in spec.get('guides', {}) and not S.is_flat(pl)):
        return None
    B = outlines[name].B
    r = (radii if radii is not None else wrap_radii(spec, outlines, {name: pl})).get(name)
    Q = [B[0]]
    for a, b in zip(B, np.vstack([B[1:], B[:1]])):   # long sides cut: a drawn rectangle has 4 points only, its
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / WRAP_STEP_MM)))   # sides went straight through the body
        Q += [a + (b - a) * (k / n) for k in range(1, n + 1)]
    return laid_mm(spec, pl, Q, r) * PV.MM


FILL_MM = 20.0      # the fill's inner points this far apart, so its triangles bend round the guide


def _inside(P, B):
    """P (n x 2) inside the closed polygon B (even-odd)."""
    x, y = P[:, 0][:, None], P[:, 1][:, None]
    ax, ay = B[:, 0][None], B[:, 1][None]
    bx, by = np.roll(B[:, 0], -1)[None], np.roll(B[:, 1], -1)[None]
    cross = ((ay > y) != (by > y)) & (x < ax + (y - ay) * (bx - ax) / np.where(by == ay, 1e-12, by - ay))
    return cross.sum(1) % 2 == 1


def wrapped_fill(spec, outlines, name, radii=None):
    """World (m) triangles (n*3 x 3) filling a placed piece laid round its guide, as wrapped_outline (user 2026-10-22:
    the outline alone gave no depth, a piece in front of the body and one behind it looked the same)."""
    from mathutils.geometry import delaunay_2d_cdt
    pl = spec.get('placement', {}).get(name)
    if not pl or (pl['guide'] not in spec.get('guides', {}) and not S.is_flat(pl)):
        return None
    O = outlines[name]
    # the outline every WRAP_STEP_MM (its own points are dense: cut as they are, a front panel was 80,000 triangles)
    # and a grid inside it (an ear-clipped outline alone is long slivers, flat through the body round a guide)
    B = O.at(np.linspace(0.0, O.L, max(8, int(np.ceil(O.L / WRAP_STEP_MM))), endpoint=False))
    lo, hi = B.min(0), B.max(0)
    gx, gy = np.meshgrid(np.arange(lo[0] + FILL_MM / 2, hi[0], FILL_MM), np.arange(lo[1] + FILL_MM / 2, hi[1], FILL_MM))
    G = np.c_[gx.ravel(), gy.ravel()]
    G = G[_inside(G, B)] if len(G) else G.reshape(0, 2)
    n = len(B)
    # holes cut out (core/spec.holes): their rings as constraints, no grid point and no triangle inside
    hs = [R for _, R in S.holes(next(p for p in spec['pieces'] if p['name'] == name))]
    E = [(i, (i + 1) % n) for i in range(n)]
    if hs:
        G = G[~S.in_holes(G, hs)]
        k = n + len(G)
        for R in hs:
            E += [(k + j, k + (j + 1) % len(R)) for j in range(len(R))]
            k += len(R)
    V, _, F = delaunay_2d_cdt([Vector(p) for p in np.vstack([B, G] + hs)], E, [list(range(n))], 1, 1e-6)[:3]
    if not F:
        return None
    V = np.array([tuple(v) for v in V], float)
    T = np.array([f for f in F if len(f) == 3], int)
    if hs:
        from .core import pattern_build as PB
        T = PB.drop_hole_tris(V, T, hs)
    r = (radii if radii is not None else wrap_radii(spec, outlines, {name: pl})).get(name)
    return laid_mm(spec, pl, V[T.ravel()], r) * PV.MM


# the four lines a placement snaps to (theta in the guide's own frame, user 2026-12-10): 90 / -90 (the center front /
# back of an upright guide, the top / underside of an arm's) in one color, 0 / 180 (the sides) in another
SNAP_THETAS = (90.0, -90.0, 0.0, 180.0)
GUIDE_RING = (0.7, 0.8, 1.0, 0.35)
GUIDE_DIAG = (0.7, 0.8, 1.0, 0.15)
GUIDE_FB = (1.0, 0.6, 0.25, 0.85)
GUIDE_SIDE = (0.35, 0.9, 0.6, 0.75)


def guide_parts(g, n=48):
    """World (m) line segments of a guide: (rings at both ends and the middle with the 4 lines between the snap lines,
    the lines at 90 / -90, the lines at 0 / 180). A box: its edges, no lines to snap to (it is not wrapped round)."""
    from .core import guide_shape as GS
    if GS.is_box(g):
        return [p * PV.MM for p in GS.outline(g)], [], [], []
    th = np.linspace(0, 360, n + 1)
    segs = []
    for h in (g['h0'], 0.5 * (g['h0'] + g['h1']), g['h1']):
        P = np.array([BA.point(g, t, h) for t in th]) * PV.MM
        segs += [p for u, v in zip(P[:-1], P[1:]) for p in (u, v)]
    line = lambda t: [BA.point(g, t, g['h0']) * PV.MM, BA.point(g, t, g['h1']) * PV.MM]
    diag = [p for t in (45, 135, 225, 315) for p in line(t)]
    return segs, diag, line(90) + line(-90), line(0) + line(180)


def guide_lines(g, n=48, name='', floor=True):
    """World (m) line segments drawing a guide: rings at both ends and the middle, and 8 lines along it (a box: its
    edges); its floor too, when it has one and floor is on."""
    r, d, fb, sd = guide_parts(g, n)
    return r + d + fb + sd + (floor_lines(name, g) if floor else [])


GUIDE_FLOOR = (0.35, 1.0, 0.45, 0.9)     # a guide's bottom, which way is up (user 2026-12-11: its own color)


def floor_lines(name, g):
    """World (m) segments of a guide's floor (core/guide_shape.floor_lines)."""
    from .core import guide_shape as GS
    return [p * PV.MM for p in GS.floor_lines(name, g)]



def guide_normals(name, g, n=48):
    """The outward normals of the faces beside each segment of guide_parts + floor_lines, in the same order:
    (k segments, 2, 3). A segment between two faces (a box's edge, a closed end's ring) has both; one on a face has
    its normal twice. For hiding the lines on the far side (user 2026-12-11: the guides seen through, a tangle)."""
    from .core import guide_shape as GS
    R = np.asarray(g['R'], float)
    ex, ey, ez = R
    closed = GS.has_floor(name, g)
    out = []
    if GS.is_box(g):
        walls = (ey, -ex, -ey, ex)                      # beside the edges between outline's corners 0-1, 1-2, 2-3, 3-0
        out += [(ez, w) for w in walls]                 # the top's edges
        for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
            out.append((sx * ex, sy * ey))              # the upright edges
        out += [(-ez, w) for w in walls] + [(-ez, -ez)] * 2      # the bottom's edges and cross
        return np.array(out, float)
    th = np.linspace(0, 360, n + 1)
    mid = np.radians(0.5 * (th[:-1] + th[1:]))
    radial = lambda a: np.cos(a) * ex + np.sin(a) * ey
    for cap in ((-ez) if closed else None, None, ez if closed else None):
        for a in mid:
            out.append((radial(a), radial(a) if cap is None else cap))
    for t in (45, 135, 225, 315, 90, -90, 0, 180):
        a = np.radians(t)
        out.append((radial(a), radial(a)))
    if closed:
        out += [(-ez, -ez)] * 4                         # the bottom's cross (floor_lines)
    return np.array(out, float)


GUIDE_OUTLINE = (0.7, 0.8, 1.0, 0.7)   # a cylinder's outline, where its wall turns away (user 2026-12-11)


def cylinder_lines(name, g, eye, persp, inside, cols, support_only=False):
    """A cylinder's lines for one view (world m segments, colors): the rings' arcs, the lines along it and its outline
    (the two lines where the wall turns away) on the side seen -- the near side, or with Inside the far side -- ending
    exactly at the outline (Fable 2026-12-11 B-3: the far side hidden left no outline, user 2026-12-11). A closed end
    turned to the eye (Inside: away) is drawn whole, with its floor's cross. cols: ring, diag, fb, sd, floor,
    outline. eye in m (an orthographic view: its backward axis)."""
    from .core import guide_shape as GS
    e = np.asarray(eye, float) * (1000.0 if persp else 1.0)
    rng = GS.visible_range(g, e, persp)
    spans = GS.angle_spans(rng, inside)
    R = np.asarray(g['R'], float)
    o, ez = np.asarray(g['o'], float), R[2]
    h0, h1 = float(g['h0']), float(g['h1'])
    closed = GS.has_floor(name, g)

    def cap_on(h, n):
        v = (e - (o + h * ez)) if persp else e
        return (float(np.dot(n, v)) > 0) != bool(inside)
    P, C = [], []

    def arc(h, a, b, c):
        k = max(1, int(np.ceil((b - a) / 7.5)))
        Q = np.array([BA.point(g, t, h) for t in np.linspace(a, b, k + 1)]) * PV.MM
        for u, v in zip(Q[:-1], Q[1:]):
            P.extend((u, v))
            C.extend((c, c))

    def line(t, c):
        P.extend((BA.point(g, t, h0) * PV.MM, BA.point(g, t, h1) * PV.MM))
        C.extend((c, c))
    for h, n in ((h0, -ez), (0.5 * (h0 + h1), None), (h1, ez)):
        if closed and n is not None and cap_on(h, n):
            arc(h, 0.0, 360.0, cols['ring'])
        else:
            for a, b in spans:
                arc(h, a, b, cols['ring'])
    for ts, c in (((45, 135, 225, 315), cols['diag']), ((90, -90), cols['fb']), ((0, 180), cols['sd'])):
        if support_only:
            continue
        for t in ts:
            if GS.in_spans(t, spans):
                line(t, c)
    if isinstance(rng, tuple):
        for t in (rng[0] - rng[1], rng[0] + rng[1]):
            line(t, cols['outline'])
    if not support_only and closed and cap_on(h0, -ez):
        fl = floor_lines(name, g)
        P.extend(fl)
        C.extend([cols['floor']] * len(fl))
    return P, C


def view_guide_lines(items, eye, persp, inside, support_only=False):
    """Every guide's lines for one view: [(name, g, cols)] -> (points, colors) (world m segments). A cylinder:
    cylinder_lines; a box: its edges beside a face turned to the eye (facing).
    support_only keeps the same visibility, but omits diagonals, snap lines and floor marks."""
    from .core import guide_shape as GS
    P, C = [], []
    for name, g, cols in items:
        if GS.is_box(g):
            fl = [] if support_only else floor_lines(name, g)
            L = guide_lines(g, floor=False) + fl
            Cc = [cols['ring']] * (len(L) - len(fl)) + [cols['floor']] * len(fl)
            if eye is not None:
                keep = facing(L, guide_normals(name, g)[:len(L)//2], eye, persp, inside)
                idx = np.repeat(np.flatnonzero(keep) * 2, 2) + np.tile([0, 1], int(keep.sum()))
                L, Cc = [L[i] for i in idx], [Cc[i] for i in idx]
            P += L
            C += Cc
        elif eye is None:
            r, d, fb, sd = guide_parts(g)
            fl = [] if support_only else floor_lines(name, g)
            if support_only:
                d, fb, sd = [], [], []
            P += r + d + fb + sd + fl
            C += ([cols['ring']] * len(r) + [cols['diag']] * len(d) + [cols['fb']] * len(fb) + [cols['sd']] * len(sd)
                  + [cols['floor']] * len(fl))
        else:
            p, c = cylinder_lines(name, g, eye, persp, inside, cols, support_only)
            P += p
            C += c
    return P, C


GUIDE_COLS = dict(ring=GUIDE_RING, diag=GUIDE_DIAG, fb=GUIDE_FB, sd=GUIDE_SIDE, floor=GUIDE_FLOOR, outline=GUIDE_OUTLINE)
GUIDE_SUPPORT = (.025, .04, .065, .55)


def _guide_support_batch(sh, items, eye, persp, inside):
    """Only the visible outline and three main rings; no diagonal or snap-line halo."""
    P, _ = view_guide_lines(items, eye, persp, inside, support_only=True)
    return batch_for_shader(sh, 'LINES', {'pos': P, 'color': [GUIDE_SUPPORT] * len(P)}) if P else None
# Same roles on a pale surface. Keep diagonals quieter than rings and the outline.
LIGHT_GUIDES = dict(ring=(.16, .29, .45, .54), diag=(.16, .29, .45, .28),
                    fb=(.76, .31, .10, .90), sd=(.09, .46, .34, .85),
                    floor=(.12, .54, .10, .90), outline=(.16, .29, .45, .78))


def facing(P, N, eye, persp, inside=False):
    """Of the segments P (2k points, m) with the normals N (guide_normals): which to draw. Outside: those beside a
    face turned to the eye (a perspective eye's position, an orthographic view's backward axis); inside (3D Placement's
    Inside): those beside a face turned away, the far side seen from within."""
    P = np.reshape(np.asarray(P, float), (-1, 2, 3))
    m = P.mean(1) * 1000.0
    v = (np.asarray(eye, float) * 1000.0 - m) if persp else np.broadcast_to(np.asarray(eye, float), m.shape)
    dots = np.einsum('kjc,kc->kj', N, v)
    return (dots < 0).any(1) if inside else (dots > 0).any(1)


def view_eye(context):
    """(eye, persp) of the view drawn now, for facing: a perspective camera's position (m), else its backward axis."""
    rv = context.region_data
    if rv is None:
        return None
    Mi = rv.view_matrix.inverted()
    if rv.is_perspective:
        return np.array(Mi.translation), True
    return np.array(Mi.col[2].xyz), False


def place_inside_now(context):
    """3D Placement with Inside on: the guides' far side is drawn instead of the near one."""
    from . import toolbar as TB
    return bool(context.scene.ac9_cloth_sim.place_inside) and TB.active_tool(context) == 'ac9_cloth_sim.place_tool'


_gview = {}       # region pointer -> the guides' lines on the side seen in that view


def _guides_facing(context, sh, g, support=False):
    """The guides' lines (g['gitems']) on the side seen, as a batch made per view (view_guide_lines; one per 3D view,
    Fable 2026-12-11 A-11: two views made each other's again on every draw)."""
    ev = view_eye(context)
    inside = place_inside_now(context)
    key = (g['key'], None if ev is None else (tuple(np.round(ev[0], 4)), ev[1]), inside)
    slot = _gview.setdefault(_region_key(context), {'key': None})
    if slot['key'] != key:
        P, C = view_guide_lines(g['gitems'], None if ev is None else ev[0], bool(ev and ev[1]), inside)
        slot.update(key=key, batch=batch_for_shader(sh, 'LINES', {'pos': P, 'color': C}) if P else None,
                    support=_guide_support_batch(sh, g['gitems'], None if ev is None else ev[0], bool(ev and ev[1]), inside))
    return slot['support' if support else 'batch']


def _region_key(context):
    r = getattr(context, 'region', None)
    if len(_gview) > 16:
        _gview.clear()
    return r.as_pointer() if r is not None else 0


_gedit = {'key': None}       # Edit Guides: the guide lines drawn from the objects
_pflat = {'key': None}       # the placed seams' layout polylines and their guide wraps, per spec


def _placed_flat(spec, outlines, enabled):
    """Per seam on placed pieces: (id, piece a, piece b, side a, side b (layout mm, sample k of a sewn to sample k of
    b, as the pattern build stitches them), color, side a / b wrapped round its guide (world m, or None))."""
    key = (store._cache['key'], frozenset(enabled))
    if _pflat['key'] == key:
        return _pflat['rows']
    pl = spec.get('placement', {})
    gd = spec.get('guides', {})
    rad = wrap_radii(spec, outlines)
    rows = []
    for sm in spec['seams']:
        a, b = sm['a']['piece'], sm['b']['piece']
        if a not in enabled or b not in enabled:
            continue
        try:
            fa = S.side_polyline(spec, sm['a'], outlines, step=2.0)
            fb = S.side_polyline(spec, sm['b'], outlines, step=2.0)
        except Exception:
            continue
        n = max(2, int(max(S.polyline_len(fa), S.polyline_len(fb)) / 2.0) + 1)
        fa, fb = [side_points(spec, sm[k], outlines, n) for k in ('a', 'b')]
        pa, pb = pl.get(a), pl.get(b)
        wa = laid_mm(spec, pa, fa, rad.get(a), outline_B(outlines, a))
        wa = wa * PV.MM if wa is not None else None
        wb = laid_mm(spec, pb, fb, rad.get(b), outline_B(outlines, b))
        wb = wb * PV.MM if wb is not None else None
        c = OFF if not sm.get('enabled', True) else store.seam_color(sm)
        rows.append((sm['id'], a, b, fa, fb, c, wa, wb))
    _pflat.update(key=key, rows=rows)
    return rows


_plad = {}          # seam id -> (key, points, colors, ids): a ladder made again only when one of its sides moved


def _ladder_np(A, B, fa, c, arc=None):
    """_ladder as arrays: both sides' segments and a rung about every RUNG_MM (flat arc length of fa). arc(A, B) ->
    (k, n+1, 3): the rungs drawn as those polylines (a seam pulled round the body) instead of straight."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fa, axis=0), axis=1))]
    r = (cum // RUNG_MM).astype(int)
    pick = np.r_[True, r[1:] != r[:-1]]
    pick[-1] = True
    segs = [np.stack([P[:-1], P[1:]], 1).reshape(-1, 3) for P in (A, B)]
    if arc is None:
        segs.append(np.stack([A[pick], B[pick]], 1).reshape(-1, 3))
    else:
        Q = arc(A[pick], B[pick])
        segs.append(np.stack([Q[:, :-1], Q[:, 1:]], 2).reshape(-1, 3))
    pos = np.vstack(segs)
    return pos, np.tile(np.asarray(c, np.float32), (len(pos), 1)), len(pos) // 2


def _arc_of(spec, outlines, sid, a, shown, material=()):
    """For a seam pulled round the body (spec seam 'path'): the rung drawing, the arcs round its part's axis on the
    side it is set to go (auto: away from its piece a's cloth, as the solver chooses); None for a straight seam."""
    sm = next((x for x in spec['seams'] if x['id'] == sid), None)
    if sm is None or not sm.get('path'):
        return None
    _gn, g = SPATH.guide_of(spec, sm)
    if g is None:
        return None
    side = sm['path'].get('side', 'auto')
    if side in SPATH.DIRS:
        sd = np.asarray(SPATH.DIRS[side], float)
    else:
        Bo = outlines[a].B
        if a in material:
            Bo = _material_points(a, Bo)
            if Bo is None:
                return None
        C = PLV.to_world(shown[a], Bo) if a in shown else wrapped_outline(spec, outlines, a)
        if C is None:
            return None
        R = np.asarray(g['R'], float)
        pc = np.asarray(C, float).mean(0) / PV.MM - np.asarray(g['o'], float)
        sd = -(pc - (pc @ R[2]) * R[2])
    return lambda P, Q: SPATH.arc_points(g, P / PV.MM, Q / PV.MM, sd, n=10) * PV.MM


def placed_seams(spec, outlines, enabled, shown=None, bars=None):
    """World (m) seam ladders on the placed pieces: on a piece's placed object as it is now (moved, rotated, edited;
    shown = placed_view.shown), else on the cylinder wrap the placed outlines are drawn with. Sample k of side a
    joined to sample k of side b, as the pattern build stitches them. (points (2k, 3), colors (2k, 4), seam id per
    line). A seam's ladder is made again only when one of its sides moved (a drag redraws every frame)."""
    shown = shown or {}
    pos, col, ids = [], [], []
    sk = store._cache['key']
    # a piece whose placed object is hidden (a Dress hid them, a Reset of some pieces shows only those) is not
    # drawn on its cylinder wrap instead: its seams are left out
    hidden = set(PLV.objects(spec)) - set(shown)
    for sid, a, b, fa, fb, c, wa, wb in _placed_flat(spec, outlines, enabled):
        if a in hidden or b in hidden:
            continue
        key = (sk, a, b, shown[a][4] if a in shown else None, shown[b][4] if b in shown else None, c)
        hit = _plad.get(sid)
        if hit is None or hit[0] != key:
            A = PLV.to_world(shown[a], fa) if a in shown else wa
            B = PLV.to_world(shown[b], fb) if b in shown else wb
            hit = _plad[sid] = (key, None) if A is None or B is None else (
                key, _ladder_np(A, B, fa, c, _arc_of(spec, outlines, sid, a, shown)))
        if hit[1] is None:
            continue
        P, C, k = hit[1]
        pos.append(P)
        col.append(C)
        ids += [sid] * k
        if bars is not None:
            _bars(bars, fa, k, sid, spec)
    if not pos:
        return np.zeros((0, 3)), np.zeros((0, 4)), []
    return np.vstack(pos), np.vstack(col), ids


def _side_verts(spec, outlines, side, flat, lo, hi, n, layouts, surfaces):
    """Garment vertex indices of a seam side: n samples of its pattern polyline (layout mm), each the nearest vertex of
    its piece by the vertices' pattern position (flat, the piece's vertices lo:hi)."""
    P = side_points(spec, side, outlines, n)
    query = layouts.get(side['piece'])
    Q = query.points(P) if query is not None else None
    if Q is None or not query.covered(P, Q, connected='line' in side) or not _covered(Q, *surfaces[side['piece']]):
        raise ValueError('No verified material query')
    V = flat[lo:hi]
    near = _nearest_rows(flat, lo, hi, Q)
    if os.environ.get('AC9_VERIFY_SIDE_VERTS') == '1':     # a check run: the brute force beside it
        d = ((Q[:, None, :] - V[None, :, :]) ** 2).sum(2)
        from .solver.lifecycle_trace import mark
        mark('side_verts_verify', differ=int((d.argmin(1) != near).sum()), n=len(Q))
    return lo + near, P


_NEAR_TREES = {}


def _nearest_rows(flat, lo, hi, Q):
    """For each row of Q the index (in flat[lo:hi]) of its nearest vertex, as the brute force gives it: the squared
    distance summed in float64 and the lowest index among equals. A KD tree (single precision) finds the nearest
    distance; every vertex within it plus a margin far above that precision is then measured exactly. The brute
    force (n samples x the piece's vertices, every seam side) was 0.15 s of the redraw after each edit, 2026-12-21."""
    from mathutils.kdtree import KDTree
    V = flat[lo:hi]
    kept = _NEAR_TREES.get((id(flat), lo, hi))
    if kept is None or kept[0] is not flat:
        if len(_NEAR_TREES) > 64:
            _NEAR_TREES.clear()
        # in the piece's own frame (its lower left corner subtracted in float64): single precision near the origin,
        # so the margin below holds wherever the piece is laid out (Fable REVIEW_fable_late_night M3)
        o = V.min(0) if len(V) else np.zeros(2)
        tree = KDTree(len(V))
        for i, v in enumerate(V - o):
            tree.insert((float(v[0]), float(v[1]), 0.0), i)
        tree.balance()
        kept = (flat, tree, o)
        _NEAR_TREES[(id(flat), lo, hi)] = kept
    tree, o = kept[1], kept[2]
    out = np.empty(len(Q), np.int64)
    for k, q in enumerate(Q):
        x, y = float(q[0] - o[0]), float(q[1] - o[1])
        _co, _i, dist = tree.find((x, y, 0.0))
        idx = sorted(i for _c, i, _d in tree.find_range((x, y, 0.0), dist * 1.001 + 1e-3))
        c = V[idx]
        d = ((q[None, :] - c) ** 2).sum(1)
        out[k] = idx[int(d.argmin())]
    return out


def _layout_texts(job, ob, source):
    """The saved patterns _display_layouts reads the layouts from: the result folder's (a job index), the garment's
    own record; empty ones left out."""
    from . import blend_record as BR
    texts = []
    if source == 'job' and job:
        try:
            texts.append(_result_reads.read(os.path.join(job, RR.SPEC), _read_spec,
                                            generation=_result_generation(ob)))
        except (OSError, ValueError):
            pass
    texts.append(BR.dressed_spec_text(ob))
    return [text for text in texts if text]


def _display_layouts(job, ob, spec, flat, ranges, source):
    """One read-only coordinate contract for all decorations on a verified owner."""
    from . import blend_record as BR
    from .core.display_layout import LayoutMap
    from .core import display_layout as DL
    from .core.pattern_build import dist_to_ring, dist_to_segments
    texts = _layout_texts(job, ob, source)
    if not bpy.context.scene.ac9_cloth_sim.sync_pending:
        texts.append(None)              # legacy identity still requires mesh/outline verification below
    for text in texts:
      try:
        if not text and text is not None:
            continue
        if text is None and bpy.context.scene.ac9_cloth_sim.sync_pending:
            continue
        raw = json.loads(text) if text else None
        saved = S.loads(text) if isinstance(raw, dict) else None
        if text and saved is None:
            continue
        if saved is not None and saved.get('name') != spec.get('name'):
            continue
        old = S.piece_index(saved) if saved else {}
        if saved and len(old) != len(saved['pieces']):
            continue
        current = S.piece_index(spec)
        maps = {}
        for name, (lo, hi) in ranges.items():
            pc = old.get(name) if saved else current.get(name)
            if pc is None or name not in current:
                continue
            T = _garment_tris(ob, lo, hi)
            if not len(T):
                continue
            E = DL.rim_edges(T)
            if not len(E):
                continue
            V = flat[lo:hi]
            rings = [S.Outline(pc).B] + [ring for _, ring in S.holes(pc)]
            tol = max(.05, .5 * float(bpy.context.scene.ac9_cloth_sim.sim_mm))
            if not _rim_on_rings(V, E, rings, tol, dist_to_ring, dist_to_segments):
                continue
            maps[name] = LayoutMap(current[name], pc)
        if maps:
            return maps, saved
      except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        continue
    return {}, None


_RIM_CHECKS = {}


def _rim_on_rings(V, E, rings, tol, dist_to_ring, dist_to_segments):
    """The piece's mesh rim (edges E of its vertices V) lies on its outline and hole rings within tol, both ways.
    Kept by the exact inputs (the rim's points, the rings, tol): a carry rewrites one piece, and the brute-force
    distances of the others were 0.13 s of the redraw after it (2026-12-21). AC9_VERIFY_OVERLAY works it out again."""
    import hashlib
    def work():
        boundary = V[np.unique(E)]
        if np.min(np.stack([dist_to_ring(boundary, ring) for ring in rings]), axis=0).max() > tol:
            return False
        return not any(dist_to_segments(ring, V[E[:, 0]], V[E[:, 1]]).max() > tol for ring in rings)
    h = hashlib.sha1(np.ascontiguousarray(V, np.float64).tobytes())
    h.update(np.ascontiguousarray(E, np.int64).tobytes())
    for ring in rings:
        h.update(b'|' + np.ascontiguousarray(ring, np.float64).tobytes())
    key = (h.hexdigest(), V.shape, E.shape, float(tol))
    hit = _RIM_CHECKS.get(key)
    if hit is None:
        hit = work()
        if len(_RIM_CHECKS) > 512:
            _RIM_CHECKS.clear()
        _RIM_CHECKS[key] = hit
    elif os.environ.get('AC9_VERIFY_OVERLAY') and work() != hit:
        raise AssertionError('the kept rim check differs from the one worked out again')
    return hit


def _same_sewing(old, current, saved, spec, layouts):
    """A saved edge list is reusable only for the same directed material sides."""
    if old is None:
        return saved is None and not bpy.context.scene.ac9_cloth_sim.sync_pending
    for k in ('a', 'b'):
        if old.get(k) != current.get(k):
            return False
        side = current[k]
        if saved is not None:
            name = side['piece']
            mapping = layouts.get(name)
            if mapping is None:
                return False
            try:
                previous = S.side_polyline(saved, old[k], step=2.)
                now = S.side_polyline(spec, side, step=2.)
                count = max(len(previous), len(now), 2)
                points = side_points(spec, side, {name: mapping.current}, count)
                previous = side_points(saved, old[k], {name: mapping.saved}, count)
                mapped = mapping.points(points)
                if (mapped is None or not mapping.covered(points, mapped, connected='line' in side)
                        or not np.allclose(mapped, previous, atol=.001, rtol=0)):
                    return False
            except (KeyError, ValueError, TypeError):
                return False
    return True


def _material_points(name, points, connected=False):
    mapping = _jobseg.get('layouts', {}).get(name)
    Q = mapping.points(points) if mapping is not None else None
    surface = _jobseg.get('surfaces', {}).get(name)
    return Q if (Q is not None and surface is not None and mapping.covered(points, Q, connected)
                 and _covered(Q, *surface)) else None


def _covered(Q, flat, triangles):
    """A material query must lie on cloth, including a piece's holes."""
    tree = PLV._layout_bvh(flat, triangles)
    tol = max(.05, .5 * float(bpy.context.scene.ac9_cloth_sim.sim_mm))
    return all((hit := tree.find_nearest((float(x), float(y), 0.)))[0] is not None and hit[3] <= tol
               for x, y in Q)


def _scene_seam_index(ob, n_verts, spec, outlines):
    """Read the garment's existing piece/UV correspondence; never make a job."""
    if ob is None or len(ob.data.vertices) != n_verts:
        return None
    me = ob.data
    attr = me.attributes.get('ac9_piece')
    try:
        names = json.loads(ob.get('ac9_piece_names', '[]'))
    except (ValueError, TypeError):
        return None
    if (not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names) or
            len(set(names)) != len(names) or attr is None or attr.domain != 'FACE' or
            attr.data_type != 'INT' or len(attr.data) != len(me.polygons) or me.uv_layers.get('UVMap') is None):
        return None
    sizes = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get('loop_total', sizes)
    if not len(sizes) or (sizes != 3).any():
        return None
    owner = np.empty(len(me.polygons), np.int32)
    attr.data.foreach_get('value', owner)
    if (owner < 0).any() or (owner >= len(names)).any():
        return None
    loops = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get('vertex_index', loops)
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers['UVMap'].data.foreach_get('uv', uv)
    points = uv.reshape(-1, 2).astype(np.float64) * 1000.0
    if not np.isfinite(points).all():
        return None
    low, high = np.full(n_verts, len(names), np.int32), np.full(n_verts, -1, np.int32)
    np.minimum.at(low, loops, np.repeat(owner, 3))
    np.maximum.at(high, loops, np.repeat(owner, 3))
    if (low != high).any() or (high < 0).any() or (np.diff(high) < 0).any():
        return None                         # shared/loose vertices or noncontiguous piece ranges
    flat = np.zeros((n_verts, 2))
    flat[loops] = points
    if np.max(np.abs(flat[loops] - points)) > 0.001:
        return None                         # one vertex has conflicting pattern UVs
    offs = np.searchsorted(high, np.arange(len(names)))
    cache_key = (ob.as_pointer(), me.as_pointer(), store._cache['key'], tuple(names),
                 hash(loops.tobytes()), hash(owner.tobytes()), hash(flat.tobytes()),
                 float(bpy.context.scene.ac9_cloth_sim.sim_mm))
    if _scene_index_cache['key'] == cache_key:
        return _scene_index_cache['index']
    if outlines is None:
        return None
    # The existing shape-transfer tolerance is also the acceptance limit here:
    # UV presence alone is not evidence of current pattern correspondence.
    from .core import transfer as TR
    from .core.pattern_build import dist_to_ring, dist_to_segments
    from mathutils.bvhtree import BVHTree
    tol = TR.SAME_SHAPE_MM
    # Match shape_changed's existing reverse-boundary allowance: the mesher
    # can merge a pattern corner by up to half its requested spacing.
    coverage_tol = max(tol, 0.5 * float(bpy.context.scene.ac9_cloth_sim.sim_mm))
    T = loops.reshape(-1, 3)
    ends = list(offs) + [n_verts]
    pieces = {pc['name']: pc for pc in spec['pieces']}
    for i, name in enumerate(names):
        if name not in outlines or ends[i] == ends[i + 1]:
            return None
        V = flat[ends[i]:ends[i + 1]]
        tri = T[owner == i] - ends[i]
        rings = [outlines[name].B] + [ring for _ids, ring in S.holes(pieces[name])]
        a, b, c = V[tri[:, 0]], V[tri[:, 1]], V[tri[:, 2]]
        area = (b[:, 0]-a[:, 0])*(c[:, 1]-a[:, 1])-(b[:, 1]-a[:, 1])*(c[:, 0]-a[:, 0])
        if not len(area) or (abs(area) <= 1e-12).any() or not ((area > 0).all() or (area < 0).all()):
            return None
        edges = np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
        edges, counts = np.unique(edges, axis=0, return_counts=True)
        boundary = edges[counts == 1]
        if (counts > 2).any() or not len(boundary):
            return None
        points = V[np.unique(boundary)]
        if np.min(np.stack([dist_to_ring(points, ring) for ring in rings]), axis=0).max() > tol:
            return None
        A, B = V[boundary[:, 0]], V[boundary[:, 1]]
        if any(dist_to_segments(ring, A, B).max() > coverage_tol for ring in rings):
            return None
        def ring_area(ring):
            return abs(np.sum(ring[:, 0]*np.roll(ring[:, 1], -1)-ring[:, 1]*np.roll(ring[:, 0], -1)))*0.5
        expected = ring_area(rings[0]) - sum(ring_area(r) for r in rings[1:])
        perimeter = sum(np.linalg.norm(np.roll(r, -1, axis=0)-r, axis=1).sum() for r in rings)
        if abs(abs(area).sum()*0.5-expected) > tol*perimeter:
            return None
        tree = BVHTree.FromPolygons([(float(x), float(y), 0.) for x, y in V], tri.tolist(), all_triangles=True)
        for sm in spec['seams']:
            for side in ('a', 'b'):
                if sm[side]['piece'] == name:
                    Q = S.side_polyline(spec, sm[side], outlines, step=2.)
                    if any(tree.find_nearest(Vector((float(x), float(y), 0.)))[3] > coverage_tol for x, y in Q):
                        return None
    index = (flat, offs, np.empty((0, 2), np.int64), np.asarray([], str), names, 'mesh')
    _scene_index_cache.update(key=cache_key, index=index)
    return index


def _read_index(path):
    with np.load(path) as z:
        return {name: z[name] for name in ('flat', 'offs', 'E_st', 'E_seam', 'F', 'fp') if name in z.files}


def _result_generation(ob):
    return (str(ob.get('ac9_job_generation', '')) or None) if ob is not None else None


def _read_names(path):
    with open(path, encoding='utf-8') as f:
        names = json.load(f)['names']
    if (not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names)
            or len(set(names)) != len(names)):
        raise ValueError('Invalid result piece names')
    return names


def _read_spec(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def _seam_index(job, ob, n_verts, spec, outlines):
    if job is not None:
        try:
            generation = _result_generation(ob)
            z = _result_reads.read(os.path.join(job, RR.INDEX), _read_index, generation=generation)
            flat, offs = z['flat'], z['offs']
            E = z.get('E_st', np.empty((0, 2), np.int64))
            sid = z['E_seam'].astype(str) if 'E_seam' in z else np.full(len(E), '')
            triangles, owners = z.get('F'), z.get('fp')
            names = _result_reads.read(os.path.join(job, RR.JOB), _read_names, generation=generation)
            raw = ob.get('ac9_piece_names') if ob is not None else None
            matches = True
            if ob is not None and raw is not None:
                me = ob.data
                actual = np.empty(len(me.loops), np.int32)
                me.loops.foreach_get('vertex_index', actual)
                pa = me.attributes.get('ac9_piece')
                values = np.empty(len(me.polygons), np.int32)
                if pa is not None and pa.domain == 'FACE' and len(pa.data) == len(values):
                    pa.data.foreach_get('value', values)
                    matches = (triangles is not None and owners is not None and owners.dtype.kind in 'iu' and
                               (owners >= 0).all() and (owners < len(names)).all() and actual.size == triangles.size and
                               np.array_equal(actual, triangles.ravel()) and np.array_equal(values, owners))
                    uv_map = me.uv_layers.get('UVMap')
                    if matches and flat.shape == (n_verts, 2) and uv_map is not None:
                        uv = np.empty(len(me.loops) * 2, np.float32)
                        uv_map.data.foreach_get('uv', uv)
                        matches = bool(np.isfinite(uv).all() and
                                       np.max(abs(flat[actual]-uv.reshape(-1, 2)*1000.0)) <= 0.001)
                    else:
                        matches = False
                    if matches:
                        low = np.full(n_verts, len(names), np.int32)
                        high = np.full(n_verts, -1, np.int32)
                        np.minimum.at(low, actual, np.repeat(values, 3))
                        np.maximum.at(high, actual, np.repeat(values, 3))
                        matches = bool((low == high).all() and (high >= 0).all() and
                                       (np.diff(high) >= 0).all() and
                                       np.array_equal(offs, np.searchsorted(high, np.arange(len(names)))))
                        if matches and E.dtype.kind in 'iu' and E.ndim == 2 and E.shape[1] == 2 and (E >= 0).all() and (E < n_verts).all() and len(sid) == len(E):
                            by_id = {sm['id']: sm for sm in spec['seams']}
                            keep = np.ones(len(E), bool)
                            for seam_id in dict.fromkeys(sid.tolist()):
                                sm = by_id.get(seam_id)
                                if sm is None:       # deleted seams are ignored as before
                                    continue
                                if sm['a']['piece'] not in names or sm['b']['piece'] not in names:
                                    keep[sid == seam_id] = False
                                    continue
                                a, b = names.index(sm['a']['piece']), names.index(sm['b']['piece'])
                                owners_a, owners_b = high[E[sid == seam_id, 0]], high[E[sid == seam_id, 1]]
                                if not (((owners_a == a) & (owners_b == b)).all() or
                                        ((owners_a == b) & (owners_b == a)).all()):
                                    keep[sid == seam_id] = False
                            # A reused/retargeted seam id invalidates its stitches,
                            # not the independently verified mesh/material frame.
                            # Current sides are rebuilt below using the saved layout.
                            E, sid = E[keep], sid[keep]
                else:
                    matches = False
            if (matches and E.dtype.kind in 'iu' and offs.dtype.kind in 'iu' and
                    flat.shape == (n_verts, 2) and np.isfinite(flat).all() and len(names) == len(offs) and
                    len(offs) and offs[0] == 0 and (np.diff(offs) >= 0).all() and
                    (offs >= 0).all() and (offs <= n_verts).all() and E.ndim == 2 and E.shape[1] == 2 and
                    len(sid) == len(E) and (E >= 0).all() and (E < n_verts).all() and
                    (raw is None or json.loads(raw) == names)):
                return flat, offs, E, sid, names, 'job'
        except (OSError, KeyError, ValueError, TypeError):
            pass
    from . import blend_record as BR
    try:
        text = BR.dressed_spec_text(ob)
        raw = json.loads(text) if text else None
        saved = S.loads(text) if isinstance(raw, dict) else None
        if saved is not None and saved.get('name') == spec.get('name'):
            index = _scene_seam_index(ob, n_verts, saved, S.Outlines(S.piece_index(saved)))
            if index is not None:
                return index
    except (TypeError, ValueError, KeyError, AttributeError):
        pass
    return _scene_seam_index(ob, n_verts, spec, outlines)


JOBSEG_PARTS = ('job', 'pattern', 'points', 'files', 'mesh', 'sync_pending', 'color_by_seam')
OWNER_PARTS = ('object', 'mesh data', 'mesh made of', 'undo/load', 'piece names', 'mesh size', 'job generation',
               'saved pattern', 'record key')


def _miss_reason(old, new):
    """Which parts of _garment_segments' key changed (measuring: why the ladders were made again)."""
    if old is None:
        return ['first']
    why = [JOBSEG_PARTS[i] for i, (a, b) in enumerate(zip(old, new)) if a != b and i != 4]
    if old[4] != new[4]:
        if old[4] is None or new[4] is None:
            why.append('mesh')
        else:
            why += [OWNER_PARTS[i] for i, (a, b) in enumerate(zip(old[4], new[4])) if a != b]
    try:
        from .solver.lifecycle_trace import mark
        mark('overlay_ladders_made', why=why)
    except Exception:                                            # noqa: BLE001  measuring only
        pass
    return why


VERIFY_COUNT = [0]
LADDER_PARTS = ('seg', 'col', 'ids', 'rung', 'rng', 'flat', 'index_source')


def _same_part(a, b):
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return (isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and a.shape == b.shape
                and np.array_equal(a, b))
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(_same_part(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(_same_part(x, y) for x, y in zip(a, b))
    return a == b


def _verify_kept_ladders(job, spec, n_verts, outlines, ob, content=False):
    """Test-only (AC9_VERIFY_OVERLAY): the kept ladders made again and compared; a difference raises."""
    kept = dict(_jobseg)
    _jobseg['key'] = None
    _jobseg['content'] = None
    try:
        _garment_segments(job, spec, n_verts, outlines, ob)
    finally:
        again = dict(_jobseg)
        _jobseg.clear(); _jobseg.update(kept)
    VERIFY_COUNT[0] += 1
    differ = [k for k in LADDER_PARTS if not _same_part(kept.get(k), again.get(k))]
    if sorted(kept.get('layouts') or {}) != sorted(again.get('layouts') or {}):
        differ.append('layouts')
    surfaces_k, surfaces_a = kept.get('surfaces') or {}, again.get('surfaces') or {}
    if sorted(surfaces_k) != sorted(surfaces_a) or not all(
            _same_part(surfaces_k[n][0], surfaces_a[n][0]) and _same_part(surfaces_k[n][1], surfaces_a[n][1])
            for n in surfaces_k):
        differ.append('surfaces')
    try:
        from .solver.lifecycle_trace import mark
        mark('overlay_verify', same=not differ, differ=differ, by_content=content)
    except Exception:                                            # noqa: BLE001  measuring only
        pass
    if differ:
        raise AssertionError('the kept seam ladders differ from ones made again: ' + ', '.join(differ))


def _array_key(a):
    import hashlib
    a = np.asarray(a)
    data = a.tobytes() if a.dtype.kind in 'biuf' else json.dumps(a.tolist(), default=str).encode('utf8')
    return (a.shape, a.dtype.str, hashlib.sha1(data).hexdigest())


def _ladder_content(job, ob, n_verts, outlines, index):
    """All that the ladders are made from once the index is read, by content, not by which result folder it came
    from: the pattern (store), the index (flat, offsets, seam rows and ids, piece names, where it came from), the
    mesh (mesh_signature), the saved patterns the layouts are read from, and the settings read."""
    import hashlib
    flat, offs, E, sid, names, source = index
    props = bpy.context.scene.ac9_cloth_sim
    texts = [hashlib.sha1(t.encode('utf8')).hexdigest() for t in _layout_texts(job, ob, source)]
    return (store._cache['key'], n_verts, source, tuple(map(str, names)), _array_key(flat), _array_key(offs),
            _array_key(E), _array_key(sid), mesh_signature(ob) if ob is not None else None, tuple(texts),
            bool(props.sync_pending), float(props.sim_mm), bool(props.color_by_seam), _generation[0],
            outlines is None)


def _garment_segments(job, spec, n_verts, outlines=None, ob=None):
    """Vertex index pairs (M x 2), colors and seam ids of the garment's seam ladders (cached per job and spec).
    A seam the job sewed: its stitched vertices on side a and on side b chained in stitch order (broken where two
    neighbors lie far apart on the pattern), and a rung about every RUNG_MM. A seam added since (in the spec, not
    in the job): its sides found on the garment by their pattern position (the vertices' flat coordinates), sample k
    of side a joined to sample k of side b -- across the body, as it is not sewn yet. A seam deleted since is not
    drawn; a seam turned off is gray (user 2026-10-14). A missing/stale index is recovered read-only from verified
    current mesh metadata; None when neither correspondence is valid.
    This function and the ones it calls never read the points' positions (tests/test_overlay_no_positions.py): one
    who makes them read anything new puts it in the key too."""
    try:
        if job is None:
            raise OSError('No result folder')
        generation = []
        for name in (RR.INDEX, RR.JOB, RR.SPEC):
            try:
                generation.append(file_version(os.path.join(job, name)))
            except OSError:
                generation.append(None)
        generation = tuple(generation)
    except OSError:
        generation = None
    from . import blend_record as BR
    props = bpy.context.scene.ac9_cloth_sim
    # the mesh by what it is made of (mesh_signature), not by its epoch: a Live moves the points every frame and the
    # ladders below never read them (garment_seams follows the points by its own key, _gpos)
    owner_key = ((ob.as_pointer(), ob.data.as_pointer(),
                  mesh_signature(ob), _generation[0], str(ob.get('ac9_piece_names', '')),
                  float(props.sim_mm), str(ob.get('ac9_job_generation', '')),
                  hash(str(ob.get(BR.SPEC_PROP))), str(ob.get(BR.KEY_PROP)))
                 if ob is not None else None)
    key = (job, store._cache['key'], n_verts, generation, owner_key, bool(props.sync_pending),
           bool(props.color_by_seam))
    old_key = _jobseg['key'] if _jobseg['key'] is not None else _jobseg.get('stale')
    if os.environ.get('AC9_OVERLAY_STAY_TRACE') and old_key is not None and old_key != key:   # measuring only
        try:
            from .solver.lifecycle_trace import mark
            mark('overlay_stay_check', d=[i for i, (a, b) in enumerate(zip(old_key, key)) if a != b],
                 o=[i for i, (a, b) in enumerate(zip(old_key[4] or (), key[4] or ())) if a != b],
                 pending=bool(props.sync_pending), seg=_jobseg.get('seg') is not None)
        except Exception:                                        # noqa: BLE001
            pass
    # the same mesh (its object, datablock, what it is made of, its pieces, the mesh size) and point count: the
    # ladders are vertex pairs of that mesh, whatever moved its result folder (a run's result saved beside the
    # .blend) or the pattern ahead of it
    if (old_key is not None and old_key != key and props.sync_pending and _jobseg.get('seg') is not None
            and old_key[2] == key[2] and old_key[6:] == key[6:]
            and old_key[4] is not None and key[4] is not None
            and old_key[4][:3] + old_key[4][4:6] == key[4][:3] + key[4][4:6]):
        # 3D Follows Edits with the carry off the screen's wait (draft_tool.show_ahead): the garment is the same and
        # takes the edit in about a second; the ladders made again for the pattern alone held the screen 0.5-0.6 s
        # right after each edit (window, 2026-12-21). The ones drawn stay until the garment has taken it
        try:
            from . import draft_tool as _DT
            stay = _DT.show_ahead(bpy.context)
        except Exception:                                        # noqa: BLE001
            stay = False
        if stay:
            return _jobseg['seg'], _jobseg['col']
    if _jobseg['key'] == key:
        if os.environ.get('AC9_VERIFY_OVERLAY'):
            _verify_kept_ladders(job, spec, n_verts, outlines, ob)
        return _jobseg['seg'], _jobseg['col']
    _jobseg['miss'] = _miss_reason(_jobseg['key'], key)
    seg, col, sids, rung, rng, flat = None, None, [], [], {}, None
    source = content = None
    try:
        index = _seam_index(job, ob, n_verts, spec, outlines)
        if index is None:
            raise ValueError('No verified seam correspondence')
        flat, offs, E, sid, names, source = index
        content = _ladder_content(job, ob, n_verts, outlines, index)
        if content is not None and _jobseg.get('content') == content and _jobseg.get('seg') is not None:
            # a new result folder (every press makes one) with the same index, mesh and saved pattern: the same
            # ladders (made again they took 330 ms of a 49k-point garment's first frame on screen)
            _jobseg.update(key=key)
            _jobseg['miss'] = _jobseg['miss'] + ['kept by content']
            try:
                from .solver.lifecycle_trace import mark
                mark('overlay_ladders_kept', by='content')
            except Exception:                                    # noqa: BLE001  measuring only
                pass
            if os.environ.get('AC9_VERIFY_OVERLAY'):
                _verify_kept_ladders(job, spec, n_verts, outlines, ob, content=True)
            return _jobseg['seg'], _jobseg['col']
        if len(flat) == n_verts:
            by_id = {sm['id']: sm for sm in spec['seams']}
            ends = list(offs) + [len(flat)]
            rng = {nm: (int(ends[i]), int(ends[i + 1])) for i, nm in enumerate(names)}
            layouts, saved = _display_layouts(job, ob, spec, flat, rng, source)
            surfaces = {name: (flat[lo:hi], _garment_tris(ob, lo, hi))
                        for name, (lo, hi) in rng.items() if name in layouts}
            old_seams = {s['id']: s for s in saved.get('seams', [])} if saved else {}
            segs, cols = [], []
            done = set()

            def color(sm):
                return OFF if not sm.get('enabled', True) else store.seam_color(sm)
            for s_ in dict.fromkeys(sid.tolist()):
                sm = by_id.get(s_)
                if sm is None:
                    continue                        # deleted since the Dress
                old = old_seams.get(s_)
                if not _same_sewing(old, sm, saved, spec, layouts):
                    continue                        # same id, a different current sewing contract
                done.add(s_)
                rows = E[sid == s_]
                c = color(sm)
                for side in (0, 1):
                    d = np.linalg.norm(np.diff(flat[rows[:, side]], axis=0), axis=1)
                    if not len(d):
                        continue
                    ok = d <= 4.0 * max(float(np.median(d)), 1e-6)
                    segs += [(int(a), int(b)) for a, b, o in zip(rows[:-1, side], rows[1:, side], ok) if o]
                    cols += [c] * int(ok.sum())
                    sids += [s_] * int(ok.sum())
                    rung += [False] * int(ok.sum())
                fa = flat[rows[:, 0]]
                cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fa, axis=0), axis=1))]
                pick = np.r_[True, np.diff((cum // RUNG_MM).astype(int)) != 0]
                pick[-1] = True
                segs += [(int(a), int(b)) for a, b in rows[pick]]
                cols += [c] * int(pick.sum())
                sids += [s_] * int(pick.sum())
                rung += [True] * int(pick.sum())
            for sm in spec['seams'] if outlines is not None else []:
                if sm['id'] in done or sm['a']['piece'] not in names or sm['b']['piece'] not in names:
                    continue
                try:
                    ia, ib = names.index(sm['a']['piece']), names.index(sm['b']['piece'])
                    n = max(2, int(max(S.polyline_len(S.side_polyline(spec, sm[k], outlines, step=2.0))
                                       for k in ('a', 'b')) / 2.0) + 1)
                    va, fa = _side_verts(spec, outlines, sm['a'], flat, ends[ia], ends[ia + 1], n, layouts, surfaces)
                    vb, _fb = _side_verts(spec, outlines, sm['b'], flat, ends[ib], ends[ib + 1], n, layouts, surfaces)
                except Exception:
                    continue
                c = color(sm)
                for v in (va, vb):
                    pr = [(int(a), int(b)) for a, b in zip(v[:-1], v[1:]) if a != b]
                    segs += pr
                    cols += [c] * len(pr)
                    sids += [sm['id']] * len(pr)
                    rung += [False] * len(pr)
                cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fa, axis=0), axis=1))]
                pick = np.r_[True, np.diff((cum // RUNG_MM).astype(int)) != 0]
                pick[-1] = True
                segs += [(int(a), int(b)) for a, b in zip(va[pick], vb[pick])]
                cols += [c] * int(pick.sum())
                sids += [sm['id']] * int(pick.sum())
                rung += [True] * int(pick.sum())
            seg, col = np.array(segs, np.int64).reshape(-1, 2), cols
    except (OSError, KeyError, ValueError):
        seg, col, sids, rung = None, None, [], []
    _jobseg.update(key=key, seg=seg, col=col, ids=sids, rung=np.asarray(rung, bool), rng=rng,
                   flat=flat if seg is not None else None, index_source=source,
                   layouts=layouts if seg is not None else {}, surfaces=surfaces if seg is not None else {},
                   content=content if seg is not None else None)
    return seg, col


def _bars(flags, fa, count, sid, spec):
    """The two side rails in _ladder_np come first. Never split a curved connection."""
    curved = any(s['id'] == sid and s.get('path') for s in spec['seams'])
    sides = count if curved else 2 * (len(fa) - 1)
    flags.extend([False] * sides + [True] * (count - sides))


def _mixed_ladders(spec, outlines, plan, visible, shown, ob, co, bars=None):
    """Join visible placed/result sides on their current owners, never on an old guide wrap."""
    flat, ranges = _jobseg.get('flat'), _jobseg.get('rng', {})
    pos, colors, ids = [], [], []
    entries = {n: e for n, e in shown.items() if plan.get(n, {}).get('source') == 'placed'}
    if flat is None:
        return np.zeros((0, 3)), [], []
    for sm in spec['seams']:
        names = [sm[k]['piece'] for k in ('a', 'b')]
        states = [plan.get(n, {}) for n in names]
        if (any(n not in visible or not v.get('seams') for n, v in zip(names, states)) or
                {v.get('source') for v in states} != {'placed', 'result'}):
            continue
        for name, state in zip(names, states):
            if state['source'] != 'result' or name in entries:
                continue
            lo, hi = ranges.get(name, (0, 0))
            if not 0 <= lo < hi <= len(co):
                continue
            tris = _garment_tris(ob, lo, hi)
            if len(tris):
                entries[name] = (flat[lo:hi], tris, co[lo:hi],
                                 ('result-seam', _jobseg['key'], _gtri['key'], name))
        if any(n not in entries for n in names):
            continue
        try:
            sides = [S.side_polyline(spec, sm[k], outlines, step=2.0) for k in ('a', 'b')]
            count = max(2, int(max(S.polyline_len(p) for p in sides) / 2.0) + 1)
            fa, fb = [side_points(spec, sm[k], outlines, count) for k in ('a', 'b')]
            queries = [_material_points(n, p, connected='line' in sm[k]) if plan[n]['source'] == 'result' else p
                       for n, p, k in zip(names, (fa, fb), ('a', 'b'))]
            if any(p is None for p in queries):
                continue
            A, B = [PLV.to_world(entries[n], p) for n, p in zip(names, queries)]
        except (KeyError, ValueError, IndexError):
            continue
        if A is None or B is None:
            continue
        color = OFF if not sm.get('enabled', True) else store.seam_color(sm)
        material = {n for n in names if plan[n]['source'] == 'result'}
        P, C, size = _ladder_np(A, B, fa, color, _arc_of(spec, outlines, sm['id'], names[0], entries, material))
        pos.append(P)
        colors.extend(C)
        ids.extend([sm['id']] * size)
        if bars is not None:
            _bars(bars, fa, size, sm['id'], spec)
    return (np.vstack(pos) if pos else np.zeros((0, 3))), colors, ids


def garment_seams(context, spec):
    """Current result seams plus placed and mixed-owner ladders; None without a visible result owner."""
    from . import dress as DR                   # imported here: dress -> placement -> this module
    ob = DR.garment(spec)
    if ob is None or ob.type != 'MESH':
        return None
    if not VV.object_decoration_allowed(context, ob):
        return None                         # visible placed owners can still supply their ladders
    from . import display_state as DS
    plan = DS.snapshot(spec, ob)
    job = DS.job(ob)
    # a run going: its own folder (written before the first frame), so the lines follow the shape as it moves -- a new
    # Dress links the garment to its result only at the end, and the lines stayed where the pieces were placed until
    # then (user 2026-10-14)
    rj = DR.AC9_OT_SimDress._running_job if DR.AC9_OT_SimDress.running() else None
    if rj and rj[0] == ob.name and os.path.exists(os.path.join(rj[1], RR.JOB)):
        job = rj[1]
    if job is None and not DS.result_names(ob):
        return None
    # pieces Reset on the garment and shown as placed objects again (dress.reset_to_placed, 2026-10-20): the garment's
    # seams without theirs, and the ladders of seams between two of them on the objects
    # (dress.shown_as_placed decides; with a result the garment's seams are always drawn, Fable review 2026-10-24:
    # read from the Mask, a Part to Seam that did not add it drew every piece wrapped on its cylinder)
    # (the pieces the result lacks count too: their placed objects' seams among themselves are drawn)
    visible = VV.world_names(context, spec, display=plan)
    hidden = sorted(n for n, v in plan.items() if v['source'] != 'result' or not v['seams'] or n not in visible)
    # hidden pieces: the garment is frozen (its mesh is its shape) and masked, so its own vertices are read
    # (dress.garment_co: the solver's vertices whatever modifiers a person put on the garment)
    gco = DR.garment_co(context, ob)
    n = len(gco)
    seg, col = _garment_segments(job, spec, n, store.get(context)[1], ob=ob)
    if seg is None:
        return [], []
    # garment_co has already read the coordinates. Include every vertex so local
    # edits and same-frame Live updates cannot leave the seam on an old shape.
    sample = hash(gco.tobytes())
    _garment_tris(ob, 0, n)
    key = (_jobseg['key'], _gtri['key'], bpy.context.scene.frame_current,
           np.array(ob.matrix_world).tobytes(), sample)
    if _gpos['key'] != key:
        co = gco.astype(np.float64)
        Mw = np.array(ob.matrix_world)
        co = co @ Mw[:3, :3].T + Mw[:3, 3]
        bars = []
        pos, cl, ids = _round_rungs(spec, co, seg, col, _jobseg['ids'], _jobseg.get('rung'), _jobseg.get('rng') or {}, bars=bars)
        _gpos['bars'] = bars
        _gpos.update(key=key, pos=pos, col=[c for c in cl for _ in (0, 1)], ids=ids, mixed=None, co=co)
    if not hidden:
        return _gpos['pos'], _gpos['col']
    outlines = store.get(context)[1]
    sh, sig = PLV.shown(context, spec, outlines)
    sh = {n: v for n, v in sh.items() if n in visible}
    owners = tuple(sorted((n, v['source'], v['seams']) for n, v in plan.items() if n in visible))
    mk = (_gpos['key'], tuple(hidden), sig, owners)
    if _gpos.get('mixed') is None or _gpos['mixed'][0] != mk:
        hs = set(hidden)
        side = {sm['id']: (sm['a']['piece'], sm['b']['piece']) for sm in spec['seams']}
        P = np.asarray(_gpos['pos'], float).reshape(-1, 2, 3)
        keep = [i for i, s_ in enumerate(_gpos['ids']) if not (set(side.get(s_, ())) & hs)]
        pos = P[keep].reshape(-1, 3)
        col = [_gpos['col'][2 * i + k] for i in keep for k in (0, 1)]
        ids = [_gpos['ids'][i] for i in keep]
        bars = [_gpos['bars'][i] for i in keep]
        enabled = {n for n, v in plan.items() if v['seams'] and v['source'] == 'placed' and n in visible}
        placed_bars = []
        Pp, Cp, Ip = placed_seams(spec, outlines, enabled, sh, bars=placed_bars)
        if len(Ip):
            both = [i for i, s_ in enumerate(Ip) if set(side.get(s_, ('', ''))) <= hs]
            if both:
                Pp = np.asarray(Pp, float).reshape(-1, 2, 3)[both].reshape(-1, 3)
                Cp = np.asarray(Cp, float).reshape(-1, 2, 4)[both].reshape(-1, 4)
                pos = np.vstack([pos, Pp])
                col = col + [tuple(c) for c in Cp]
                ids = ids + [Ip[i] for i in both]
                bars.extend(placed_bars[i] for i in both)
        Pm, Cm, Im = _mixed_ladders(spec, outlines, plan, visible, sh, ob, _gpos['co'], bars=bars)
        if Im:
            pos = np.vstack([pos, Pm])
            col = col + [tuple(c) for c in Cm]
            ids = ids + Im
        _gpos['mixed'] = (mk, pos, col, ids)
        _gpos['mixed_bars'] = bars
    _gpos['ids_shown'] = _gpos['mixed'][3]
    return _gpos['mixed'][1], _gpos['mixed'][2]


def _round_rungs(spec, co, seg, col, ids, rung, rng, open_mm=15.0, n=10, bars=None):
    """The garment's seam lines (points (2M, 3) m, color and seam id per line) with the rungs of a seam pulled round
    the body (spec seam 'path') that are still open -- longer than open_mm, as a seam turned round after the result was
    made -- drawn as arcs round its part's axis on its side (auto: away from its piece a's cloth), as the solver will
    pull them; a sewn rung is short and stays straight (user 2026-10-14: a round seam showed straight on the result)."""
    pos = co[seg.ravel()]
    if rung is None or len(rung) != len(seg) or not len(seg):
        if bars is not None:
            bars.extend([False] * len(seg))
        return pos, col, ids
    paths = {sm['id']: sm for sm in spec.get('seams', []) if sm.get('path') and sm.get('enabled', True)}
    if bars is not None:
        bars.extend(on and sid not in paths for on, sid in zip(rung, ids))
    if not paths:
        return pos, col, ids
    sid = np.asarray(ids, dtype=object)
    A, B = co[seg[:, 0]], co[seg[:, 1]]
    L = np.linalg.norm(A - B, axis=1) / PV.MM
    out_p, out_c, out_i = [pos.reshape(-1, 2, 3)], list(col), list(ids)
    keep = np.ones(len(seg), bool)
    for s_, sm in paths.items():
        m = rung & (sid == s_) & (L > open_mm)
        if not m.any():
            continue
        _gn, g = SPATH.guide_of(spec, sm)
        if g is None:
            continue
        side = sm['path'].get('side', 'auto')
        if side in SPATH.DIRS:
            sd = np.asarray(SPATH.DIRS[side], float)
        else:
            lo, hi = rng.get(sm['a']['piece'], (0, 0))
            if hi <= lo:
                continue
            R = np.asarray(g['R'], float)
            pc = co[lo:hi].mean(0) / PV.MM - np.asarray(g['o'], float)
            sd = -(pc - (pc @ R[2]) * R[2])
        Q = SPATH.arc_points(g, A[m] / PV.MM, B[m] / PV.MM, sd, n=n) * PV.MM
        keep &= ~m
        out_p.append(np.stack([Q[:, :-1], Q[:, 1:]], 2).reshape(-1, 2, 3))
        c = col[int(np.flatnonzero(m)[0])]
        out_c += [c] * (int(m.sum()) * n)
        out_i += [s_] * (int(m.sum()) * n)
    if len(out_p) == 1:
        return pos, col, ids
    k = np.flatnonzero(keep)
    P = np.vstack([out_p[0][k]] + out_p[1:]).reshape(-1, 3)
    if bars is not None:
        bars[:] = [bars[i] for i in k] + [False] * (len(P) // 2 - len(k))
    return P, [col[i] for i in k] + out_c[len(col):], [ids[i] for i in k] + out_i[len(ids):]


_notch3 = {'key': None}


def _result_rng(name):
    """The vertex range of piece `name` on the garment's result, from the verified seam index, or None. Its pattern
    coordinates are _jobseg['flat']: both are read together, never one from the mesh and one from a job file."""
    if _jobseg.get('flat') is None:
        return None
    return (_jobseg.get('rng') or {}).get(name)


def _decoration_plan(spec):
    """Decorations use the same geometry owner as the cloth, including legacy saved previews."""
    from . import display_state as DS
    plan = DS.snapshot(spec)
    return plan, tuple(sorted((n, v['source'], v['hidden']) for n, v in plan.items()))


def notches3d(context, spec, outlines, act, garment):
    """World (m) points of the selected seam's notches in 3D (user 2026-10-21: only the selected seam's, no switch):
    on the garment's result (garment: the 3D seams drawn are the garment's), each at the vertex nearest its pattern
    point (the vertices' flat coordinates); on a piece shown as a placed object, carried by its layout triangles;
    else on the cylinder wrap. (n, 3), maybe empty."""
    from .core import walk as W
    plan, owners = _decoration_plan(spec)
    visible = VV.world_names(context, spec, display=plan)
    pts = {}
    for k in ('a', 'b'):
        sd = act[k]
        if sd['piece'] not in visible:
            continue
        nts = W.side_notches(spec, sd, outlines)
        if nts and 'line' in sd:                 # an internal line's notches (0.8.0): where they are on the line
            from .core import draft as D, line_notch as LN
            it = D.internal(D.piece(spec, sd['piece']), sd['line'])
            pts.setdefault(sd['piece'], []).extend(LN.point(it, n['u']) for _u, n in nts)
        elif nts:
            ol = outlines[sd['piece']]
            pts.setdefault(sd['piece'], []).extend(
                np.asarray(ol.at(np.array([W.notch_s(ol, n)]))).reshape(2) for _u, n in nts)
    if not pts:
        return np.zeros((0, 3))
    sh, sig = PLV.shown(context, spec, outlines)
    gk = _gpos['key'] if garment else None
    key = (store._cache['key'], act['id'], gk, sig, visible, owners)
    if _notch3['key'] == key:
        return _notch3['P']
    from . import dress as DR
    ob = DR.garment(spec) if garment else None
    out = []
    gco = None
    for name, Q in pts.items():
        Q = np.asarray(Q, float)
        P = None
        source = plan.get(name, {}).get('source', 'none')
        if source == 'result' and ob is not None and _result_rng(name):
            try:
                if gco is None:
                    # the ranges and the pattern coordinates come from one verified index (_jobseg): read apart,
                    # one from the mesh and one from an older job, they put the points on other pieces
                    flat = _jobseg['flat']
                    gco = DR.garment_co(context, ob).astype(np.float64)
                    Mw = np.array(ob.matrix_world)
                    gco = gco @ Mw[:3, :3].T + Mw[:3, 3]
                lo, hi = _jobseg['rng'][name]
                Q = _material_points(name, Q)
                if Q is None:
                    continue
                d = ((Q[:, None, :] - flat[lo:hi][None, :, :]) ** 2).sum(2)
                P = gco[lo + d.argmin(1)]
            except Exception:
                P = None
        elif source == 'placed' and name in sh:
            P = PLV.to_world(sh[name], Q)
        elif source == 'proxy':
            pl = spec.get('placement', {}).get(name)
            P = laid_mm(spec, pl, Q, wrap_radii(spec, outlines).get(name), outline_B(outlines, name))
            P = P * PV.MM if P is not None else None
        if P is not None:
            out.append(np.asarray(P, float).reshape(-1, 3))
    P = np.vstack(out) if out else np.zeros((0, 3))
    _notch3.update(key=key, P=P)
    return P


_iline3 = {'key': None}
_gtri = {'key': None}
ILINE_STEP_MM = 3.0


def _garment_tris(ob, lo, hi):
    """The garment mesh's triangles among the vertices lo..hi (a piece), indexed from lo."""
    me = ob.data
    # by what the mesh is made of (mesh_signature; a face of four or more corners adds the positions it is cut by)
    owner = (ob.as_pointer(), me.as_pointer(), mesh_signature(ob), _generation[0])
    if _gtri.get('owner') == owner:
        T = _gtri['T']
        if lo == 0 and hi == len(me.vertices):
            return T
        return _tris_slice(T, lo, hi)
    connectivity, ngons = PLV._connectivity_key(me)
    co_key = None
    if ngons:
        coordinates = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', coordinates)
        co_key = hash(coordinates.tobytes())
    key = (ob.as_pointer(), me.as_pointer(), connectivity, co_key)
    if _gtri['key'] != key:
        me.calc_loop_triangles()
        T = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get('vertices', T)
        _gtri.update(key=key, T=T.reshape(-1, 3))
    _gtri['owner'] = owner
    T = _gtri['T']
    if lo == 0 and hi == len(me.vertices):
        return T
    return _tris_slice(T, lo, hi)


def _tris_slice(T, lo, hi):
    """T's rows with all three corners in lo..hi, in T's order, indexed from lo: the same rows as the 2D mask, from
    each row's lowest and highest corner (worked out once per T) and kept per piece (40 masks of the whole garment
    were 0.06-0.09 s of the redraw after each carry, 2026-12-21)."""
    k = _gtri.get('slices')
    if k is None or k[0] is not T:
        k = _gtri['slices'] = (T, T.min(1), T.max(1), {})
    hit = k[3].get((lo, hi))
    if hit is None:
        hit = T[(k[1] >= lo) & (k[2] < hi)] - lo
        hit.setflags(write=False)                   # shared by the callers now: one writing into it raises
        k[3][(lo, hi)] = hit
    return hit


def _dense(pts):
    """A pattern polyline (mm) with a point every ILINE_STEP_MM, so it bends with the cloth."""
    P0 = np.asarray(pts, float)
    Q = [P0[0]]
    for a, b in zip(P0[:-1], P0[1:]):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / ILINE_STEP_MM)))
        Q += [a + (b - a) * (k / n) for k in range(1, n + 1)]
    return np.asarray(Q, float)


_ibind = {}


def _bind(Q, F, T, k=16):
    """(vertex ids (n, 3), weights (n, 3)) of flat points Q in the flat triangles (F, T): the containing or nearest
    triangle among the k with the nearest centers, weights clamped -- dress._bary_map's rule, kept so it is applied
    to each frame's positions without searching again."""
    from mathutils.kdtree import KDTree
    Q = np.asarray(Q, np.float64)
    A, B, C = F[T[:, 0]], F[T[:, 1]], F[T[:, 2]]
    cen = (A + B + C) / 3.0
    k = min(k, len(T))
    tree = KDTree(len(T))
    for t, c in enumerate(cen):
        tree.insert((float(c[0]), float(c[1]), 0.0), t)
    tree.balance()
    cand = np.array([[i for _co, i, _d in tree.find_n((float(q[0]), float(q[1]), 0.0), k)] for q in Q], np.int64)
    a, v0, v1 = A[cand], B[cand] - A[cand], C[cand] - A[cand]
    v2 = Q[:, None, :] - a
    d00 = (v0 * v0).sum(-1); d01 = (v0 * v1).sum(-1); d11 = (v1 * v1).sum(-1)
    d20 = (v2 * v0).sum(-1); d21 = (v2 * v1).sum(-1)
    den = d00 * d11 - d01 * d01
    with np.errstate(divide='ignore', invalid='ignore'):
        v = (d11 * d20 - d01 * d21) / den
        w = (d00 * d21 - d01 * d20) / den
    u = 1 - v - w
    worst = np.nan_to_num(np.minimum(np.minimum(u, v), w), nan=-np.inf)
    j = np.argmax(worst, 1)
    r = np.arange(len(Q))
    W = np.clip(np.stack([u[r, j], v[r, j], w[r, j]], 1), 0, 1)
    W /= np.maximum(W.sum(1, keepdims=True), 1e-12)
    return T[cand[r, j]], W


def _lines_to_3d(context, spec, outlines, name, Qs, garment, sh, memo):
    """World (m) polylines of the pattern polylines Qs (mm) of piece `name`: on the garment's result inside its
    piece's triangles (barycentric on the flat coordinates, so a line follows the cloth between vertices), on a placed
    piece's object, else on the cylinder wrap -- as the 3D notches. memo keeps the garment's reads for one call.
    A list as Qs (an entry None where a line could not be carried)."""
    from . import dress as DR
    if 'ob' not in memo:
        memo['ob'] = DR.garment(spec) if garment else None
    if 'plan' not in memo:
        memo['plan'] = _decoration_plan(spec)[0]
    ob = memo['ob']
    source = memo['plan'].get(name, {}).get('source', 'none')
    if source == 'result' and ob is not None and _result_rng(name):
        try:
            if 'flat' not in memo:
                # ranges and flat from the same verified index (see notches3d)
                memo['bind_key'] = (store._cache['key'], _jobseg['key'])
                memo['flat'] = np.asarray(_jobseg['flat'], np.float64)
                gco = DR.garment_co(context, ob).astype(np.float64)
                Mw = np.array(ob.matrix_world)
                memo['co'] = gco @ Mw[:3, :3].T + Mw[:3, 3]
            lo, hi = _jobseg['rng'][name]
            T = _garment_tris(ob, lo, hi)
            if not len(T):
                return [None] * len(Qs)
            # the lines bound once to the piece's flat triangles (kept while the pattern, the mesh and these lines
            # stay; each frame only the positions change). The key holds the lines themselves: keyed by the piece
            # only, a line picked after another was drawn through the other's points.
            queries = [_material_points(name, Q, connected=True) for Q in Qs]
            valid = [i for i, Q in enumerate(queries) if Q is not None]
            if not valid:
                return [None] * len(Qs)
            Qa = np.vstack([queries[i] for i in valid])
            bk = (memo.get('bind_key'), name, lo, hi, len(T), hash(Qa.tobytes()))
            if _ibind.get(bk) is None:
                if len(_ibind) > 256:
                    _ibind.clear()
                _ibind[bk] = _bind(Qa, memo['flat'][lo:hi], T)
            V, W = _ibind[bk]
            X = memo['co'][lo:hi]
            P = (W[:, :, None] * X[V]).sum(1)
            out = [None] * len(Qs)
            for i, line in zip(valid, np.split(P, np.cumsum([len(Qs[i]) for i in valid])[:-1])):
                out[i] = line
            return out
        except Exception:
            return [None] * len(Qs)
    if source == 'placed' and name in sh:
        return [PLV.to_world(sh[name], Q) for Q in Qs]
    if source != 'proxy':
        return [None] * len(Qs)
    pl = spec.get('placement', {}).get(name)
    r = wrap_radii(spec, outlines).get(name)
    out = []
    for Q in Qs:
        P = laid_mm(spec, pl, Q, r, outline_B(outlines, name))
        out.append(P * PV.MM if P is not None else None)
    return out


def ilines_picked3d(context, spec, outlines, garment):
    """World (m) polylines ([(n, 3)]) of the internal lines picked in Edit Pieces, in 3D: the one picked and those
    added with Shift (user 2026-11-14: several picked showed only one). Lines whose piece is not in 3D are left out."""
    from . import draft_tool as DT
    picked = [(DT._isel['piece'], DT._isel['line'])] + list(DT._imore)
    picked = [(n, l) for n, l in picked if n]
    sh, sig = PLV.shown(context, spec, outlines)
    gk = _gpos['key'] if garment else None
    plan, owners = _decoration_plan(spec)
    key = (store._cache['key'], tuple(picked), gk, sig, owners)
    if _iline3['key'] == key:
        return _iline3['P']
    visible = VV.world_names(context, spec, display=plan) if picked else ()
    by = {}
    for name, lid in picked:
        if name not in outlines or name not in visible:
            continue
        pc = next((x for x in spec['pieces'] if x['name'] == name), None)
        it = next((x for x in (pc or {}).get('internals', []) if x.get('id') == lid), None)
        if it is not None and len(it.get('pts', [])) >= 2:
            by.setdefault(name, []).append(_dense(it['pts']))
    memo, out = {'plan': plan}, []
    for name, Qs in by.items():
        for P in _lines_to_3d(context, spec, outlines, name, Qs, garment, sh, memo):
            if P is not None:
                P = np.asarray(P, float).reshape(-1, 3)
                if len(P) > 1 and np.isfinite(P).all():
                    out.append(P)
    _iline3.update(key=key, P=out)
    return out


_ilines3 = {'key': None}
from .core.tool_policy import INTERNAL_COLOR
ILINES_3D = INTERNAL_COLOR      # deep blue: reads on white cloth and stays apart from the orange picked lines


def ilines3d(context, spec, outlines, garment):
    """Segments (world m, (2n, 3) pairs) of every internal line of every piece shown in 3D, thin, as the pattern
    draws them (user 2026-11-14; Overlays > Internal Lines in 3D). Baselines are left out, as on the pattern."""
    plan, owners = _decoration_plan(spec)
    visible = VV.world_names(context, spec, display=plan)
    sh, sig = PLV.shown(context, spec, outlines)
    gk = _gpos['key'] if garment else None
    key = (store._cache['key'], gk, sig, visible, owners)
    if _ilines3['key'] == key:
        return _ilines3['P']
    if _ilines3.get('qkey') != store._cache['key']:       # the lines in mm, made again only when the pattern changes
        _ilines3.update(qkey=store._cache['key'], Q={
            pc['name']: [_dense(it['pts']) for it in pc.get('internals', [])
                         if it.get('kind') != 'baseline' and len(it.get('pts', [])) >= 2]
            for pc in spec['pieces']})
    memo, segs = {'plan': plan}, []
    for pc in spec['pieces']:
        name = pc['name']
        if name not in visible or name not in outlines or not pc.get('enabled', True):
            continue
        Qs = _ilines3['Q'].get(name)
        if not Qs:
            continue
        for P in _lines_to_3d(context, spec, outlines, name, Qs, garment, sh, memo):
            if P is None:
                continue
            P = np.asarray(P, float).reshape(-1, 3)
            if len(P) < 2:
                continue
            S2 = np.stack([P[:-1], P[1:]], 1)
            S2 = S2[np.isfinite(S2).all((1, 2))]          # a point the mapping could not carry drops its segments
            if len(S2):
                segs.append(S2.reshape(-1, 3))
    P = np.vstack(segs) if segs else np.zeros((0, 3))
    _ilines3.update(key=key, P=P, batch=None, bkey=None)
    return P


def seams3d(g, gs):
    """The 3D seam lines drawn now: (points, colors, seam id per line, cache key) -- the garment's when it has a
    result (gs from garment_seams), else the placed pieces' ladders."""
    if gs is None:
        return g['p3'], g['p3c'], g['p3id'], g['k3']
    ids = _gpos.get('ids_shown') if _gpos.get('mixed') is not None and gs[0] is _gpos['mixed'][1] else _gpos.get('ids', [])
    return gs[0], gs[1], (ids if len(gs[0]) else []), (_gpos['key'], id(gs[0]))


_seam_lod = {'key': None}


def visible_seams3d(context, spec, g, gs):
    """One subset for both display and picking; rails and picked seams stay complete."""
    p, c, ids, key = seams3d(g, gs)
    from . import display_style as DS
    spacing = DS.value(context, 'display_rung_px') if DS.enabled(context) else 0.0
    if not len(p) or spacing <= 0:
        return p, c, ids, key
    bars = (g.get('p3bars') if gs is None else _gpos.get('mixed_bars')
            if _gpos.get('mixed') is not None and gs[0] is _gpos['mixed'][1] else _gpos.get('bars'))
    act = store.active_seam(context, spec)
    selected = frozenset(store.seam_more) | ({act['id']} if act else set())
    matrix = np.array(context.region_data.perspective_matrix)
    viewport = (context.region.width, context.region.height)
    token = (id(p), key, selected, spacing, matrix.tobytes(), viewport)
    if _seam_lod['key'] != token:
        from .core.seam_density import rung_mask
        keep = rung_mask(p, ids, bars, matrix, viewport, selected, spacing)
        vertices = np.repeat(keep, 2)
        result = (np.asarray(p)[vertices], np.ascontiguousarray(np.asarray(c, dtype=np.float32)[vertices]), np.asarray(ids)[keep], token)
        _seam_lod.update(key=token, result=result, keep=keep)
    return _seam_lod['result']


def pick3d(context, spec, mx, my, px=8.0, current=None):
    """The seam id of the 3D seam line under region pixel (mx, my), within px pixels and not hidden behind the body
    or the cloth (the line's point is no more than 10 mm behind what the view ray hits first): the nearest, or -- the
    nearest being `current`, the selected one -- the next nearest. 3D lines lie close on screen, so the selected seam
    is often within reach and the pattern's rule (cycle whenever it is among them) picked a neighbor 2 of 8 times.
    None when there is none."""
    region, rv3d = context.region, context.region_data
    if region is None or rv3d is None:
        return None
    outlines = store.get(context)[1]
    g = _build(context, spec, outlines)
    p3, _c, ids3, _k = visible_seams3d(context, spec, g, garment_seams(context, spec))
    if not len(p3):
        return None
    P = np.asarray(p3, float)
    H = np.c_[P, np.ones(len(P))] @ np.array(rv3d.perspective_matrix).T
    front = H[:, 3] > 1e-6
    S2 = (H[:, :2] / np.where(front, H[:, 3], 1.0)[:, None] * 0.5 + 0.5) * [region.width, region.height]
    a, b = S2[0::2], S2[1::2]
    ab = b - a
    q = np.array([mx, my], float)
    t = np.clip(((q - a) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-9), 0, 1)
    d = np.linalg.norm(a + t[:, None] * ab - q, axis=1)
    ok = front[0::2] & front[1::2] & (d <= px)
    if not ok.any():
        return None
    o = region_2d_to_origin_3d(region, rv3d, (mx, my))
    dg = context.evaluated_depsgraph_get()
    found = []
    for i in np.argsort(np.where(ok, d, np.inf))[:int(ok.sum())]:
        X = P[2 * i] + t[i] * (P[2 * i + 1] - P[2 * i])
        v = Vector(X) - o
        dist = v.length
        hit, loc = context.scene.ray_cast(dg, o, v.normalized(), distance=dist + 1.0)[:2]
        if hit and (loc - o).length < dist - 0.010:
            continue                                # behind the body or another layer of cloth
        if ids3[i] not in found:
            found.append(ids3[i])
    if not found:
        return None
    if found[0] == current and len(found) > 1:     # clicked on the selected one: the next there
        return found[1]
    return found[0]


def _lift(P, rv3d):
    """Points moved LIFT_MM towards the eye (drawn with the depth test, they sit just in front of their cloth)."""
    P = np.asarray(P, float)
    Vi = np.array(rv3d.view_matrix.inverted())
    if rv3d.is_perspective:
        d = Vi[:3, 3][None] - P
        d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
    else:
        d = np.broadcast_to(Vi[:3, 2], P.shape)
    return P + d * (LIFT_MM * PV.MM)


def _build(context, spec, outlines):
    global _geo
    visible = VV.pattern_names(context, spec)
    from . import display_state as DS
    display = DS.snapshot(spec)
    world_names = VV.world_names(context, spec, display=display)
    world_visible = VV.allows_world(context, spec)
    body = getattr(context.scene.ac9_cloth_sim, 'body', None)
    # the guides belong to the body: with no body set they are not drawn (a cylinder shown round an avatar that is not
    # the body offered a placement the run then refused, user 2026-11-30)
    guides_visible = VV.object_decoration_allowed(context, body) if body is not None else False
    light = light_paper(context)
    visibility = (visible, world_names, world_visible, guides_visible, light)
    if visibility not in _geo_views:
        if len(_geo_views) >= 16:
            _geo_views.clear()
        _geo_views[visibility] = {'key': None}
    _geo = _geo_views[visibility]
    props = context.scene.ac9_cloth_sim
    M = np.array(PV.layout_matrix(context))
    act = store.active_seam(context, spec)
    shown = frozenset(n for n, v in display.items() if v['source'] == 'placed')
    from . import dress as DR
    gob = DR.garment(spec)
    on_g = DS.result_names(gob)
    more = frozenset(store.seam_more)
    hid = frozenset(n for n, v in display.items() if v.get('hidden'))
    key = (store._cache['key'], M.tobytes(), act['id'] if act else None, props.seam_index, props.show_guides, shown,
           on_g, more, visibility, context.scene.unit_settings.length_unit, hid)   # the labels are in the unit
    if _geo['key'] == key:
        return _placed3d(context, spec, outlines) if world_visible else _geo
    enabled = {pc['name'] for pc in spec['pieces'] if pc.get('enabled', True)}

    def world(P2):
        P2 = np.asarray(P2, float) * PV.MM
        H = np.c_[P2, np.zeros(len(P2)), np.ones(len(P2))]
        return (H @ M.T)[:, :3]

    pos, col, apos, acol, checks = [], [], [], [], []
    decor, dcol = [], []
    for i, sm in enumerate(spec['seams']):
        if sm['a']['piece'] not in enabled or sm['b']['piece'] not in enabled:
            continue
        # the hue from the seam's group / id (core/seam_edit.py): the same in the seam list, and kept when other
        # seams are added or deleted. A seam to check keeps its color and gets a "!" by its middle (user 2026-11-15:
        # drawn all orange, the flagged seams read as one more seam color, and most of a garment from a BOM was)
        c = OFF if not sm.get('enabled', True) else pattern_color(sm, context, light)
        flagged = bool(sm.get('check'))
        is_act = act is not None and (sm['id'] == act['id'] or sm['id'] in more)
        # a dart switched off (marked, not sewn; user 2026-10-21): its legs dashed, 4 mm on / 4 mm off
        dashed = not sm.get('enabled', True) and sm['a']['piece'] == sm['b']['piece']
        for k in ('a', 'b'):
            if sm[k]['piece'] not in visible:
                continue
            try:
                P = world(S.side_polyline(spec, sm[k], outlines, step=2.0))
            except Exception:
                continue
            if flagged and len(P):
                checks.append(P[len(P) // 2])
                flagged = False                         # one mark for the seam, by its first side shown
            tgt_p, tgt_c = (apos, acol) if is_act else (pos, col)
            for j, (u, v) in enumerate(zip(P[:-1], P[1:])):
                if dashed and j % 4 >= 2:
                    continue
                tgt_p += [u, v]
                tgt_c += [c, c]
            # Routine direction marks stay present, but thinner than the seam itself. Selected, flagged and
            # disabled seams keep their existing marks. `flagged` above is consumed after drawing one warning.
            mark_p, mark_c = ((decor, dcol) if not is_act and not sm.get('check') and sm.get('enabled', True)
                              else (tgt_p, tgt_c))
            for q in _arrow(P) + _tick(P):
                mark_p.append(q)
                mark_c.append(c)
    join, alab = [], []
    if act is not None and all(act[k]['piece'] in visible for k in ('a', 'b')):
        # the selected seam: its two ends joined by dotted lines, each side's length at its middle and
        # the difference (a / b) on the dotted line between the two sides' middles
        try:
            pa = S.side_polyline(spec, act['a'], outlines, step=2.0)
            pb = S.side_polyline(spec, act['b'], outlines, step=2.0)
            ma, mb = world(pa), world(pb)
            for u, v in ((ma[0], mb[0]), (ma[-1], mb[-1])):
                join += _dashes(u, v)
            la, lb = S.polyline_len(pa), S.polyline_len(pb)
            ca, cb = ma[len(ma) // 2], mb[len(mb) // 2]
            # A / B named on the pattern (user 2026-10-20: which side is A was not shown anywhere)
            from . import units as U                    # the scene's length unit (user 2026-11-11)
            n = lambda v, sg=False: U.num(context, v, signed=sg)
            alab = [(ca, f"A  {n(la)}"), (cb, f"B  {n(lb)}"),
                    (0.5 * (ma[0] + mb[0]), f"{n(la - lb, True)}  ({n(la)} / {n(lb)})")]
        except Exception:
            join, alab = [], []
    # the guides' named points are not drawn (user 2026-10-15: they were spread along the arms and legs by fixed
    # fractions, not from the body, and nothing snaps to them any more; the measures still read their heights)
    gitems = []
    if props.show_guides:
        # a guide added at the 3D cursor is not the body's (core/guide_kind.attached): drawn in the 3D view with no body
        for k, g in spec.get('guides', {}).items():
            if guides_visible if GK.attached(k, g) else world_visible:
                gitems.append((k, g, LIGHT_GUIDES if light else GUIDE_COLS))
    placed, pcol, pnew, pncol, fills = [], [], [], [], {}
    rad = wrap_radii(spec, outlines)
    for i, pc in enumerate(spec['pieces']):
        if not world_visible:
            break
        state = display[pc['name']]
        if pc['name'] not in world_names or state['source'] != 'proxy' or not state['solid']:
            continue
        P = wrapped_outline(spec, outlines, pc['name'], radii=rad)
        if P is None:
            continue
        c = _palette(i * 3 + 1)
        seg = [p for u, v in zip(P[:-1], P[1:]) for p in (u, v)]
        placed += seg
        pcol += [c] * len(seg)
        if pc['name'] not in on_g:                 # not on the dressed garment (added after it): drawn over it too
            pnew += seg
            pncol += [c] * len(seg)
        F = wrapped_fill(spec, outlines, pc['name'], radii=rad)
        if F is not None:
            fills[pc['name']] = (F.astype(np.float32), c, pc['name'] not in on_g)
    # a piece edited symmetrically (user 2026-10-21): its center line dashed, so the switch is seen on the pattern
    from .core import draft as DR
    center = []
    for pc in spec['pieces']:
        if pc['name'] in visible and pc['name'] in enabled and DR.symmetric_edit(pc) is not None:
            c, ax = DR.self_axis(pc)                # turned with the piece (user 2026-10-27)
            s = (DR.corners_all(pc) - c) @ ax
            u, v = world([c + (s.min() - 10.0) * ax, c + (s.max() + 10.0) * ax])
            center += _dashes(u, v)
    labels = []
    for pc in spec['pieces']:
        if pc['name'] not in visible:
            continue
        B = outlines[pc['name']].B
        labels.append((world([B.mean(0)])[0], pc.get('label') or pc['name'], pc['name'] in enabled,
                       pc['name'] in hid, pc['name']))
    _geo.update(key=key, pos=pos, col=col, apos=apos, acol=acol, decor=decor, dcol=dcol, join=join, light=light, labels=labels, alab=alab, checks=checks,
                gitems=gitems, placed=placed, pcol=pcol, pnew=pnew, pncol=pncol, enabled=enabled, k3=None,
                center=center, fills=fills, p3=(), p3c=(), p3id=(), world_names=world_names)
    return _placed3d(context, spec, outlines) if world_visible else _geo


def _placed3d(context, spec, outlines):
    """The placed seam ladders in _geo, made again only when the spec or a placed object (placed_view.shown) moved."""
    sh, sig = PLV.shown(context, spec, outlines)
    visible = _geo['world_names']
    sh = {n: v for n, v in sh.items() if n in visible}
    k3 = (_geo['key'], sig)
    if _geo.get('k3') != k3:
        bars = []
        p3, p3c, p3id = placed_seams(spec, outlines, _geo['enabled'] & visible, sh, bars=bars)
        _geo.update(p3=p3, p3c=p3c, p3id=p3id, p3bars=bars, k3=k3)
    return _geo


def _batch(g, name, sh, pos, col):
    """A line batch of _geo made once per its key (it was made on every redraw: 4.4 ms of the 4.7 ms the overlay took
    with a shirt's pattern shown, measured 2026-10-14)."""
    k = 'b_' + name
    if g.get(k + '_key') != g['key']:
        g[k] = batch_for_shader(sh, 'LINES', {'pos': np.ascontiguousarray(np.reshape(pos, (-1, 3)), np.float32),
                                              'color': np.ascontiguousarray(np.reshape(col, (-1, 4)), np.float32)})
        g[k + '_key'] = g['key']
    return g[k]


_fill = {'key': None}
FILL_FRONT, FILL_BEHIND, FILL_SEL = 0.22, 0.07, 0.45    # alpha: in front of the body, seen through it, selected


def _draw_fills(context, g, only_new=False):
    """The placed pieces filled: once seen through everything (dim), once with the depth test (in front of the body,
    brighter); the selected pieces brighter (user 2026-10-22)."""
    from . import selection as SEL
    sel = set(SEL.pieces(context))
    names = [n for n, f in g['fills'].items() if f[2] or not only_new]
    key = (g['key'], only_new, frozenset(sel & set(names)))
    sh = gpu.shader.from_builtin('SMOOTH_COLOR')
    if _fill['key'] != key:
        b = {}
        for which, a_front in (('front', FILL_FRONT), ('behind', FILL_BEHIND)):
            P, C = [], []
            for n in names:
                F, c, _ = g['fills'][n]
                a = FILL_SEL if n in sel else a_front
                if which == 'behind':
                    a = a * 0.5 if n in sel else a
                P.append(F)
                C.append(np.tile(np.array([c[0], c[1], c[2], a], np.float32), (len(F), 1)))
            b[which] = batch_for_shader(sh, 'TRIS', {'pos': np.vstack(P), 'color': np.vstack(C)}) if P else None
        _fill.update(key=key, **b)
    if _fill['behind'] is None:
        return
    gpu.state.depth_mask_set(False)
    gpu.state.depth_test_set('NONE')
    _fill['behind'].draw(sh)
    gpu.state.depth_test_set('LESS_EQUAL')
    _fill['front'].draw(sh)
    gpu.state.depth_test_set('NONE')


def master(props, domain):
    """The Overlays eye of a destination, 'PATTERN' or 'WORLD' (overlay_policy.MASTER_KEYS; user 2026-11-29): the one
    place that reads it."""
    return props is not None and bool(getattr(props, OP.master_key(domain), True))


def master_here(context, props):
    """The eye of what this view draws, for a drawing that draws both (piece colors, tapes, diagnosis): the Work
    Screen's pattern view the pattern's, its 3D view 3D's; a view elsewhere shows both, so either."""
    from . import toolbar as TB
    view = TB._work_view(context)
    if view is not None:
        return master(props, view)
    return master(props, 'PATTERN') or master(props, 'WORLD')


def shows(props, kind, context=None):
    """One kind of overlay is drawn: its destination's eye and that kind's switch (properties.py). A kind for both
    reads the eye of the view drawing (master_here)."""
    if props is None or not getattr(props, kind):
        return False
    domain = OP.BY_KEY[kind]['domain'] if kind in OP.BY_KEY else 'BOTH'
    if domain in ('PATTERN', 'WORLD'):
        return master(props, domain)
    return master_here(context or bpy.context, props)


GONE = (1.0, 0.25, 0.2, 1.0)        # a piece whose flat object was deleted with Blender's X


def _gone(context):
    """[(name, world outline closed)] of the pieces whose flat objects are gone (Blender's own X / Del; the pattern
    still has them). Drawn whatever the overlay switches say (user 2026-10-27: a tester lost a piece's face and
    could not edit it, the warning was only in the Pieces list)."""
    spec, outlines = store.get(context)
    if not spec:
        return []
    from . import draft_tool as DT
    names = DT.missing_pieces(context, spec)
    if not names or not VV.allows_pattern(context):
        return []
    M = PV.layout_matrix(context)
    out = []
    for nm in names:
        ol = outlines.get(nm) if outlines else None
        if ol is not None and len(ol.B) > 2:
            W = PV.to_world(M, ol.B)
            out.append((nm, W + W[:1]))
    return out


def _draw_gone_view(context):
    gone = _gone(context)
    if not gone:
        return
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')
    sh = gpu.shader.from_builtin('POLYLINE_SMOOTH_COLOR')
    sh.bind()
    sh.uniform_float('viewportSize', (context.region.width, context.region.height))
    seg = [tuple(p) for _, W in gone for u, v in zip(W[:-1], W[1:]) for p in (u, v)]
    for w, c in ((7.0, (0.0, 0.0, 0.0, 0.8)), (3.5, GONE)):
        sh.uniform_float('lineWidth', w)
        batch_for_shader(sh, 'LINES', {'pos': seg, 'color': [c] * len(seg)}).draw(sh)
    gpu.state.blend_set('NONE')


def _draw_hidden_px(context):
    """'Hidden in 3D' on each flat piece hidden in the 3D view (piece_hide), whatever the overlay switches say: the
    faint piece alone was not told apart from an Off one in a file with the overlays off."""
    from . import piece_hide as PH
    spec = store.get(context)[0]
    hid = PH.names(context.scene, spec) if spec else frozenset()
    if not hid:
        return
    visible = VV.pattern_names(context, spec)
    if not visible & hid:
        return
    from .i18n import tx
    from . import text_band
    outlines = store.get(context)[1]
    M = np.array(PV.layout_matrix(context))
    region, rv3d = context.region, context.region_data
    fid = 0
    blf.size(fid, 13)
    t = tx("Hidden in 3D")
    w, _ = blf.dimensions(fid, t)
    items = []
    for n in sorted(hid & visible):
        ol = outlines.get(n)
        if ol is None:
            continue
        c = np.asarray(ol.B, float).mean(0) * PV.MM
        p = M @ np.array([c[0], c[1], 0.0, 1.0])
        xy = location_3d_to_region_2d(region, rv3d, Vector(p[:3]))
        if xy is not None:
            items.append((xy[0] - w / 2, xy[1] - 19, t, (1.0, 1.0, 1.0, 0.95)))
    text_band.draw(fid, items)


def _gone_problem(context):
    """The deleted pieces at the top center (say.problem): the pattern view only (a pattern problem)."""
    from .i18n import tx
    gone = _gone(context)
    if not gone:
        return None
    # how to delete one (user 2026-11-12), in two lines (user 2026-12-10: six lines were too many)
    return [tx("{0} piece object(s) deleted: restore them in the AC9 Run panel or the sidebar", len(gone)),
            tx("Delete pieces with X in an AC9 tool (X in Blender's own tools deletes only the object)")]


def _draw_gone_px(context):
    """The deleted pieces' names on the pieces themselves (the banner is _gone_problem)."""
    from .i18n import tx
    gone = _gone(context)
    if not gone:
        return
    region, rv3d = context.region, context.region_data
    fid = 0
    blf.size(fid, 13)
    for nm, W in gone:                               # on the piece itself
        c = sum(W[:-1], Vector()) / (len(W) - 1)
        xy = location_3d_to_region_2d(region, rv3d, c)
        if xy is None:
            continue
        txt = tx("{0}: object deleted", nm)
        w, _ = blf.dimensions(fid, txt)
        blf.color(fid, 0.0, 0.0, 0.0, 0.9)
        blf.position(fid, xy[0] - w / 2 + 1, xy[1] - 19, 0)
        blf.draw(fid, txt)
        blf.color(fid, *GONE)
        blf.position(fid, xy[0] - w / 2, xy[1] - 18, 0)
        blf.draw(fid, txt)


def _frames_problem(context):
    """At the top center (say.problem) while the garment is in Sculpt / Edit Mode with its frames playing: edits made
    there do not show (REVIEW_fable_edit_frame_ux_2026-11-02 B: told, the frames not switched off by itself). Every
    3D view (a garment problem, the garment may show in either)."""
    from . import dress as D
    from .i18n import tx
    if not D.frames_hide_edits(context):
        return None
    # both ways out (user 2026-11-29, REVIEW_fable_sim_frames_settings 2): fix the frame shown, or drop the frames
    return [tx("Frames are playing: edits in Sculpt / Edit Mode will not show"),
            tx("Press {0} first (Ctrl+Z plays them again), or {1} if the frames are not needed",
               tx(D.FIX_FRAME_NAME), tx(D.DELETE_FRAMES_NAME))]


def _tool_tab_seam(context):
    """Whether the Tool tab shows a seam now (its AC9 Seam panel)."""
    try:
        from . import tool_tab as TT
        return TT.resolve(context, store.get(context)[0]) == 'SEAM'
    except Exception:
        return False


def _draw_view():
    context = bpy.context
    props = getattr(context.scene, 'ac9_cloth_sim', None)
    if props is not None:
        _draw_gone_view(context)
    from . import toolbar as TB
    flat_seams = TB.pattern_seams(context) if props is not None else False
    # the seam shown in the Tool tab (picked from an internal line or the lists) is drawn in every tool: with the
    # seams hidden, a seam picked there was not seen anywhere (user 2026-11-29)
    one_seam = (not flat_seams and master_here(context, props) and _tool_tab_seam(context))
    decorations = (shows(props, 'show_overlay') or shows(props, 'show_guides') or shows(props, 'show_lengths')
                   or shows(props, 'show_internal_3d'))
    if not (flat_seams or one_seam or decorations):
        return
    seams = shows(props, 'show_overlay')
    from . import guide_edit as GE                  # (guide_edit imports this module)
    spec, outlines = store.get(context)
    if not spec or PV.layout_empty(context) is None:
        return
    g = _build(context, spec, outlines)
    world_visible = VV.allows_world(context, spec)
    region = context.region
    vs = (region.width, region.height)
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')
    sh = gpu.shader.from_builtin('POLYLINE_SMOOTH_COLOR')
    sh.bind()
    sh.uniform_float('viewportSize', vs)
    if g['pos'] and flat_seams:
        sh.uniform_float('lineWidth', 3.0)
        _batch(g, 'pos', sh, g['pos'], g['col']).draw(sh)
        if g.get('decor'):
            sh.uniform_float('lineWidth', 2.0)
            _batch(g, 'decor', sh, g['decor'], g['dcol']).draw(sh)
    if g.get('center') and decorations:
        sh.uniform_float('lineWidth', 1.5)
        _batch(g, 'center', sh, g['center'], [(1.0, 0.8, 0.3, 0.9)] * len(g['center'])).draw(sh)
    if g['apos'] and (flat_seams or one_seam):
        # the selected seam: white under, its own color on top (both sides read as one seam)
        sh.uniform_float('lineWidth', 8.0)
        _batch(g, 'apos_w', sh, g['apos'], [ACTIVE] * len(g['apos'])).draw(sh)
        sh.uniform_float('lineWidth', 4.0)
        _batch(g, 'apos', sh, g['apos'], g['acol']).draw(sh)
    if world_visible and GE.editing() and shows(props, 'show_guides'):
        # Edit Guides: drawn from the objects as they are moved, brighter
        owners = {n: ob for n, ob in GE.objects().items() if VV.object_decoration_allowed(context, ob)}
        picked = set(GE.picked())
        light = g['light']
        key = (tuple((n, tuple(map(tuple, ob.matrix_world)), ob.get('ac9_g0')) for n, ob in sorted(owners.items())),
               tuple(sorted(picked)), bool(props.guide_mirror), light)
        if _gedit['key'] != key:
            lv = GE.live()
            from .core import guide_kind as GK
            # the picked cylinder orange, its partner that follows it as its mirror light orange (user 2026-12-11:
            # which one is picked was lost among the same blue lines), the rest blue
            follow = {GK.partner(lv, n) for n in picked} if props.guide_mirror else set()
            floor = LIGHT_GUIDES['floor'] if light else GUIDE_FLOOR
            partner = (.80, .43, .23, .84) if light else GUIDE_FOLLOW
            normal = (.14, .37, .62, .90) if light else GUIDE_EDIT
            Lp, Cp, items = [], [], []
            for name, gg in lv.items():
                if name not in owners:
                    continue
                q = guide_lines(gg, floor=False)
                fl = floor_lines(name, gg)          # the bottom keeps its own color: which way is up
                if name in picked:                  # drawn whole: the shape being moved (user 2026-12-11)
                    Lp += q + fl
                    Cp += [GUIDE_PICKED] * len(q) + [floor] * len(fl)
                else:
                    c = partner if name in follow else normal
                    items.append((name, gg, dict(ring=c, diag=c, fb=c, sd=c, outline=c, floor=floor)))
            if len(picked) == 1:
                # where the pair is trimmed at the center, while one of it is picked (user 2026-12-16, design
                # DESIGN_mirror_guide_split_2026-12-16 section 8): the 3D placement's own center (placed_view.center_x)
                n0 = next(iter(picked))
                if n0 in lv:
                    fr = GK.trim_frame(lv, n0, PLV.center_x(store.get(context)[0] or {}))
                    Lp += [p * PV.MM for seg in fr for p in seg]
                    Cp += [GUIDE_TRIM] * (2 * len(fr))
            _gedit.update(items=items, views={})
            _gedit.update(key=key, picked=batch_for_shader(sh, 'LINES', {'pos': Lp, 'color': Cp}) if Lp else None)
        ev = view_eye(context)
        vkey = (None if ev is None else (tuple(np.round(ev[0], 4)), ev[1]), place_inside_now(context))
        views = _gedit['views']
        rk = _region_key(context)
        if views.get(rk, (None,))[0] != vkey:
            L, C = view_guide_lines(_gedit['items'], None if ev is None else ev[0], bool(ev and ev[1]), vkey[1])
            views[rk] = (vkey, batch_for_shader(sh, 'LINES', {'pos': L, 'color': C}) if L else None,
                         _guide_support_batch(sh, _gedit['items'], None if ev is None else ev[0], bool(ev and ev[1]), vkey[1]))
        if views[rk][2] is not None:
            sh.uniform_float('lineWidth', 3.0)
            views[rk][2].draw(sh)
        if views[rk][1] is not None:
            sh.uniform_float('lineWidth', 2.0)
            views[rk][1].draw(sh)
        if _gedit.get('picked') is not None:
            sh.uniform_float('lineWidth', 3.5)
            _gedit['picked'].draw(sh)
    elif g.get('gitems') and shows(props, 'show_guides'):
        b = _guides_facing(context, sh, g, support=True)
        if b is not None:
            sh.uniform_float('lineWidth', 2.0)
            b.draw(sh)
        sh.uniform_float('lineWidth', 1.0)
        b = _guides_facing(context, sh, g)
        if b is not None:
            b.draw(sh)
    # the garment's result also carries the internal lines (drawn with the seams off too)
    gs = garment_seams(context, spec) if world_visible else None
    if g.get('fills') and seams:
        _draw_fills(context, g, only_new=gs is not None)
        sh.bind()
    if g['placed'] and gs is None and seams:              # once a result is shown the placed outlines only cover it
        sh.uniform_float('lineWidth', 2.5)
        _batch(g, 'placed', sh, g['placed'], g['pcol']).draw(sh)
    elif g.get('pnew') and seams:
        # pieces placed that the dressed garment does not have (drawn after it, user 2026-10-21: a new rectangle
        # placed on the torso was drawn nowhere)
        sh.uniform_float('lineWidth', 2.5)
        _batch(g, 'pnew', sh, g['pnew'], g['pncol']).draw(sh)
    p3, c3, ids3, k3 = visible_seams3d(context, spec, g, gs) if seams and world_visible else ((), (), (), None)
    if len(p3):
        # the 3D seams: hidden behind the body and the cloth, lifted towards the eye off the cloth they lie on
        gpu.state.depth_test_set('LESS_EQUAL')
        from . import display_style as DS
        sh.uniform_float('lineWidth', DS.value(context, 'display_seam_width') if DS.enabled(context) else 2.0)
        rv = context.region_data
        act = store.active_seam(context, spec)
        bkey = (id(p3), k3, np.array(rv.view_matrix).tobytes(), rv.is_perspective, act['id'] if act else None,
                (context.region.width, context.region.height))
        if _batch3['key'] != bkey:
            L = np.ascontiguousarray(_lift(p3, rv), np.float32)   # batch_for_shader reads the memory as laid out
            on = np.repeat(np.asarray(ids3) == (act['id'] if act else None), 2) if act else np.zeros(len(L), bool)
            ca = [c for c, o in zip(c3, on) if o]
            _batch3.update(key=bkey, batch=batch_for_shader(sh, 'LINES', {'pos': L, 'color': c3}),
                           act=batch_for_shader(sh, 'LINES', {'pos': L[on], 'color': ca}) if on.any() else None,
                           actw=batch_for_shader(sh, 'LINES', {'pos': L[on], 'color': [ACTIVE] * int(on.sum())})
                           if on.any() else None)
        _batch3['batch'].draw(sh)
        gpu.state.depth_test_set('NONE')
        if _batch3['act'] is not None:
            # the seam selected on the pattern, as there (white under, its color on top), seen through the body and
            # the cloth so it is found from any side
            sh.uniform_float('lineWidth', 6.0)
            _batch3['actw'].draw(sh)
            sh.uniform_float('lineWidth', 3.0)
            _batch3['act'].draw(sh)
    act = store.active_seam(context, spec) if seams and world_visible else None
    if act is not None:
        try:
            N3 = notches3d(context, spec, outlines, act, gs is not None)
        except Exception:
            N3 = ()
        if len(N3):
            # the selected seam's notches in 3D: a dot, dark under white, seen through the body like the seam
            gpu.state.depth_test_set('NONE')
            psh = gpu.shader.from_builtin('POINT_UNIFORM_COLOR')
            bt = batch_for_shader(psh, 'POINTS', {'pos': np.asarray(N3, np.float32)})
            psh.bind()
            for size, c in ((11.0, (0.0, 0.0, 0.0, 0.9)), (7.0, (1.0, 1.0, 1.0, 1.0))):
                gpu.state.point_size_set(size)
                psh.uniform_float('color', c)
                bt.draw(psh)
            gpu.state.point_size_set(1.0)
            sh.bind()
    if world_visible and shows(props, 'show_internal_3d'):
        try:
            A3 = ilines3d(context, spec, outlines, gs is not None)
        except Exception:
            A3 = ()
        if len(A3):
            # every internal line in 3D, thin in the pattern's color, hidden behind the body and the cloth like the
            # seams (user 2026-11-14; Overlays > Internal Lines in 3D)
            gpu.state.depth_test_set('LESS_EQUAL')
            rv = context.region_data
            bk = (id(A3), np.array(rv.view_matrix).tobytes(), rv.is_perspective)
            if _ilines3.get('bkey') != bk:
                L = np.ascontiguousarray(_lift(A3, rv), np.float32)
                _ilines3.update(bkey=bk, batch=batch_for_shader(sh, 'LINES', {'pos': L,
                                                                             'color': [ILINES_3D] * len(L)}))
            sh.uniform_float('lineWidth', 2.0)
            _ilines3['batch'].draw(sh)
            gpu.state.depth_test_set('NONE')
    if world_visible and master(props, 'WORLD'):
        try:
            Ls = ilines_picked3d(context, spec, outlines, gs is not None)
        except Exception:
            Ls = ()
        if Ls:
            # the internal lines picked on the pattern, in 3D: dark under their orange, seen through like the seam
            from . import draft_tool as DT
            gpu.state.depth_test_set('NONE')
            rv = context.region_data
            seg = np.vstack([np.stack([Lp[:-1], Lp[1:]], 1).reshape(-1, 3)
                             for Lp in (_lift(L3, rv).astype(np.float32) for L3 in Ls)])
            for w, c in ((6.0, (0.0, 0.0, 0.0, 0.8)), (3.0, DT.ISEL)):
                sh.uniform_float('lineWidth', w)
                batch_for_shader(sh, 'LINES', {'pos': seg, 'color': [c] * len(seg)}).draw(sh)
    if g['join'] and flat_seams and shows(props, 'show_lengths'):
        sh.uniform_float('lineWidth', 2.0)
        _batch(g, 'join', sh, g['join'], [join_color(g.get('light'))] * len(g['join'])).draw(sh)
    gpu.state.blend_set('NONE')


# Draft (core/draft_mesh, Fable REVIEW_fable_draft_switch_ui): "Draft 12 mm" at the bottom of the 3D view all the while
# Draft is on (user 2026-12-25), and after it is turned off "Draft shape. ..." while the shape seen is still a draft's
# (draft_text). job dir -> its mesh h_mm
_JOB_H = {}


def _job_h(job):
    """A Draft job's particle distance (job.json mesh.h_mm, only when mesh.draft_of_mm marks the run a Draft's: a
    garment simulated at 6 mm and then set to 8 mm is not a draft, Fable REVIEW_fable_draft_impl must 2); None for
    any other run. Not known yet (a run just started writes it later): asked again after a second."""
    import time
    got = _JOB_H.get(job)
    # (h, read at, known): a result read with its mesh info is kept, marked or not (no reread each second for a
    # garment that is not a draft, recheck A-2); one not readable yet, or without mesh info yet, is asked again
    if got is not None and (got[2] or time.monotonic() - got[1] < 1.0):
        return got[0]
    known, h = False, None
    try:
        m = RR.open_result(job).info.get('mesh')
        if m:
            known = True
            h = float(m.get('h_mm') or 0) or None if m.get('draft_of_mm') else None
    except Exception:
        pass
    _JOB_H[job] = (h, time.monotonic(), known)
    if len(_JOB_H) > 64:
        _JOB_H.pop(next(iter(_JOB_H)))
    return h


def _draft_hs(context, props):
    hs = set()
    for ob in context.visible_objects:
        job = ob.get('ac9_job') if ob.type == 'MESH' else None
        h = _job_h(bpy.path.abspath(str(job), library=ob.library)) if job else None
        if h:
            hs.add(round(h, 3))
    return hs


def draft_text(context, props):
    """The line at the bottom of this 3D view, '' for none. Draft on and working: its distance, in every view but one
    that shows the pattern and no garment. Off (or on where it does not work) with a draft's shape still shown: how to
    finish it, not the distance (it read as Draft still on, Fable REVIEW_fable_draft_follow_round2_2026-12-25 1.2);
    none while a run is finishing it."""
    from .core import draft_mesh as DM
    from .i18n import tx
    spec = store.get(context)[0]
    if spec is None:
        return ''
    d = DM.draft_mm(props.mesh_size) if props.draft_mode else None
    if d:
        if (VV.pattern_names(context, spec)
                and not any(ob.type == 'MESH' and ob.get('ac9_job') for ob in context.visible_objects)):
            return ''
        return tx("Draft {0:g} mm", d)
    if not _draft_hs(context, props):
        return ''
    from . import dress as D
    return '' if D.AC9_OT_SimDress.running() is not None else tx("Draft shape. Press Simulate to finish")


def _draw_draft_px(context, props):
    try:
        txt = draft_text(context, props)
        if not txt:
            return
        from . import text_band
        fid = 0
        blf.size(fid, 15)
        w, _h = blf.dimensions(fid, txt)
        region = context.region
        text_band.draw(fid, [(int((region.width - w) / 2), 18, txt, (1.0, 0.85, 0.35, 1.0))])
    except Exception:
        pass

def _draw_px():
    context = bpy.context
    props = getattr(context.scene, 'ac9_cloth_sim', None)
    if props is not None:
        _draw_gone_px(context)
        _draw_hidden_px(context)
        _draw_draft_px(context, props)
    from . import toolbar as TB
    flat_seams = TB.pattern_seams(context) if props is not None else False
    if not (flat_seams or shows(props, 'show_lengths') or shows(props, 'show_names') or shows(props, 'show_overlay')):
        return
    spec, outlines = store.get(context)
    if not spec:
        return
    if not VV.pattern_names(context, spec):
        return                             # no flat labels; avoid rebuilding the 3D owner plan a second time
    _build(context, spec, outlines)          # select this viewport's cache; another viewport may have drawn last
    region, rv3d = context.region, context.region_data
    fid = 0
    blf.size(fid, 13)
    labs = _geo.get('alab', []) if flat_seams else []
    if not shows(props, 'show_lengths'):             # A/B remain needed by the sewing tools
        labs = [(p, t.split()[0]) for p, t in labs[:2]] if flat_seams else []
    from . import text_band
    seam_rects = []
    if labs:
        from .core.seam_labels import boxes
        from . import draft_tool as DT
        obstacles = name_boxes(context, built=(spec, outlines)) + list(DT.label_boxes(context))
        blf.size(fid, 13)  # name labels share font 0; measure and draw lengths at the same size
        pad = text_band.PAD
        height = blf.dimensions(fid, "Ag")[1] + 2 * pad + 1
        labels, words = [], []
        for p, txt in labs:
            xy = location_3d_to_region_2d(region, rv3d, p)
            if xy is None or not (0 <= xy[0] <= region.width and 0 <= xy[1] <= region.height):
                continue
            labels.append((xy[0], xy[1], blf.dimensions(fid, txt)[0] + 2 * pad, height))
            words.append(txt)
        obstacles += [(x-5, y-5, x+5, y+5) for x, y, _, _ in labels]
        rects = boxes(labels, (region.width, region.height), obstacles)
        seam_rects = rects
        items, leaders = [], []
        for txt, (x, y, w, _), (a, b, c, d) in zip(words, labels, rects):
            if abs(a + w / 2 - x) > 0.5 or abs(b - y - 2) > 0.5:
                leaders.extend([(x, y, 0.0), (max(a, min(x, c)), max(b, min(y, d)), 0.0)])
            items.append((a + pad, b + pad + 1, txt, (1.0, 1.0, 1.0, 1.0)))
        if leaders:
            sh = gpu.shader.from_builtin('UNIFORM_COLOR')
            sh.bind()
            sh.uniform_float('color', (0.16, 0.16, 0.16, 1.0))
            batch_for_shader(sh, 'LINES', {'pos': leaders}).draw(sh)
        text_band.draw(fid, items)
    if TB.pattern_seams(context):
        # the seams to check: a "!" by the middle of each, in the color the check had (core/bom_to_spec.py)
        blf.size(fid, 15)
        from .core.seam_labels import boxes
        from . import draft_tool as DT
        pad = text_band.PAD
        width = blf.dimensions(fid, '!')[0]+2*pad
        height = blf.dimensions(fid, 'Ag')[1]+2*pad+1
        anchors, points = [], []
        for p in _geo.get('checks', []):
            xy = location_3d_to_region_2d(region, rv3d, p)
            if xy is not None:
                x, y = xy[0]+4+width/2-pad, xy[1]+4-pad-3
                if x+width/2 >= 0 and x-width/2 <= region.width and y+height >= 0 and y <= region.height:
                    anchors.append((x,y,width,height))
                    points.append((xy[0],xy[1]))
        rects = boxes(anchors,(region.width,region.height),name_boxes(context, built=(spec, outlines))+list(DT.label_boxes(context))+seam_rects,paired=False)
        blf.size(fid,15)
        items, leaders = [], []
        for (x,y), (a,b,c,d) in zip(points,rects):
            items.append((a+pad,b+pad+1,'!',FLAG))
            if abs(a+pad-x-4)>1 or abs(b+pad+1-y-4)>1:
                leaders += [(x,y),(max(a,min(x,c)),max(b,min(y,d)))]
        if leaders:
            sh = gpu.shader.from_builtin('UNIFORM_COLOR')
            sh.bind();sh.uniform_float('color',FLAG)
            batch_for_shader(sh,'LINES',{'pos':leaders}).draw(sh)
        text_band.draw(fid, items)
        blf.size(fid, 13)
    if not shows(props, 'show_names'):
        return
    from . import display_style as DS
    blf.size(fid, DS.name_size(context))
    plan = _name_layout(context, built=(spec, outlines))
    blf.size(fid, DS.name_size(context))
    if plan['leaders']:
        sh = gpu.shader.from_builtin('UNIFORM_COLOR')
        sh.bind()
        sh.uniform_float('color', (0.2, 0.25, 0.3, 1.0) if light_paper(context) else (0.7, 0.75, 0.8, 1.0))
        batch_for_shader(sh, 'LINES', {'pos': plan['leaders']}).draw(sh)
    text_band.draw(fid, plan['names'], DS.name_colors(context, True)[1] if DS.enabled(context) else text_band.BAND)
    text_band.draw(fid, plan['states'])


_name_plans = {}
_name_history = {}


def _name_focus(context, spec):
    from . import selection as SEL, draft_tool as DT
    picked = frozenset(SEL.pieces(context)); lead = SEL.lead(context)
    area = context.area.as_pointer()
    state = DT._state
    hover = (state.get('name_hover') if state.get('hover_area') == area
             and state.get('name_hover_key') == DT.name_hover_key(context) else None)
    drag = state.get('drag')
    if drag and drag.get('area', area) == area:
        grab = drag.get('grab')
        if grab and len(grab)>1:
            lead = grab[1]
    items = {pc.get('garment') for pc in spec['pieces'] if pc['name'] in picked and pc.get('garment')}
    return picked, lead, hover, items


def _name_layout(context, *, built=None):
    """The same visible name groups for drawing and dimension avoidance. No RNA is retained.
    built: the (spec, outlines) this draw has just run _build with for this viewport (and found flat pieces in it): it
    is not run again, and the text is not read again (a hand edit in between would not match what was built)."""
    empty = {'names': [], 'states': [], 'boxes': [], 'leaders': []}
    props = getattr(context.scene, 'ac9_cloth_sim', None)
    if not shows(props, 'show_names'):
        return empty
    spec, outlines = store.get(context) if built is None else built
    if not spec or built is None and not VV.pattern_names(context, spec):
        return empty
    if built is None:
        _build(context, spec, outlines)
    from . import text_band
    from .core import roles as RO
    from .i18n import tx
    region, rv3d = context.region, context.region_data
    fid = 0
    from . import display_style as DS
    view = (context.window.as_pointer(), context.area.as_pointer(), context.region.as_pointer())
    mode = getattr(props, 'name_display', 'ALL')
    picked, lead, hover, items = _name_focus(context, spec) if mode == 'AUTO' else ((), None, None, ())
    key = (_geo['key'], np.array(rv3d.perspective_matrix).tobytes(), region.width, region.height,
           DS.name_size(context), DS.enabled(context), light_paper(context), context.preferences.view.language,
           mode, tuple(sorted(picked)), lead, hover, tuple(sorted(items)))
    cached = _name_plans.get(view)
    if cached is not None and cached[0] == key:
        blf.size(fid, 13)
        return cached[1]
    blf.size(fid, DS.name_size(context))
    _w, h = blf.dimensions(fid, "Ag")
    P = text_band.PAD
    starts = {pc['name']: RO.start_of(pc) for pc in spec.get('pieces', [])}
    groups, anchors, candidates = [], [], []
    pcs = {pc['name']: pc for pc in spec['pieces']}
    M = PV.layout_matrix(context)
    for entry in _geo.get('labels', []):
        p, name, on = entry[:3]
        identity = entry[4] if len(entry) > 4 else name
        xy = location_3d_to_region_2d(region, rv3d, p)
        if xy is None:
            continue
        color = DS.name_colors(context, on)[0] if DS.enabled(context) else ((1, 1, 1, .9) if on else (.6, .6, .6, .8))
        rows = [(name, xy[1], color, False)]
        start = starts.get(identity, 'placed')
        if start != 'placed' and on:
            rows.append((tx(RO.START_EN[start]), xy[1]-DS.name_size(context)-7,
                         (.45, .85, 1., .9) if start == 'edge' else (1., .85, .35, .9), True))
        width = max(blf.dimensions(fid, t)[0] for t, *_ in rows) + 2*P
        bottom = rows[-1][1]-P-1
        height = xy[1]+h+P-bottom
        if xy[0]+width/2 < 0 or xy[0]-width/2 > region.width or bottom+height < 0 or bottom > region.height:
            continue
        anchors.append((xy[0], bottom-2, width, height))
        groups.append((xy, rows, bottom))
        if mode == 'AUTO':
            B = np.asarray(outlines[identity].B)
            lo, hi = B.min(0), B.max(0)
            corners = [location_3d_to_region_2d(region, rv3d, M @ PV.Vector((a*PV.MM,b*PV.MM,0.)))
                       for a,b in ((lo[0],lo[1]),(hi[0],lo[1]),(hi[0],hi[1]),(lo[0],hi[1]))]
            q = [p for p in corners if p is not None]
            footprint = (max(p.x for p in q)-min(p.x for p in q), max(p.y for p in q)-min(p.y for p in q)) if q else (0.,0.)
            pc = pcs[identity]; force = identity in (lead, hover)
            priority = 0 if force else 1 if identity in picked else 2 if pc.get('garment') in items else 3 if S.piece_state(pc) != 'off_all' else 4
            candidates.append(dict(id=identity, anchor=(xy[0],bottom+height/2), size=(width,height),
                                   footprint=footprint, priority=priority, force=force))
    from .core.seam_labels import boxes
    if mode == 'AUTO':
        from .core.name_layout import automatic
        owner = store.text(context).as_pointer()
        old = _name_history.get(view, (None, {}))
        admitted, history = automatic(candidates, (region.width,region.height), old[1] if old[0] == owner else {})
        if len(_name_history)>16:
            _name_history.clear()
        _name_history[view] = (owner, history)
        groups = [groups[i] for i,r in admitted]
        rects = [r for i,r in admitted]
    else:
        rects = boxes(anchors, (region.width, region.height), paired=False)
    plan = {'names': [], 'states': [], 'boxes': rects, 'leaders': []}
    for (xy, rows, bottom), rect in zip(groups, rects):
        dx, dy = (rect[0]+rect[2])/2-xy[0], rect[1]-bottom
        for text, y, color, state in rows:
            w = blf.dimensions(fid, text)[0]
            plan['states' if state else 'names'].append((xy[0]+dx-w/2, y+dy, text, color))
        if abs(dx) > 1 or abs(dy) > 1:
            plan['leaders'] += [(xy[0], xy[1]), (max(rect[0], min(xy[0], rect[2])), max(rect[1], min(xy[1], rect[3])))]
    if len(_name_plans) > 16:
        _name_plans.clear()
    _name_plans[view] = (key, plan)
    blf.size(fid, 13)
    return plan


def name_boxes(context, *, built=None):
    return list(_name_layout(context, built=built)['boxes'])


def invalidate():
    _name_plans.clear()
    _seam_lod['key'] = None
    _geo['key'] = None
    _geo_views.clear()
    _batch3['key'] = None
    _ibind.clear()
    _iline3['key'] = None
    _ilines3['key'] = None
    _ilines3['qkey'] = None
    _pflat['key'] = None
    _plad.clear()
    _gpos['key'] = None
    _gtri['key'] = None
    _gtri['owner'] = None
    if _jobseg['key'] is not None:
        _jobseg['stale'] = _jobseg['key']  # what the drawn ladders were made for (the stay below draft_tool.show_ahead)
    _jobseg['key'] = None
    _jobseg['content'] = None          # the second key (_ladder_content) as well, or the next call keeps the old
    _sig['fast'] = None
    _scene_index_cache['key'] = None


def _no_pattern(context):
    """The Work Screen's pattern view with no piece yet: how a pattern starts. Its owner took it that an AC9 Item had to be
    made in Lists first (user 2026-12-24); the first piece drawn makes the pattern and its item."""
    from . import toolbar as TB
    if TB._work_view(context) != 'PATTERN' or (store.get(context)[0] or {}).get('pieces'):
        return None
    return ["Draw a piece with a tool on the left to start a pattern",
            "To use a pattern you have, import it in Setup on the right"]


def register():
    from . import say
    say.problem('pieces deleted', _gone_problem)
    say.problem('frames playing', _frames_problem)
    say.standing('no pattern', _no_pattern)
    handlers = bpy.app.handlers.depsgraph_update_post
    for old in [f for f in handlers if getattr(f, '__module__', '') == __name__]:
        handlers.remove(old)
    handlers.append(_geometry_changed)
    for name in ('undo_post', 'redo_post', 'load_post'):
        hs = getattr(bpy.app.handlers, name)
        for old in [f for f in hs if getattr(f, '__module__', '') == __name__]:
            hs.remove(old)
        hs.append(_datablocks_swapped)
    _handles.append(bpy.types.SpaceView3D.draw_handler_add(_draw_view, (), 'WINDOW', 'POST_VIEW'))
    _handles.append(bpy.types.SpaceView3D.draw_handler_add(_draw_px, (), 'WINDOW', 'POST_PIXEL'))


def unregister():
    handlers = bpy.app.handlers.depsgraph_update_post
    for old in [f for f in handlers if getattr(f, '__module__', '') == __name__]:
        handlers.remove(old)
    for name in ('undo_post', 'redo_post', 'load_post'):
        hs = getattr(bpy.app.handlers, name)
        for old in [f for f in hs if getattr(f, '__module__', '') == __name__]:
            hs.remove(old)
    for h in _handles:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(h, 'WINDOW')
        except Exception:
            pass
    _handles.clear()
    invalidate()
