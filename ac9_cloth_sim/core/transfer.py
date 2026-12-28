# SPDX-License-Identifier: GPL-3.0-or-later
"""Carry the dressed shape over a pattern edit (no bpy, no physics): where the garment starts when it is simulated
again. It shows so right after a pattern edit and settles when simulated; a frozen piece keeps it.

One rule: every point of the new pattern is where it was drawn, i.e. at the same place of the last result's flat
layout; a part outside the last result's cloth is laid straight on from that cloth's outline as it hangs (lay_added: a
few mesh edges out and past the outline's convex hull; nearer, and where added cloth fills a notch, the nearest
triangle's map extended), a part no longer in the pattern is simply gone. So what did not change stays as it hung,
added cloth goes on the side it was added, removed cloth disappears.
The one exception, so that a sewn seam starts closed: the two sides of a seam (one that was there before and is
still there) are sewn point for point by fraction, so both are laid on the old seam line the same way: the point at
fraction f of a side goes to arc length f * (L_ref / Lo_ref) * Lo from the end of the seam that moved least, past the
old end on along the old line's direction (Lo: this side's old length). L_ref, Lo_ref: the new and old lengths of the
side whose length changed least: a seam whose partner kept its length stays where the partner is (the longer side
eases in), a seam lengthened on both sides (a hem let down) goes on past its old end, and a seam the edit did not
change does not move, eased or not (before 2026-10-20 it was f * L_ref, which slid the shorter side of an eased seam
by the ease: a sleeve cap's tip 6 mm onto the next point and folded, Fable review REVIEW_fable_carry_redo). Pieces the edit did not change that are sewn only to sides it moved (a
turn-up, a cuff, a facing: followers) do not hold those sides: the sides are laid where drawn and the followers are
carried whole after them (the best rotation + shift onto the seams). The outline between sewn sides takes the shift of its two ends linearly, the
inside takes it by mean value coordinates (which keep the identity exactly, so an edit does not spread).
"""
import numpy as np
from ._i18n import rpt

from . import spec as S
from .shape_source import same_layout


def _outline_s(ol, P):
    """Outline parameter s of each point P (nearest point of the closed outline)."""
    B = np.vstack([ol.B, ol.B[:1]])
    A, Dd = B[:-1], np.diff(B, axis=0)
    ll = (Dd * Dd).sum(1)
    out = np.zeros(len(P))
    for k0 in range(0, len(P), 256):
        Q = P[k0:k0 + 256]
        t = np.clip(((Q[:, None, :] - A[None]) * Dd[None]).sum(-1) / np.maximum(ll, 1e-12)[None], 0, 1)
        d = np.linalg.norm(A[None] + t[..., None] * Dd[None] - Q[:, None, :], axis=-1)
        j = d.argmin(1)
        out[k0:k0 + 256] = ol.cum[j] + t[np.arange(len(Q)), j] * np.sqrt(ll[j])
    return out


def _along(P, u):
    """Points at arc lengths u (array) along the polyline P; past either end, on along that end's direction."""
    u = np.atleast_1d(np.asarray(u, float))
    cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    L = cum[-1]
    out = np.stack([np.interp(u, cum, P[:, 0]), np.interp(u, cum, P[:, 1])], 1)
    b0 = min(2.0, L)
    d0 = P[0] - np.array([np.interp(b0, cum, P[:, 0]), np.interp(b0, cum, P[:, 1])])
    d0 /= max(np.linalg.norm(d0), 1e-12)
    b1 = max(L - 2.0, 0.0)
    d1 = P[-1] - np.array([np.interp(b1, cum, P[:, 0]), np.interp(b1, cum, P[:, 1])])
    d1 /= max(np.linalg.norm(d1), 1e-12)
    lo, hi = u < 0, u > L
    out[lo] = P[0] + np.outer(-u[lo], d0)
    out[hi] = P[-1] + np.outer(u[hi] - L, d1)
    return out


MOVED_MM = 0.5            # a seam side whose ends moved more than this in the layout moved with the edit
LINE_MOVED_MM = 2.0     # a patch on lines inside goes with the cloth under them when that went further than this at some
                        # point; less is closed by the seams in the run. A jacket's pocket shifted 0.3-0.9 mm went
                        # through the front it touches (0 -> 30 and 43 crossings after 300 frames, 2026-12-23)
FOLLOW_RMS_MM = 3.0       # pieces carried along: the rigid fit to the seams they follow must be this good, or within
FOLLOW_RMS_FRAC = 0.5     # this fraction of the mean motion (the hem let down 30 mm: sides laid past the old cloth
                          # scatter sideways by up to 19 mm, the fit 10.5 mm on 26 mm, 2026-10-08)


def _same_outline(pa, pb):
    """The same edges with points within 1e-6 mm. Points equal as written (the pieces an edit did not touch) answer
    at once; only the others go to allclose (it was 0.12 s of a 0.76 s pants edit for 133 pieces, 2026-10-27)."""
    ea, eb = pa['edges'], pb['edges']
    return len(ea) == len(eb) and all(x['id'] == y['id'] and len(x['pts']) == len(y['pts'])
                                      and (x['pts'] == y['pts'] or same_layout(x['pts'], y['pts']))
                                      for x, y in zip(ea, eb))


def _side_moved(ol_o, ol_n, so, sn):
    """How far (mm) the ends of a seam side moved in the layout."""
    on, oo = ol_n[sn['piece']], ol_o[so['piece']]
    return max(float(np.linalg.norm(on.at(on.s_of(*sn[e])) - oo.at(oo.s_of(*so[e])))) for e in ('from', 'to'))


def followers(old_spec, new_spec, reset=()):
    """Pieces the edit did not change that are sewn only to sides the edit moved (or to each other): a hem's
    turn-up, a cuff, a facing, a patch sewn on lines inside. They are carried along whole with what they are sewn to (carry), instead of staying
    where they hung and holding the moved side back -- the hem let down 30 mm stayed on its unchanged turn-up and
    the 30 mm of cloth had nowhere to go (2026-10-08). reset: pieces a Reset put back to their adjusted shapes; they
    are no follower and nothing follows them. Returns [set of piece names] (one per connected group)."""
    po = {p['name']: p for p in old_spec['pieces']}
    pn = {p['name']: p for p in new_spec['pieces']}
    ol_o, ol_n = S.Outlines(po), S.Outlines(pn)
    old = {sm['id']: sm for sm in old_spec.get('seams', []) if sm.get('enabled', True)}
    split = _split_seam_ids(old_spec, new_spec)
    links = []                      # (piece, other piece, the other's side moved)
    for sm in new_spec.get('seams', []):
        so = old.get(sm['id'])
        if so is None or not sm.get('enabled', True):
            continue
        for k, o in (('a', 'b'), ('b', 'a')):
            p, q = sm[k]['piece'], sm[o]['piece']
            if p == q or p not in po or q not in po or so[o]['piece'] != q:
                continue
            # moved with the edit: the side's ends moved in the layout because q's outline changed. A seam end slid
            # along an outline that did not change (a seam re-attached) moves no cloth (2026-10-14)
            # A line inside q moves with q's cloth, which the edit's seams shift under it (a patch on trousers let
            # down 150 mm: 10 mm off its line, through the leg 13 times after 300 frames, 2026-12-23)
            mv = (sm['id'] not in split and q not in reset and q in pn and ('line' in sm[o]) == ('line' in so[o])
                  and not _same_outline(po[q], pn[q])
                  and ('line' in sm[o] or _side_moved(ol_o, ol_n, so[o], sm[o]) > MOVED_MM))
            links.append((p, q, mv))
    C = {n for n in pn if n in po and n not in reset and _same_outline(po[n], pn[n])}
    while True:
        drop = {p for p, q, mv in links if p in C and q not in C and not mv}
        if not drop:
            break
        C -= drop
    anchors = {p for p, q, mv in links if p in C and q not in C and mv}
    adj = {}
    for p, q, _ in links:
        if p in C and q in C:
            adj.setdefault(p, set()).add(q)
            adj.setdefault(q, set()).add(p)
    groups, seen = [], set()
    for a in sorted(anchors):
        if a in seen:
            continue
        g, todo = set(), [a]
        while todo:
            x = todo.pop()
            if x in g:
                continue
            g.add(x)
            todo += list(adj.get(x, ()))
        seen |= g
        groups.append(g)
    return groups


def _rigid_fit(P, Q, normal=None):
    """(R, t, rms) of the rotation + shift taking points P to Q best (Kabsch; the turn a straight seam leaves open kept
    as the pieces hang, solver/rigid_fit.py)."""
    from ..solver.rigid_fit import rigid_fit
    R, t = rigid_fit(P, Q, 1.0, normal=normal)
    rms = float(np.sqrt(((P @ R.T + t - Q) ** 2).sum(1).mean()))
    return R, t, rms


class FoldError(ValueError):
    """A carry that would fold a piece's cloth over itself. piece; points: the folding triangles' centers on the new
    pattern (mm, the pattern's own coordinates); seams: the ids of the seams whose sides are nearest to them."""

    def __init__(self, msg, piece, points, seams):
        super().__init__(msg)
        self.piece, self.points, self.seams = piece, points, seams


def fold_error(spec, name, V, tris):
    """FoldError for the triangles `tris` of piece `name` (vertices V): where they are, by which seams. The places are
    merged within 20 mm (one fold is often a few triangles side by side)."""
    C = V[np.asarray(tris)].mean(1)
    places = []
    for c in C:
        if not any(np.linalg.norm(c - q) < 20.0 for q in places):
            places.append(c)
    pc = next(p for p in spec['pieces'] if p['name'] == name)
    ol = S.Outline(pc)
    seams = []
    for c in places:
        best = None
        for sm in spec.get('seams', []):
            if not sm.get('enabled', True):
                continue
            for k in ('a', 'b'):
                sd = sm[k]
                if sd['piece'] != name or 'line' in sd:
                    continue
                P = ol.side_polyline(sd, step=2.0)
                d = float(np.linalg.norm(P - c, axis=1).min())
                if best is None or d < best[0]:
                    best = (d, sm['id'])
        if best and best[1] not in seams:
            seams.append(best[1])
    where = f" near seam {' / '.join(seams)}" if seams else ""
    n = len(places)
    return FoldError(f"{name}: the cloth would fold over itself{where} ({n} place{'s' if n > 1 else ''})",
                     name, np.asarray(places), seams)


def _split_seam_ids(old_spec, new_spec):
    """Old seam IDs now naming only a fragment of their former sewn interval.

    Adding a dart splits a seam at its mouth and retains the ID on one fragment. The unchanged partner's
    intervals prove the split: two or more enabled seams partition exactly the former interval, without overlap.
    None of those fragments is the old whole seam. Carry them where drawn, as Add Dart's immediate back-map does,
    rather than stretching the retained fragment across the old whole seam. A shortened/re-attached seam without
    a complete partition keeps the ordinary carry rule.
    """
    po = {p['name']: p for p in old_spec['pieces']}
    pn = {p['name']: p for p in new_spec['pieces']}
    split = set()
    for so in old_spec.get('seams', []):
        if not so.get('enabled', True) or so['a']['piece'] == so['b']['piece']:
            continue
        for anchor, other in (('a', 'b'), ('b', 'a')):
            sd, target = so[anchor], so[other]
            n, m = sd['piece'], target['piece']
            if ('line' in sd or 'line' in target or n not in pn or m not in pn or n not in po or m not in po
                    or not _same_outline(po[n], pn[n]) or _same_outline(po[m], pn[m])):
                continue
            ol = S.Outline(po[n])
            span = ol.span(sd)
            if abs(span) < 1e-6:
                continue
            sign, length = (1 if span > 0 else -1), abs(span)
            start = ol.s_of(*sd['from'])
            intervals = []
            for sn in new_spec.get('seams', []):
                if not sn.get('enabled', True):
                    continue
                for a, b in (('a', 'b'), ('b', 'a')):
                    sa, sb = sn[a], sn[b]
                    if (sa['piece'] != n or sb['piece'] != m or 'line' in sa or 'line' in sb
                            or sa.get('dir', 1) != sd.get('dir', 1)):
                        continue
                    uv = [float((sign * (ol.s_of(*sa[e]) - start)) % ol.L) for e in ('from', 'to')]
                    uv = [0.0 if v > ol.L - 1e-6 else v for v in uv]
                    if -1e-6 <= uv[0] < uv[1] <= length + 1e-6:
                        intervals.append((uv[0], uv[1], sn['id'], sb))
            intervals.sort(key=lambda x: x[:3])
            if (len(intervals) >= 2 and any(sid == so['id'] for _, _, sid, _ in intervals)
                    and abs(intervals[0][0]) < 1e-6 and abs(intervals[-1][1] - length) < 1e-6
                    and all(abs(x[1] - y[0]) < 1e-6 for x, y in zip(intervals, intervals[1:]))):
                # A partition on the partner alone is not enough: re-attaching both fragments to the same
                # interval of the edited piece is not a split. Neither side may use any cloth interval twice.
                edited = S.Outline(pn[m])
                arcs = []
                for _, _, _, side in intervals:
                    span1 = edited.span(side)
                    lo = (edited.s_of(*side['from']) + min(0.0, span1)) % edited.L
                    hi = lo + abs(span1)
                    if abs(span1) < 1e-6 or side.get('dir', 1) != target.get('dir', 1):
                        arcs = None
                        break
                    arcs.append((lo, min(hi, edited.L)))
                    if hi > edited.L:
                        arcs.append((0.0, hi - edited.L))
                if arcs is None:
                    continue
                arcs.sort()
                if any(y[0] < x[1] - 1e-6 for x, y in zip(arcs, arcs[1:])):
                    continue
                split.add(so['id'])
                break
    return split


def _sewn_sides(old_spec, new_spec, skip=()):
    """[(piece, new side, old side, base end 'from' | 'to', scale)] for the outline sides of seams in both specs. The
    base end is the end whose two sides moved least in the layout (the sum over both sides; from on a tie); scale = L_ref / Lo_ref, the
    new over the old length of the side whose length changed least (a side's old length times it: its new arc). Seams with a piece in `skip` (pieces carried along) are left
    out: the side sewn to them is laid where it was drawn. A side on a piece whose outline did not change is not
    returned (its points stay where they are drawn: a seam re-attached along an unchanged outline moves no cloth;
    laid on the old seam, 33 of 132 such edits on a shirt folded the cloth and the rest moved pieces up to 17 mm,
    2026-10-14); it still counts for the scale."""
    po = {p['name']: p for p in old_spec['pieces']}
    pn = {p['name']: p for p in new_spec['pieces']}
    ol_o, ol_n = S.Outlines(po), S.Outlines(pn)
    old = {sm['id']: sm for sm in old_spec.get('seams', []) if sm.get('enabled', True)}
    split = _split_seam_ids(old_spec, new_spec)
    out = []
    for sm in new_spec.get('seams', []):
        so = old.get(sm['id'])
        if so is None or sm['id'] in split or not sm.get('enabled', True):
            continue
        if sm['a']['piece'] in skip or sm['b']['piece'] in skip:
            continue
        keys = [k for k in ('a', 'b') if 'line' not in sm[k] and 'line' not in so[k]
                and sm[k]['piece'] == so[k]['piece'] and sm[k]['piece'] in ol_n and sm[k]['piece'] in ol_o]
        if not keys:
            continue
        moved = {'from': 0.0, 'to': 0.0}
        for k in keys:
            on, oo = ol_n[sm[k]['piece']], ol_o[so[k]['piece']]
            for e in ('from', 'to'):
                moved[e] += float(np.linalg.norm(on.at(on.s_of(*sm[k][e])) - oo.at(oo.s_of(*so[k][e]))))
        base = 'from' if moved['from'] <= moved['to'] else 'to'
        ln = {k: abs(ol_n[sm[k]['piece']].span(sm[k])) for k in keys}
        lo = {k: abs(ol_o[so[k]['piece']].span(so[k])) for k in keys}
        kr = min(keys, key=lambda k: abs(ln[k] - lo[k]))
        scale = ln[kr] / max(lo[kr], 1e-9)
        for k in keys:
            if _same_outline(po[sm[k]['piece']], pn[sm[k]['piece']]):
                continue
            out.append((sm[k]['piece'], sm[k], so[k], base, scale))
    return out


def outline_images(old_spec, new_spec, name, Vb, skip=(), out_dir=None):
    """psi of the new mesh's outline vertices Vb of piece `name`: where each was in the last result's layout.
    skip: pieces carried along (followers), whose seams do not hold the sides sewn to them. out_dir: point of the old
    outline (layout) -> (direction in the layout, weight) the added cloth is laid along there (lay_added's field), or
    None: a sewn side lengthened past its old end goes on that way (see image())."""
    ol = S.Outline(next(p for p in new_spec['pieces'] if p['name'] == name))
    s = _outline_s(ol, Vb)
    acc, cnt = np.zeros_like(Vb), np.zeros(len(Vb))
    ends = []                                  # (outline s, correction) at the ends of sewn sides
    for pc, sn, so, base, scale in _sewn_sides(old_spec, new_spec, skip):
        if pc != name:
            continue
        Pn = S.side_polyline(new_spec, sn, {name: ol}, step=0.5)
        Po = S.side_polyline(old_spec, so, step=0.5)
        Ln = S.polyline_len(Pn)
        Lo = S.polyline_len(Po)
        s0, span = ol.s_of(*sn['from']), ol.span(sn)
        u_from = (s - s0) % ol.L if span > 0 else (s0 - s) % ol.L          # arc from the side's 'from' end
        on = u_from <= abs(span) + 1e-6

        def image(uf):                                 # arc from the new side's 'from' -> point on the old side
            uf = np.atleast_1d(np.asarray(uf, float))
            u = uf if base == 'from' else Ln - uf      # arc from the base end
            u = u / max(Ln, 1e-9) * scale * Lo         # the same fraction of the seam on both sides
            out = _along(Po, u) if base == 'from' else _along(Po, Lo - u)
            # past the old side's far end (the side lengthened), where the added cloth is laid along one direction
            # (lay_added, out_dir): along that same direction, blended in from the old side carried on (the line
            # the plane carried on meets, near the old cloth) as the cloth's straight lay is. A flared mini skirt's
            # side seams let down 700 mm carried on along the flare went 380 mm out sideways; the added cloth
            # fanned out and the two pieces went through each other 1600 times. Laid straight, the seam's two sides
            # are one line (Fable review 2026-12-22; the new side's own shape there matched neither: a skirt let
            # down 153 mm crossed 37 times at its side seams)
            past = u > Lo + 1e-6
            if past.any() and scale > 1e-9 and out_dir is not None:
                Pend = Po[-1] if base == 'from' else Po[0]
                dw = out_dir(Pend)
                if dw is not None:
                    ue = Ln / scale if base == 'from' else Ln - Ln / scale
                    d2, wc = dw
                    out[past] = (1 - wc) * out[past] + wc * (Pend + np.abs(uf[past] - ue)[:, None] * d2[None])
            return out
        acc[on] += image(u_from[on])
        cnt[on] += 1
        pe = image(np.array([0.0, Ln]))
        ends.append((ol.s_of(*sn['from']), pe[0] - Pn[0]))
        ends.append((ol.s_of(*sn['to']), pe[1] - Pn[-1]))
    psi = Vb.astype(float).copy()
    sewn = cnt > 0
    psi[sewn] = acc[sewn] / cnt[sewn][:, None]
    free = ~sewn
    if free.any() and ends:
        es = np.array([e[0] for e in ends])
        ec = np.array([e[1] for e in ends])
        for k in np.nonzero(free)[0]:
            back = (s[k] - es) % ol.L                  # arc back to each sewn end
            fwd = (es - s[k]) % ol.L
            a, b = int(back.argmin()), int(fwd.argmin())
            t = back[a] / max(back[a] + fwd[b], 1e-9)
            psi[k] = Vb[k] + (1 - t) * ec[a] + t * ec[b]
    return psi


def mean_value_weights(poly, Q):
    """(len(Q), len(poly)) mean value coordinates of the points Q in the closed polygon poly (Floater 2003)."""
    W = np.zeros((len(Q), len(poly)))
    poly, Q = np.asarray(poly, float), np.asarray(Q, float)
    m = len(poly)
    if not m or not len(Q):
        return W
    nxt, prv = np.r_[1:m, 0], np.r_[m - 1, 0:m - 1]          # np.roll by -1 and by 1 along the polygon
    px, py = poly[:, 0], poly[:, 1]
    for k0 in range(0, len(Q), 512):
        q = Q[k0:k0 + 512]
        # the two components apart: the same operations in the same order as the norm, roll and sum of the (n, m, 2)
        # array they replace (the same bits; 0.1 s of an edit's carry at 6 mm went to the 3-D temporaries, 2026-12-22)
        dx, dy = px[None, :] - q[:, 0:1], py[None, :] - q[:, 1:2]
        r = np.maximum(np.sqrt(dx * dx + dy * dy), 1e-12)
        dxn, dyn, rn = dx[:, nxt], dy[:, nxt], r[:, nxt]
        cross = dx * dyn - dy * dxn
        dot = dx * dxn + dy * dyn
        tan_half = cross / np.maximum(r * rn + dot, 1e-12)
        w = (tan_half[:, prv] + tan_half) / r
        W[k0:k0 + 512] = w / w.sum(1, keepdims=True)
    return W


def signed_areas(V, T):
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))


def bind(Q, V, T, X):
    """X evaluated at the flat points Q of a mesh (flat V, triangles T): barycentric in the nearest triangle, not
    clamped, so a point outside the mesh lands on the nearest triangle's plane carried on."""
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    v0, v1 = B - A, C - A
    d00 = (v0 * v0).sum(1); d01 = (v0 * v1).sum(1); d11 = (v1 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    den = np.where(np.abs(den) < 1e-18, 1e-18, den)
    try:                                   # in Blender: the nearest triangle from a BVH (C), else numpy below
        from mathutils.bvhtree import BVHTree
        # the lists made by numpy and the points given as plain tuples (the same floats; 30 000 Vector objects and
        # per-point float() were most of this on an edit at 6 mm, 2026-12-22)
        V3 = np.zeros((len(V), 3)); V3[:, :2] = V
        bvh = BVHTree.FromPolygons(V3.tolist(), np.asarray(T).tolist(), all_triangles=True)
        near = bvh.find_nearest
        t = np.array([near((x, y, 0.0))[2] for x, y in np.asarray(Q, float).tolist()])
        v2 = Q - A[t]
        d20 = (v2 * v0[t]).sum(1); d21 = (v2 * v1[t]).sum(1)
        v = (d11[t] * d20 - d01[t] * d21) / den[t]
        w = (d00[t] * d21 - d01[t] * d20) / den[t]
        u = 1 - v - w
        return u[:, None] * X[T[t, 0]] + v[:, None] * X[T[t, 1]] + w[:, None] * X[T[t, 2]]
    except ImportError:
        pass
    out = np.zeros((len(Q), X.shape[1]))

    def seg_d(q, P0, P1):
        D = P1 - P0
        t = np.clip(((q[:, None, :] - P0[None]) * D[None]).sum(-1) / np.maximum((D * D).sum(1), 1e-12)[None], 0, 1)
        return np.linalg.norm(P0[None] + t[..., None] * D[None] - q[:, None, :], axis=-1)
    for k0 in range(0, len(Q), 64):
        q = Q[k0:k0 + 64]
        v2 = q[:, None, :] - A[None]
        d20 = (v2 * v0[None]).sum(-1); d21 = (v2 * v1[None]).sum(-1)
        v = (d11[None] * d20 - d01[None] * d21) / den[None]
        w = (d00[None] * d21 - d01[None] * d20) / den[None]
        u = 1 - v - w
        inside = (u >= -1e-9) & (v >= -1e-9) & (w >= -1e-9)
        dist = np.minimum(np.minimum(seg_d(q, A, B), seg_d(q, B, C)), seg_d(q, C, A))
        dist = np.where(inside, -1.0, dist)
        t = dist.argmin(1)
        r = np.arange(len(q))
        out[k0:k0 + 64] = (u[r, t, None] * X[T[t, 0]] + v[r, t, None] * X[T[t, 1]] + w[r, t, None] * X[T[t, 2]])
    return out


def _piece_mesh(pat, idx, X, n):
    names = [str(x) for x in pat['names']]
    offs = list(idx['offs']) + [len(idx['flat'])]
    j = names.index(n)
    return idx['flat'][offs[j]:offs[j + 1]], idx['F'][idx['fp'] == j] - offs[j], X[offs[j]:offs[j + 1]]


def _follow(old_spec, new_spec, group, skip, old_pat, old_idx, X_old, new_pat, rigid=None, placed=None):
    """Carry a group of followers whole: the rotation + shift that takes their seam sides (as they hung) to the
    sides they are sewn to (as carried, sides laid where drawn). placed: {piece: (V, T, X)} the new meshes as
    carried: a side sewn to one of them is taken from it (added cloth is laid apart from the plane carried on, and a
    cuff fitted to the plane went back to where a hem let down crossed itself). Returns ({piece: (n, 3)}, rms mm) or
    (None, rms)."""
    onames = [str(n) for n in old_pat['names']]
    old = {sm['id']: sm for sm in old_spec.get('seams', []) if sm.get('enabled', True)}
    P, Q = [], []
    for sm in new_spec.get('seams', []):
        if not sm.get('enabled', True):
            continue
        for g, c in (('a', 'b'), ('b', 'a')):
            pg, pc = sm[g]['piece'], sm[c]['piece']
            if pg not in group or pc in group:
                continue
            line = 'line' in sm[c]
            if line and (sm['id'] not in old or 'line' not in old[sm['id']][c]):
                continue
            if pg not in onames or pc not in onames:
                continue
            Pg = S.side_polyline(new_spec, sm[g], step=2.0)
            Pc = S.side_polyline(new_spec, sm[c], step=2.0)
            m = max(3, len(Pg), len(Pc))
            Pg, Pc = S.resample(Pg, m), S.resample(Pc, m)
            Vg, Tg, Xg = _piece_mesh(old_pat, old_idx, X_old, pg)
            Vc, Tc, Xc = _piece_mesh(old_pat, old_idx, X_old, pc)
            P.append(bind(Pg, Vg, Tg, Xg))
            if line:                                   # a line inside: as far as the cloth under it went
                was = bind(S.resample(S.side_polyline(old_spec, old[sm['id']][c], step=2.0), m), Vc, Tc, Xc)
                if placed and pc in placed:
                    now = bind(Pc, *placed[pc])
                else:
                    now = bind(back_map(rigid[pc], Pc) if rigid and pc in rigid else Pc, Vc, Tc, Xc)
                Q.append(P[-1] + now - was)
            elif placed and pc in placed:                # the side as carried
                Q.append(bind(Pc, *placed[pc]))
            elif rigid and pc in rigid:                # sewn to a piece moved whole: follow that motion
                Q.append(bind(back_map(rigid[pc], Pc), Vc, Tc, Xc))
            else:
                Q.append(bind(outline_images(old_spec, new_spec, pc, Pc, skip), Vc, Tc, Xc))
    if not P:
        return None, float('inf')
    P, Q = np.vstack(P), np.vstack(Q)
    from ..solver.rigid_fit import plane_normal
    hung = [_piece_mesh(old_pat, old_idx, X_old, g)[2] for g in group if g in onames]
    R, t, rms = _rigid_fit(P, Q, normal=plane_normal(np.vstack(hung)) if hung else None)
    if rms > max(FOLLOW_RMS_MM, FOLLOW_RMS_FRAC * float(np.linalg.norm(Q - P, axis=1).mean())):
        return None, rms
    out = {}
    nnames = [str(x) for x in new_pat['names']]
    for g in group:
        if g in onames and g in nnames:
            # the new mesh of the piece (an unchanged outline is meshed anew when a sewn partner changes: the seam
            # points follow the partner's, 187 -> 167 vertices on a turn-up) laid on the old one, then moved
            Vg, Tg, Xg = _piece_mesh(old_pat, old_idx, X_old, g)
            out[g] = bind(np.asarray(new_pat[f"V{nnames.index(g)}"], float), Vg, Tg, Xg) @ R.T + t
    return out, rms


MIN_AREA_MM2 = 1e-4    # a carried triangle smaller than this in 3D: the solver drops it and stops (2026-10-08)


def tri_areas_3d(X, T):
    T = np.asarray(T)
    return 0.5 * np.linalg.norm(np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]), axis=1)


SAME_SHAPE_MM = 0.05   # a pattern within this of a result's mesh (outline both ways, internal lines onto its edges)


def _mesh_ring(V, F):
    """The outline of one piece's flat mesh as a ring of vertex indices, or None when it is not one ring (a hole)."""
    F = np.asarray(F, np.int64)
    e = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
    if not len(e):
        return None
    # the edges as one number each (a * n + b keeps their (a, b) order): np.unique on rows sorts a structured view,
    # several times slower (0.07 s of an edit's carry at 6 mm, 2026-12-22)
    n = int(e.max()) + 1
    u, c = np.unique(e[:, 0] * n + e[:, 1], return_counts=True)
    k = u[c == 1]
    b = np.c_[k // n, k % n]
    if len(b) < 3:
        return None
    nxt = {}
    for a, z in b:
        nxt.setdefault(int(a), []).append(int(z))
        nxt.setdefault(int(z), []).append(int(a))
    if any(len(v) != 2 for v in nxt.values()):
        return None
    start = int(b[0, 0])
    ring, prev, cur = [start], None, start
    while True:
        a, z = nxt[cur]
        step = z if a == prev else a
        if step == start:
            break
        ring.append(step)
        prev, cur = cur, step
        if len(ring) > len(nxt):
            return None
    return np.array(ring) if len(ring) == len(nxt) else None


def piece_from_mesh(piece, V, F):
    """The piece as its result's mesh shows it: the same edges (ids, order) laid on the mesh's outline, each from the
    outline point nearest its start corner to the next one's. For a garment whose pattern was edited after it was
    dressed on another PC (the pattern it was dressed with is not there): the carry then reads how the edited edges
    moved, as on the PC it was edited on. None when the mesh's outline is not one ring or the corners do not follow
    it in order (the carry is then not offered for this piece)."""
    V = np.asarray(V, float)
    ring = _mesh_ring(V, F)
    if ring is None:
        return None
    R = V[ring]
    ol = S.Outline(piece)
    area = lambda P: 0.5 * float(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]))
    if (area(R) > 0) != (area(ol.B) > 0):
        R = R[::-1]
    starts = [np.asarray(e['pts'][0], float) for e in piece['edges']]
    k = [int(np.argmin(np.linalg.norm(R - p, axis=1))) for p in starts]
    n = len(R)
    rel = [(x - k[0]) % n for x in k]
    if len(set(k)) != len(k) or any(b <= a for a, b in zip(rel, rel[1:])):
        return None
    out = dict(piece, edges=[])
    for j, e in enumerate(piece['edges']):
        a, b = k[j], k[(j + 1) % len(k)]
        idx = [(a + t) % n for t in range(((b - a) % n) or n)] + [b]
        out['edges'].append(dict(e, pts=[[round(float(x), 4), round(float(y), 4)] for x, y in R[idx]]))
    return out


def dressed_spec_from_mesh(spec, pat, idx, tol=SAME_SHAPE_MM):
    """The pattern a garment was dressed with, as far as its mesh shows it (a result folder made from the .blend
    alone): `spec` with each piece whose outline is not the mesh's laid on the mesh (piece_from_mesh). Returns (spec,
    [pieces laid on the mesh], [pieces that differ but could not be laid]). The seams, internal lines and folds are
    the current ones: their edits are not seen (DECISIONS cloth-sim-unsynced-blend-from-mesh-2026-11-15)."""
    try:
        changed = [n for n, _ in shape_changed(spec, pat, idx, tol)]
    except KeyError:                    # a mesh whose outlines are not at the front of its vertices: not compared
        return spec, [], [str(x) for x in pat['names']]
    if not changed:
        return spec, [], []
    import copy
    names = [str(x) for x in pat['names']]
    offs = list(idx['offs']) + [len(idx['flat'])]
    out = copy.deepcopy(spec)
    laid, failed = [], []
    for pc in out['pieces']:
        if pc['name'] not in changed:
            continue
        j = names.index(pc['name'])
        V = np.asarray(idx['flat'], float)[offs[j]:offs[j + 1]]
        F = np.asarray(idx['F'])[np.asarray(idx['fp']) == j] - offs[j]
        new = piece_from_mesh(pc, V, F)
        if new is None:
            failed.append(pc['name'])
            continue
        pc['edges'] = new['edges']
        laid.append(pc['name'])
    return out, laid, failed


def shape_changed(spec, pat, idx=None, tol=SAME_SHAPE_MM):
    """Pieces of the spec whose shape is not the one a result was meshed from (its pattern.npz): the outline against
    the mesh's outline both ways, and every constrained mesh vertex (C: the internal lines sewn or folded, the
    crossings) on the spec's outline or its internal lines (not the baselines, which are never meshed), within tol
    mm. The mesh is not remade, so a result meshed by an older mesher or at another mesh size still matches the
    pattern it came from; a line no constraint was made for shapes no cloth. Pieces only in one of the two (added or
    switched off since) are not counted. Returns [(piece, mm)]."""
    from .pattern_build import dist_to_ring, dist_to_segments
    names = [str(n) for n in pat['names']]
    out = []
    for pc in spec['pieces']:
        n = pc['name']
        if n not in names or not pc.get('enabled', True):
            continue
        j = names.index(n)
        V = np.asarray(pat[f"V{j}"], float)
        Vb = V[:int(pat['nb'][j])]
        B = S.Outline(pc).B
        h = float(pat['h']) if 'h' in pat.files else 6.0
        d = float(dist_to_ring(Vb, B).max())       # the mesh's outline on the spec's, and the spec's corners near the
        if float(dist_to_ring(B, Vb).max()) > max(tol, 0.5 * h):     # mesh's (the mesher merges points closer than
            d = max(d, float(dist_to_ring(B, Vb).max()))             # 2.1 mm: a corner can sit 0.1 mm off it)
        C = np.asarray(pat[f"C{j}"]).reshape(-1, 2) if f"C{j}" in pat.files else np.zeros((0, 2), int)
        if d <= tol and len(C):
            segs = [(B, np.roll(B, -1, 0))] + [(L[:-1], L[1:]) for L in
                                             (np.asarray(it['pts'], float) for it in pc.get('internals', [])
                                              if it.get('kind') != 'baseline' and len(it['pts']) >= 2)]
            A = np.vstack([a for a, _ in segs])
            E = np.vstack([b for _, b in segs])
            d = float(dist_to_segments(V[np.unique(C.ravel())], A, E).max())
        if d > tol:
            out.append((n, round(d, 3)))
    return out


def back_map(r, P):
    """Points of the new layout back to where they were: r is (R, t) for a piece moved whole (new = R @ old + t), or
    a function new -> old for one moved in parts (a dart pivoted: the turned part turned back, the rest as it is)."""
    P = np.asarray(P, float)
    if callable(r):
        return r(P)
    R, t = r
    return (P - np.asarray(t, float)) @ np.asarray(R, float)


def carry(old_spec, new_spec, old_pat, old_idx, X_old, new_pat, new_tris, rigid=None, reset=(), sources=None):
    """Transfer the current shape through material correspondence; layout G/R never move it.

    Layout organization is never an edit to the cloth's material. All callers,
    including a reopened document without volatile editor hints, use this path.
    """
    from . import material_frame as MF
    with MF.kept_answers():
        return _carry_framed(MF, old_spec, new_spec, old_pat, old_idx, X_old, new_pat, new_tris, rigid, reset, sources)


def _carry_framed(MF, old_spec, new_spec, old_pat, old_idx, X_old, new_pat, new_tris, rigid, reset, sources):
    target, pat, maps = MF.normalized_target(old_spec, new_spec, new_pat, sources)
    hints = dict(rigid or {})
    for n, mapping in maps.items():
        hint = hints.get(n)
        if hint is not None and not callable(hint):
            hints.pop(n)
        elif callable(hint):
            r, t, _ = mapping
            hints[n] = lambda q, hint=hint, r=r, t=t: hint((np.asarray(q) - t) @ r)
    out, report = _carry_material(old_spec, target, old_pat, old_idx, X_old,
                                  pat, new_tris, hints, reset, sources)
    previous = {p['name']: p for p in old_spec['pieces']}
    current = {p['name']: p for p in target['pieces']}
    onames = list(map(str, old_pat['names']))
    report['material_points'] = {}
    for i, n in enumerate(map(str, new_pat['names'])):
        if n not in out or n not in maps or n in set(reset):
            continue
        src = n if n in onames else (sources or {}).get(n)
        j = onames.index(src)
        ends = list(old_idx['offs']) + [len(old_idx['flat'])]
        a, b = int(ends[j]), int(ends[j + 1])
        V, T, W = old_idx['flat'][a:b], old_idx['F'][old_idx['fp'] == j] - a, X_old[a:b]
        # Only unchanged material geometry has a rigid landmark expectation: where it was, or -- a piece carried
        # along with the edge it is sewn to (followers) -- moved whole, its shape kept (DECISIONS
        # cloth-sim-carry-followers-always-2026-12-22: it stopped every hem let down with a cuff, 20 mm off)
        if MF.legacy_translation(previous[src], current[n]) is not None:
            expected = W
            moved_whole = 'carried along' in (report['pieces'].get(n) or {})   # fitted or not to added cloth
            check = MF.landmarks(V, expected, pat[f'V{i}'], out[n], rigid=moved_whole)
            report['material_points'][n] = check
            if check['count'] and check['max_mm'] > 0.01:
                raise MF.MaterialReferenceError(rpt('{0}: an internal check stopped the 3D update (cloth that should not move moved {1} mm); undo with Ctrl+Z, or select the piece and Back to Adjusted Shape',
                                     n, round(check['max_mm'], 4)))
    return out, report


def _carry_material(old_spec, new_spec, old_pat, old_idx, X_old, new_pat, new_tris, rigid=None, reset=(), sources=None):
    """Positions (mm) of the edited pattern's mesh on the last result. old_pat / old_idx: the last result's
    pattern.npz / scene.idx.npz (flat layout, triangles), X_old: its last frame (mm); new_pat / new_tris: the edited
    spec meshed (pattern_build + triangulate). Returns ({piece: (n, 3)}, report). Pieces the last result did not have
    are left out. rigid: {piece: (R, t)} for pieces the edit moved whole in the layout (new = R @ old + t), or {piece:
    function new -> old} for one moved in parts (back_map): the map is that motion undone, so they hang as they did. Pieces sewn only to sides the edit moved (followers: a turn-up, a
    cuff) are carried whole with them. reset: pieces a Reset put back to their adjusted shapes (X_old holds those
    shapes): each is laid on its own adjusted shape where drawn, and its seams hold nothing (2026-10-20: a sleeve
    edited, then Reset, was still carried and refused). sources: {new piece: the piece it was cut from} (core/cut.py):
    the new piece is laid on that piece's cloth where drawn (with rigid, else as the plain carry). Raises ValueError
    when the edit would lay cloth folded over itself."""
    reset = set(reset)
    groups = followers(old_spec, new_spec, reset)
    unfollowed = {}
    while True:
        skip = (set().union(*groups) if groups else set()) | reset
        moved, bad = {}, None
        for g in groups:
            pos, rms = _follow(old_spec, new_spec, g, skip, old_pat, old_idx, X_old, new_pat, rigid)
            if pos is None:
                bad = g
                break
            moved.update(pos)
            for n in g:
                moved.setdefault('__rms__' + n, rms)
        if bad is None:
            break
        groups = [g for g in groups if g is not bad]      # that group stays where it hung, holding its seams
        for n in bad:                                     # said, not silent (DECISIONS cloth-sim-carry-followers-always)
            unfollowed[n] = round(float(rms), 2)
    out, rep = _carry(old_spec, new_spec, old_pat, old_idx, X_old, new_pat, new_tris, rigid, skip, reset, sources)
    added = [n for n, r in rep['pieces'].items() if isinstance(r, dict) and r.get('added_verts')]
    # the pieces with a line inside sewn to a follower: where that line went is known only from the piece as carried
    lined = [{sm[c]['piece'] for sm in new_spec.get('seams', []) if sm.get('enabled', True)
              for f, c in (('a', 'b'), ('b', 'a')) if 'line' in sm[c] and sm[f]['piece'] in g} & set(out) for g in groups]
    if groups and (added or any(lined)):               # fitted again onto the sides as they were laid
        nn = [str(x) for x in new_pat['names']]
        placed = {n: (np.asarray(new_pat[f"V{nn.index(n)}"], float), new_tris[nn.index(n)], out[n])
                  for n in set(added).union(*lined)}
        for g, ln in zip(groups, lined):
            if not (added or ln):
                continue
            pos, rms = _follow(old_spec, new_spec, g, skip, old_pat, old_idx, X_old, new_pat, rigid, placed)
            if pos is not None and ln:
                hung = {n: bind(np.asarray(new_pat[f"V{nn.index(n)}"], float), *_piece_mesh(old_pat, old_idx, X_old, n))
                        for n in pos}
                if all(float(np.linalg.norm(pos[n] - hung[n], axis=1).max()) <= LINE_MOVED_MM for n in pos):
                    pos = hung
            if pos is not None:
                moved.update(pos)
                for n in g:
                    moved['__rms__' + n] = rms
            else:                                      # fitted to the plane carried on, apart from the hem laid
                for n in g:
                    moved['__refit__' + n] = round(float(rms), 2)
                if ln and all(float(np.linalg.norm(
                        moved[n] - bind(np.asarray(new_pat[f"V{nn.index(n)}"], float),
                                        *_piece_mesh(old_pat, old_idx, X_old, n)), axis=1).max()) <= MOVED_MM
                        for n in g if n in moved):     # a patch on lines only: it went nowhere, and is said to have stayed
                    unfollowed.update({n: round(float(rms), 2) for n in g})
    onames = [str(x) for x in old_pat['names']]
    ends = list(old_idx['offs']) + [len(old_idx['flat'])]
    rep['followed'], rep['not_followed'] = {}, dict(unfollowed)
    still = set().union(*(g for g, ln in zip(groups, lined) if ln)) if groups else set()
    for n in skip:
        if n in moved:
            out[n] = moved[n]
            rep['pieces'][n] = {'carried along': round(float(moved['__rms__' + n]), 2)}
            if '__refit__' + n in moved:
                rep['pieces'][n]['not fitted to added cloth'] = moved['__refit__' + n]   # moved all the same
            if n in onames:                               # how far it went, for the line the edit reports
                j = onames.index(n)
                was = np.asarray(X_old[int(ends[j]):int(ends[j + 1])], float).mean(0)
                gone = round(float(np.linalg.norm(np.asarray(out[n], float).mean(0) - was)), 1)
                # a patch whose cloth the edit did not move is not said to have moved
                if gone > MOVED_MM or n not in still:
                    rep['followed'][n] = gone
    return out, rep


def _carry(old_spec, new_spec, old_pat, old_idx, X_old, new_pat, new_tris, rigid, skip, reset=(), sources=None):
    onames = [str(n) for n in old_pat['names']]
    offs = list(old_idx['offs']) + [len(old_idx['flat'])]
    F, fp = old_idx['F'], old_idx['fp']
    out, rep = {}, {'pieces': {}}
    laid = []                                           # (piece, psi, Vo, T, Xo): laid together by lay_added
    again = []                                          # (index, piece, Vn, nb, psi's interior from its outline)
    for i, n in enumerate([str(x) for x in new_pat['names']]):
        src = n if n in onames else (sources or {}).get(n)
        if src not in onames:
            continue
        j = onames.index(src)
        Vo = old_idx['flat'][offs[j]:offs[j + 1]]
        Xo = X_old[offs[j]:offs[j + 1]]
        T = F[fp == j] - offs[j]
        Vn = np.asarray(new_pat[f"V{i}"], float)
        if n in reset:                                  # its adjusted shape, the new pattern laid on it where drawn
            out[n] = Xo.copy() if len(Vn) == len(Vo) and same_layout(Vn, Vo) else bind(Vn, Vo, T, Xo)
            rep['pieces'][n] = 'reset (placed)'
            continue
        if n in skip:
            continue
        if len(Vn) == len(Vo) and same_layout(Vn, Vo):
            out[n] = Xo.copy()
            rep['pieces'][n] = 'unchanged'
            continue
        nb = int(new_pat['nb'][i])
        if rigid and n in rigid:
            X = bind(back_map(rigid[n], Vn), Vo, T, Xo)
            out[n] = X
            rep['pieces'][n] = 'moved whole' if not callable(rigid[n]) else 'moved in parts'
            nz = int((tri_areas_3d(X, new_tris[i]) < MIN_AREA_MM2).sum())
            if nz:
                raise ValueError(rpt("{0}: the edit would lay cloth flat to nothing ({1} triangles)", n, nz))
            continue
        Wmv = {}

        def interior(psi, Vn=Vn, nb=nb, Wmv=Wmv):
            corr = psi[:nb] - Vn[:nb]
            if nb < len(Vn) and np.abs(corr).max() > 1e-9:
                if 'w' not in Wmv:                      # made once, used again by the second pass
                    Wmv['w'] = mean_value_weights(Vn[:nb], Vn[nb:])
                psi[nb:] = Vn[nb:] + Wmv['w'] @ corr
            return corr
        psi = Vn.copy()
        psi[:nb] = outline_images(old_spec, new_spec, n, Vn[:nb], skip)
        corr = interior(psi)
        laid.append((n, psi, Vo, T, Xo))
        again.append((i, n, Vn, nb, interior))
        rep['pieces'][n] = {'outline_shift_max_mm': round(float(np.linalg.norm(corr, axis=1).max()), 2),
                            'verts': [int(len(Vo)), int(len(Vn))]}
    nn = [str(x) for x in new_pat['names']]
    st = np.asarray(new_pat['stitch']).reshape(-1, 4) if 'stitch' in new_pat else np.zeros((0, 4), np.int64)
    links = {(nn[int(a)], nn[int(b)]) for a, b in st[:, [0, 2]]}
    # the direction the added cloth is laid along, made once; the sewn sides lengthened past their old ends are
    # mapped along it too, and the cloth is laid by the same field (made again from the second psi, the seam's
    # line and the cloth's direction parted a little: Fable review 2026-12-22)
    field = added_field(laid, links, base_too=False)
    for q, (i, n, Vn, nb, interior) in enumerate(again):
        if n in field['own']:
            psi1 = laid[q][1]
            psi = Vn.copy()
            psi[:nb] = outline_images(old_spec, new_spec, n, Vn[:nb], skip,
                                      out_dir=lambda P, n=n: field_dir(field, n, P))
            interior(psi)
            # only past the last result's outline, in as lay_added blends the straight lay in: the interior is
            # made from the whole outline, and the seams' new line moved the cloth that was there too (the trouser
            # legs let down 150 mm went through themselves 21 times at the crotch, a skirt 48 by its side seams)
            # Taken in over two mesh edges, a line that goes far sideways lays the cloth between over itself (a
            # jacket's hem let down 100 mm was refused): taken in more slowly where it would, at last not at all
            to, a0 = psi - psi1, signed_areas(Vn, new_tris[i])
            for wide in (1.0, 2.0, 4.0, 8.0, None):
                psi = psi1 if wide is None else psi1 + added_weight(field, n, wide)[:, None] * to
                if not ((signed_areas(psi, new_tris[i]) <= 0) & (a0 > 0)).any():
                    break
            if wide != 1.0:
                rep['pieces'][n]['seam_line_blend'] = wide or 0
            laid[q] = (n, psi) + laid[q][2:]
            corr = psi[:nb] - Vn[:nb]
            rep['pieces'][n]['outline_shift_max_mm'] = round(float(np.linalg.norm(corr, axis=1).max()), 2)
        psi = laid[q][1]
        a0, a1 = signed_areas(Vn, new_tris[i]), signed_areas(psi, new_tris[i])
        if ((a1 <= 0) & (a0 > 0)).any():
            raise fold_error(new_spec, n, Vn, new_tris[i][(a1 <= 0) & (a0 > 0)])
    res = lay_added(laid, links, field)
    close_added_seams(new_pat, res)
    for n, X, added in res:
        out[n] = X
        if added is not None and (added[0] > 0).any():
            rep['pieces'][n]['added_verts'] = int((added[0] > 0).sum())
    return out, rep


SEAM_FALLOFF_MM = 150.0   # how far into the added cloth a seam's closing reaches (Gaussian, in the layout)

def close_added_seams(new_pat, res):
    """Seams through added cloth closed again (res from lay_added, changed in place). Each side of a seam let down is
    laid from its own piece's outline, so the two sides part (up to 54 mm on a skirt's side seams let down 153 mm,
    and the front and back crossed there). A stitch with a point in added cloth on both sides goes half way between
    them; with one side not added (laid where it was) it goes to that side. Stitches to a piece not laid here (a
    follower, fitted afterwards to the sides as laid; a piece the edit did not change) are left. The added cloth of
    a piece follows its nearest stitch point moved, less with the distance from it."""
    if 'stitch' not in (new_pat.files if hasattr(new_pat, 'files') else new_pat):
        return
    names = [str(x) for x in new_pat['names']]
    at = {n: i for i, (n, _, a) in enumerate(res)}
    if not any(a is not None for _, _, a in res):
        return
    st = np.asarray(new_pat['stitch']).reshape(-1, 4).astype(np.int64)

    def wt(i, v):
        a = res[i][2]
        return 0.0 if a is None else float(a[0][v])
    fix = {}                                       # piece -> {vertex: correction}
    for pa, va, pb, vb in st:
        ia, ib = at.get(names[pa]), at.get(names[pb])
        if ia is None or ib is None:
            continue
        wa, wb = wt(ia, va), wt(ib, vb)
        if wa <= 0 and wb <= 0:
            continue
        xa, xb = res[ia][1][va], res[ib][1][vb]
        tgt = 0.5 * (xa + xb) if wa > 0 and wb > 0 else (xb if wa > 0 else xa)
        for i, v, w_ in ((ia, va, wa), (ib, vb, wb)):
            if w_ > 0:
                fix.setdefault(i, {})[int(v)] = tgt - res[i][1][v]
    for i, f in fix.items():
        n, X, (wf, base, psi) = res[i]
        sv = np.array(sorted(f))
        dl = np.array([f[v] for v in sv])
        tv = np.nonzero(wf > 0)[0]
        for k0 in range(0, len(tv), 1024):
            q = tv[k0:k0 + 1024]
            d = np.linalg.norm(psi[q][:, None, :] - psi[sv][None], axis=-1)
            jn = d.argmin(1)
            dn = d[np.arange(len(q)), jn]
            X[q] += dl[jn] * np.exp(-(dn / SEAM_FALLOFF_MM) ** 2)[:, None]


ADDED_FROM = 1.0       # cloth added past the last result's outline: laid by the plane carried on up to this many of
ADDED_FULL = 3.0       # its mesh edges out, by the straight line (lay_added) from this many, blended between. Measured
                       # on a narrow strip widened 14 mm: it starts 12 points inside the body laid this way, 2 by the
                       # plane (both gone in 300 frames); a later start (3 to 8 edges) gave trouser legs let down
                       # 150 mm 88 crossings of their own cloth, against 14 from here
SIGMA_MIN_MM = 100.0  # the outward direction is averaged over the cloth within a few of this (or 1.5 x the longest
                       # addition) in 3D: a hem's waves average out, a seam's two sides get the same direction


def _in_ring(P, R):
    """Points P inside the closed polygon R (even-odd rule): the mesher's test (core/pattern_build.points_in_polygon,
    the same expression on the edges that reach a point's row, native where the mesher's DLL is loaded; every point
    against every edge here was 0.07 s of an edit's carry at 6 mm, 2026-12-22). Under 3 corners, as before."""
    if len(R) >= 3:
        from . import pattern_build as PB
        return PB.points_in_polygon(np.asarray(P, float), np.asarray(R, float))
    inside = np.zeros(len(P), bool)
    A, B = R, np.roll(R, -1, 0)
    for k0 in range(0, len(P), 2048):
        q = P[k0:k0 + 2048]
        y, x = q[:, 1:2], q[:, 0:1]
        c = (A[None, :, 1] > y) != (B[None, :, 1] > y)
        with np.errstate(divide='ignore', invalid='ignore'):
            xc = A[None, :, 0] + (y - A[None, :, 1]) * (B[None, :, 0] - A[None, :, 0]) / (B[None, :, 1] - A[None, :, 1])
        inside[k0:k0 + 2048] = (c & (x < xc)).sum(1) % 2 == 1
    return inside


def _nearest_on_ring(P, R):
    """(segment j, t in [0, 1], distance) of each point P's nearest point on the closed polygon R."""
    A, D = R, np.roll(R, -1, 0) - R
    ll = np.maximum((D * D).sum(1), 1e-12)
    J, Tt, Dist = np.zeros(len(P), np.int64), np.zeros(len(P)), np.zeros(len(P))
    for k0 in range(0, len(P), 256):
        q = P[k0:k0 + 256]
        t = np.clip(((q[:, None, :] - A[None]) * D[None]).sum(-1) / ll[None], 0, 1)
        d = np.linalg.norm(A[None] + t[..., None] * D[None] - q[:, None, :], axis=-1)
        j = d.argmin(1)
        r = np.arange(len(q))
        J[k0:k0 + 256], Tt[k0:k0 + 256], Dist[k0:k0 + 256] = j, t[r, j], d[r, j]
    return J, Tt, Dist


def _grads(V, T, X):
    """(m, 3, 2) the map of each triangle from its flat layout to 3D."""
    e1, e2 = V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]
    E1, E2 = X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    det = np.where(np.abs(det) < 1e-12, 1e-12, det)
    inv = np.stack([np.stack([e2[:, 1], -e2[:, 0]], 1), np.stack([-e1[:, 1], e1[:, 0]], 1)], 1) / det[:, None, None]
    return E1[:, :, None] * inv[:, None, 0, :] + E2[:, :, None] * inv[:, None, 1, :]


def _binned(C, V, W, size):
    """Points C (3D) with values V and weights W gathered into cubes of `size`: (weighted centers, sums of W * V,
    sums of W). A Gaussian average over a few hundred cubes instead of every triangle (6.5 s -> well under 1 s
    on a skirt at 6 mm)."""
    key = np.floor(C / size).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    m = inv.max() + 1
    sw = np.bincount(inv, W, m)
    cen = np.stack([np.bincount(inv, W * C[:, i], m) for i in range(3)], 1) / np.maximum(sw, 1e-12)[:, None]
    sv = np.stack([np.bincount(inv, W * V[:, i], m) for i in range(V.shape[1])], 1)
    return cen, sv, sw


def _hull(P):
    """Convex hull of 2D points, counter-clockwise (monotone chain)."""
    P = np.unique(P, axis=0)
    if len(P) < 3:
        return P

    def half(Q):
        h = []
        for q in Q:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(q)
        return h
    lo, up = half(P), half(P[::-1])
    return np.array(lo[:-1] + up[:-1])


def _added_prep(jobs, base_too=True, field_too=True):
    """Per piece of jobs: (piece, base, None or the added cloth's geometry), and the sources of the field (see
    lay_added). The two passes of _carry each need one half: base_too False leaves base (the plane carried on) out,
    field_too False the sources."""
    prep, src = [], []
    for n, psi, Vo, T, Xo in jobs:
        base = bind(psi, Vo, T, Xo) if base_too else None
        ring = _mesh_ring(Vo, T) if len(T) else None
        if ring is None:
            prep.append((n, base, None))
            continue
        R = Vo[ring]
        k = np.nonzero(~_in_ring(psi, R))[0]
        if not len(k):
            prep.append((n, base, None))
            continue
        j, t, s = _nearest_on_ring(psi[k], R)
        Hl = _hull(R)
        so = np.where(_in_ring(psi[k], Hl), 0.0, _nearest_on_ring(psi[k], Hl)[2]) if len(Hl) >= 3 else s
        E_ = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
        h = float(np.median(np.linalg.norm(Vo[E_[:, 0]] - Vo[E_[:, 1]], axis=1)))
        far = so > ADDED_FROM * h
        if not far.any():
            prep.append((n, base, None))
            continue
        k, j, t, s, so = k[far], j[far], t[far], s[far], so[far]
        nxt = (j + 1) % len(R)
        c = R[j] + t[:, None] * (R[nxt] - R[j])
        if not field_too:
            prep.append((n, base, (psi, R, ring, Xo, k, j, t, so, c, None, None, None, h, -1)))
            continue
        # the cloth's direction towards the outline where cloth was added, in 3D, per old triangle
        G = _grads(Vo, T, Xo)
        cen = Vo[T].mean(1)
        H = R[np.unique(np.r_[j, nxt])]                 # the old outline's points next to added cloth
        dmin, near = np.full(len(cen), np.inf), np.zeros(len(cen), np.int64)
        for h0 in range(0, len(H), 64):
            dd = ((cen[:, None, :] - H[None, h0:h0 + 64]) ** 2).sum(-1)
            a_ = dd.argmin(1)
            v_ = dd[np.arange(len(cen)), a_]
            better = v_ < dmin
            dmin[better], near[better] = v_[better], a_[better] + h0
        dmin = np.sqrt(dmin)
        ok = dmin > 2.0
        if not ok.any():                               # a piece all within 2 mm of its outline: nothing to average
            prep.append((n, base, None))
            continue
        nt = (H[near] - cen) / np.maximum(dmin, 1e-9)[:, None]
        o = np.einsum('tij,tj->ti', G, nt)
        o /= np.maximum(np.linalg.norm(o, axis=1, keepdims=True), 1e-12)
        e1, e2 = Vo[T[:, 1]] - Vo[T[:, 0]], Vo[T[:, 2]] - Vo[T[:, 0]]
        area = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
        C3_ = Xo[T].mean(1)[ok]
        prep.append((n, base, (psi, R, ring, Xo, k, j, t, so, c, C3_, nt[ok], area[ok], h, len(src))))
        src.append((C3_, o[ok], area[ok]))
    return prep, src


def added_field(jobs, links=(), prep=None, base_too=True):
    """The direction cloth added past the last result's outline is laid along (lay_added): {'pooled': {group: the
    3D average's cubes and width}, 'own': {piece: its layout's average}, 'root': {piece: group}, 'ring': {piece:
    (old outline in the layout, as it hangs)}, 'prep': per piece as _added_prep made it}. Pieces with no added cloth
    are in none of them."""
    if prep is None:
        prep, src = _added_prep(jobs, base_too)
    else:
        prep, src = prep
    field = {'pooled': {}, 'own': {}, 'root': {}, 'ring': {}, 'prep': (prep, src)}
    if not src:
        return field
    # the pieces with added cloth, in groups sewn together: each group's own average and width
    grp = {n: n for n, _, p in prep if p is not None}

    def root(a):
        while grp[a] != a:
            a = grp[a]
        return a
    for a, b in links:
        if a in grp and b in grp:
            grp[root(a)] = root(b)
    comp = {}
    for n, _, p in prep:
        if p is not None:
            comp.setdefault(root(n), []).append(p)
    pooled = {}
    for r_, ps in comp.items():
        C3 = np.vstack([src[p[13]][0] for p in ps])
        O3 = np.vstack([src[p[13]][1] for p in ps])
        W3 = np.concatenate([src[p[13]][2] for p in ps])
        sg = max(SIGMA_MIN_MM, 1.5 * max(float(p[7].max()) for p in ps))
        pooled[r_] = _binned(C3, O3, W3, sg / 6.0) + (sg,)
    for n, _, p in prep:
        if p is not None:
            sg = pooled[root(n)][3]
            field['root'][n] = root(n)
            field['own'][n] = _binned(p[9], p[10], p[11], sg / 6.0)[:2]
            field['ring'][n] = (p[1], p[3][p[2]])
    field['pooled'] = pooled
    return field


def _field_at(field, n, q):
    """(D in 3D, coherence, direction in the layout) of the field at points q (3D, as they hang) of piece n."""
    C3, O3, W3, sg = field['pooled'][field['root'][n]]
    C2, N2 = field['own'][n]
    g = np.exp(-((C3[None] - q[:, None]) ** 2).sum(-1) / (2 * sg * sg))
    w = g * W3[None]
    acc = g @ O3
    nrm = np.linalg.norm(acc, axis=1)
    D = acc / np.maximum(nrm, 1e-12)[:, None]
    coh = nrm / np.maximum(w.sum(1), 1e-12)
    d2u = np.exp(-((C2[None] - q[:, None]) ** 2).sum(-1) / (2 * sg * sg)) @ N2
    return D, coh, d2u


def added_weight(field, n, wide=1.0):
    """The weight lay_added gives its straight lay at the points of piece n the field was made from (the first psi):
    0 inside the last result's outline's convex hull and near it, 1 from ADDED_FULL mesh edges past it, times how much
    the cloth around agrees on one direction. The same weight takes the seams' straight lay (outline_images) into psi.
    From the geometry the field was made with (its nearest points are most of this pass's time). wide: the way from 0
    to 1 this many times longer."""
    p = next(p for m, _, p in field['prep'][0] if m == n)
    psi, _, ring, Xo, k, j, t, so = p[:8]
    h, Xr = p[12], Xo[ring]
    w = np.zeros(len(psi))
    q3 = (1 - t)[:, None] * Xr[j] + t[:, None] * Xr[(j + 1) % len(Xr)]
    coh = np.concatenate([_field_at(field, n, q3[a:a + 512])[1] for a in range(0, len(q3), 512)])
    w[k] = (np.clip((so - ADDED_FROM * h) / ((ADDED_FULL - ADDED_FROM) * h * wide), 0, 1)
            * np.clip((coh - 0.3) / 0.3, 0, 1))
    return w


def field_dir(field, n, P):
    """(unit direction in the layout, weight of the straight lay) at the old outline's point P (layout) of piece n:
    what lay_added lays the cloth along there, with the weight it gives it (where the cloth around points every way
    the weight is 0). None when piece n has no added cloth."""
    if n not in field['own']:
        return None
    R, Xr = field['ring'][n]
    a = int(((R - np.asarray(P, float)) ** 2).sum(1).argmin())
    _, coh, d2 = _field_at(field, n, Xr[a:a + 1])
    d2 = d2[0] / max(float(np.linalg.norm(d2[0])), 1e-12)
    return d2, float(np.clip((coh[0] - 0.3) / 0.3, 0, 1))


FOOT_FACING = 0.3     # an outline edge the added cloth can hang from: its outward side at least this much (cosine) along
                      # the direction laid; a side seam nearly along that direction is not one


def _feet(q, j, t, R, dirs):
    """(segment j, t in [0, 1]) of the old outline R (layout) each added point q hangs from: straight back along the
    direction the cloth is laid (dirs, at the outline's points), not the nearest point (j, t given). From the nearest
    point the cloth beside a hem that slants to that direction was laid up to 40 mm to one side, along a straight
    line where the hem as it hangs turns in folds: a dress let down 150 mm put a fold of its front through its back
    just under the old hem beside the side seam (99 crossings after 300 frames, none from here; 2026-12-22). Only
    the edges in one stretch with the facing edge nearest to the point are looked at: just past a hem's corner the
    way back met the underside of a sleeve cut in one with the body, 290 mm up. A point no edge of its stretch is
    behind hangs from the stretch's nearer end, when that is less to its side than the nearest point."""
    m = len(R)
    nx = (np.arange(m) + 1) % m
    e = R[nx] - R
    turn = np.sign((R[:, 0] * R[nx, 1] - R[nx, 0] * R[:, 1]).sum())
    out = np.c_[e[:, 1], -e[:, 0]] * turn / np.maximum(np.linalg.norm(e, axis=1), 1e-12)[:, None]
    face = (out * 0.5 * (dirs + dirs[nx])).sum(1) > FOOT_FACING
    if not face.any():
        return j, t
    fe = np.nonzero(face)[0]
    # stretches of facing edges next to each other; each point's own is the one nearest to it
    first = np.nonzero(face & ~np.roll(face, 1))[0]
    if not len(first):                             # every edge faces (no closed outline does)
        return j, t
    last = np.array([a + int(np.argmin(np.roll(face, -a))) for a in first]) % m      # the point after its last edge
    lab = np.searchsorted(first, fe, 'right') - 1                                    # -1: the last one, wrapped
    lab[lab < 0] = len(first) - 1
    A, B = R[fe], e[fe]
    BB = np.maximum((B * B).sum(1), 1e-12)
    own = np.zeros(len(q), np.int64)
    if len(first) > 1:
        for k0 in range(0, len(q), 1024):
            wx, wy = q[k0:k0 + 1024, 0:1] - A[None, :, 0], q[k0:k0 + 1024, 1:2] - A[None, :, 1]
            v = np.clip((wx * B[None, :, 0] + wy * B[None, :, 1]) / BB[None], 0, 1)
            own[k0:k0 + 1024] = lab[((wx - v * B[None, :, 0]) ** 2 + (wy - v * B[None, :, 1]) ** 2).argmin(1)]

    def at(j_, t_):
        """(the direction laid at the foot, how far q is to the side of it)"""
        c = (1 - t_)[:, None] * R[j_] + t_[:, None] * R[nx[j_]]
        u = (1 - t_)[:, None] * dirs[j_] + t_[:, None] * dirs[nx[j_]]
        u = u / np.maximum(np.linalg.norm(u, axis=1), 1e-12)[:, None]
        return u, np.abs((q - c)[:, 1] * u[:, 0] - (q - c)[:, 0] * u[:, 1])
    j0, t0 = j, t
    j, t = j.copy(), t.copy()
    hit = np.zeros(len(q), bool)
    for _ in range(3):                             # the direction is the foot's own: found again from the new foot
        u = at(j, t)[0]
        for k0 in range(0, len(q), 1024):
            s_ = slice(k0, k0 + 1024)
            wx, wy = q[s_, 0:1] - A[None, :, 0], q[s_, 1:2] - A[None, :, 1]
            ux, uy = u[s_, 0:1], u[s_, 1:2]
            den = ux * B[None, :, 1] - uy * B[None, :, 0]
            den = np.where(np.abs(den) < 1e-12, 1e-12, den)
            s = (wx * B[None, :, 1] - wy * B[None, :, 0]) / den        # q = A + v e + s u
            v = (wy * ux - wx * uy) / den
            s = np.where((v >= -1e-6) & (v <= 1 + 1e-6) & (s >= -1e-6) & (lab[None] == own[s_, None]), s, np.inf)
            b = s.argmin(1)
            r = np.arange(len(b))
            g = np.isfinite(s[r, b])
            j[s_] = np.where(g, fe[b], j[s_])
            t[s_] = np.where(g, np.clip(v[r, b], 0, 1), t[s_])
            hit[s_] = g
    miss = np.nonzero(~hit)[0]
    if len(miss):
        j[miss], t[miss] = j0[miss], t0[miss]
        c1, c2 = first[own[miss]], last[own[miss]]
        near1 = ((R[c1] - q[miss]) ** 2).sum(1) <= ((R[c2] - q[miss]) ** 2).sum(1)
        jc, tc = j.copy(), t.copy()
        jc[miss], tc[miss] = np.where(near1, c1, c2), 0.0
        m_ = miss[at(jc, tc)[1][miss] < at(j, t)[1][miss]]
        j[m_], t[m_] = jc[m_], 0.0
    return j, t


def lay_added(jobs, links=(), field=None):
    """Positions of carried pieces: [(piece, X, None or (weight of the straight lay per point, the plane carried on,
    psi))] for jobs [(piece, psi, Vo, T, Xo)] (psi: the new mesh's points in the last result's layout; Vo, T, Xo:
    that result's mesh of the piece). links: pairs of pieces sewn together.

    A point inside the last result's cloth is where it was (bind). Cloth added outside it (a hem let down, a sleeve
    lengthened) is laid straight on from the old outline as it hangs: from the outline's point straight back (_feet), its
    distance out along one direction -- the cloth's own 'towards that outline' direction averaged over a wide neighbourhood
    in 3D over the pieces with added cloth sewn together, so a seam's two sides go the same way and a piece nearby
    that is not sewn to them keeps its own -- and its distance along the
    outline along the outline (a corner's wedge). Only past the outline's convex hull: cloth filling a notch (a
    neckline raised) stays on the plane carried on, which follows the cloth around it better. Carried on along the nearest triangle's plane instead (the rule
    before), a wavy hem let down 153 mm fanned out: neighbouring triangles' planes met and the cloth went through
    itself 406 times the moment it was carried, which the run never undid (DECISIONS
    cloth-sim-pattern-edit-carry-2026-10-03, 2026-12-22). field: added_field made before (from the first psi, the
    sewn sides lengthened then mapped along it); made here from jobs when None."""
    if field is None:
        field = added_field(jobs, links)
        prep = field['prep'][0]
    else:                                          # the field made before; the geometry from these jobs' psi
        prep = _added_prep(jobs, field_too=False)[0]
    rootof = field['root']
    res = []
    for n, base, p in prep:
        if p is None:
            res.append((n, base, None))
            continue
        if n not in rootof:                        # added cloth only now (the second psi): laid as it was carried
            res.append((n, base, None))
            continue
        psi, R, ring, Xo, k, j, t, so, c, C2, N2, W2, h, _ = p
        Xr = Xo[ring]
        dirs = np.concatenate([_field_at(field, n, Xr[u0:u0 + 64])[2] for u0 in range(0, len(R), 64)])
        dirs /= np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-12)
        j, t = _feet(psi[k], j, t, R, dirs)
        nxt = (j + 1) % len(R)
        c = (1 - t)[:, None] * R[j] + t[:, None] * R[nxt]
        used = np.unique(np.r_[j, nxt])
        D, coh, d2u = np.zeros((len(used), 3)), np.zeros(len(used)), np.zeros((len(used), 2))
        for u0 in range(0, len(used), 64):
            # d2u: the same direction in this piece's layout, its own cloth's 'towards the outline' averaged alike
            # (one triangle's map is no frame: where the hem folds, neighbours' maps turn it round)
            D[u0:u0 + 64], coh[u0:u0 + 64], d2u[u0:u0 + 64] = _field_at(field, n, Xr[used[u0:u0 + 64]])
        pos = np.full(len(R), -1, np.int64)
        pos[used] = np.arange(len(used))
        ia, ib = pos[j], pos[nxt]
        Dk = (1 - t)[:, None] * D[ia] + t[:, None] * D[ib]
        Dk /= np.maximum(np.linalg.norm(Dk, axis=1, keepdims=True), 1e-12)
        ck = (1 - t) * coh[ia] + t * coh[ib]
        d2 = (1 - t)[:, None] * d2u[ia] + t[:, None] * d2u[ib]
        d2 /= np.maximum(np.linalg.norm(d2, axis=1, keepdims=True), 1e-12)
        p2 = np.c_[-d2[:, 1], d2[:, 0]]
        P0 = (1 - t)[:, None] * Xr[j] + t[:, None] * Xr[nxt]        # the old outline as it hangs
        # across: along the old outline as it hangs, taken over a few of its points on each side (a corner's two
        # sides give one direction, not two), turned to match p2, square to Dk
        m_ = 3
        tu = Xr[(used + m_) % len(R)] - Xr[(used - m_) % len(R)]
        tf = R[(used + m_) % len(R)] - R[(used - m_) % len(R)]
        sg_a, sg_b = np.sign((tf[ia] * p2).sum(1) + 1e-12), np.sign((tf[ib] * p2).sum(1) + 1e-12)
        tau = (1 - t)[:, None] * tu[ia] * sg_a[:, None] + t[:, None] * tu[ib] * sg_b[:, None]
        tau -= (tau * Dk).sum(1, keepdims=True) * Dk
        tau /= np.maximum(np.linalg.norm(tau, axis=1, keepdims=True), 1e-12)
        dl = psi[k] - c
        Y = P0 + (dl * d2).sum(1)[:, None] * Dk + (dl * p2).sum(1)[:, None] * tau
        # blended in from the plane carried on by the distance past the old outline's convex hull: near it (a small
        # edit), inside it (a notch filled) and where the cloth around points every way (an outline grown all round)
        # the plane carried on stays. Known limit: a hem curved inwards (deeper than a few mesh edges) let down keeps
        # the plane carried on until the cloth passes the hull, and may fan out there as before
        w = np.clip((so - ADDED_FROM * h) / ((ADDED_FULL - ADDED_FROM) * h), 0, 1) * np.clip((ck - 0.3) / 0.3, 0, 1)
        X = base.copy()
        X[k] = base[k] + w[:, None] * (Y - base[k])
        wf = np.zeros(len(psi))
        wf[k] = w
        res.append((n, X, (wf, base, psi)))
    return res
