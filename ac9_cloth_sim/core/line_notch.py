# SPDX-License-Identifier: GPL-3.0-or-later
"""Notches on internal lines (no bpy): a matching mark on an internal line, as a notch is on the outline.

Held in the line: it['notches'] = [{"id", "u", "kind"}], u the fraction of the line's whole length (0..1, measured as
core/line_track.LineTrack measures it; a closed line's u is in [0, 1)), the address a seam side on the line has. Ids
share one numbering with the piece's outline notches (draft._new_notch_id). Not on a grain line, and on an open
line not within END_MM of an end (the end is a point already). The line's mirror images (its twin, the other half of
a piece edited symmetrically, the line itself when it is its own mirror image) get the mirror notch, as the outline's
do. Point edits, scales, transforms, joins and slashes keep a notch between the same vertices (core/refs.py
line_notches with restate_line, draft.sides_held)."""
import numpy as np

from ._i18n import rpt

END_MM = 2.0             # = walk.END_MM: a notch this close to an open line's end is the end
MIRROR_MM = 0.5          # a mirror notch is the one this close to the mirror image (draft._twin_notch)


def notches(it):
    return it.get('notches') or []


def track(it):
    from .line_track import LineTrack
    return LineTrack(it['pts'], it.get('closed', False))


def point(it, u):
    """The 2D point of fraction u along internal line it."""
    tr = track(it)
    return np.asarray(tr.at(float(u) * tr.L), float).reshape(2)


def direction(it, u):
    """The unit direction of internal line it at fraction u."""
    tr = track(it)
    s = float(u) * tr.L
    d = np.asarray(tr.at(s + 0.5), float) - np.asarray(tr.at(s - 0.5), float)
    return d / max(float(np.linalg.norm(d)), 1e-9)


def nearest_u(it, q):
    """(u, distance mm) of the point of internal line it nearest q."""
    tr = track(it)
    B, cum = tr.B, tr.cum
    q = np.asarray(q, float).reshape(2)
    best = (0.0, float('inf'))
    for i in range(len(B) - 1):
        a, b = B[i], B[i + 1]
        v = b - a
        L2 = float(v @ v)
        t = 0.0 if L2 < 1e-18 else float(np.clip((q - a) @ v / L2, 0.0, 1.0))
        d = float(np.linalg.norm(a + t * v - q))
        if d < best[1]:
            best = (float(cum[i] + t * np.sqrt(L2)), d)
    L = tr.L if tr.L > 0 else 1.0
    u = best[0] / L
    if it.get('closed') and u >= 1.0 - 1e-9:
        u = 0.0
    return u, best[1]


def tidy(it, u):
    """u as stored: rounded, a closed line's 1 written 0."""
    u = float(u)
    if it.get('closed'):
        u = u % 1.0
        if u > 1.0 - 1e-9:
            u = 0.0
    else:
        u = min(1.0, max(0.0, u))
    return round(u, 9)


def refuse(it, u):
    """Why a notch cannot go at fraction u of internal line it, or None."""
    if it.get('kind') == 'baseline':
        return rpt("a grain line takes no notch")
    if not it.get('closed'):
        L = track(it).L
        if L <= 2 * END_MM or not END_MM <= float(u) * L <= L - END_MM:
            return rpt("a notch on a line goes at least {0} mm from its ends", END_MM)
    return None


def inside(it, u):
    """u kept where a notch can go on an open line: at least END_MM (and a hair) from its ends (a drag pulled past
    an end stops there, as the outline's notch stops at a corner). Closed lines: u as it is."""
    if it.get('closed'):
        return u
    L = track(it).L
    lo = (END_MM + 1e-3) / max(L, 1e-9)
    return min(max(float(u), lo), 1.0 - lo) if lo < 0.5 else 0.5


def _mirrors(spec, name, lid):
    """[(piece, line id, map)] where line lid's notches have their mirror images: draft.mirror_lines and, when the
    line is its own mirror image across the center line of a piece edited symmetrically, the line itself."""
    from . import draft as D
    out = list(D.mirror_lines(spec, name, lid))
    pc = D.piece(spec, name)
    ms, _ = D.self_mirror_line(pc, lid)
    if ms == lid:
        out.append((name, lid, D.self_reflect(pc)))
    return out


def _find(it, nid):
    return next((n for n in notches(it) if n['id'] == nid), None)


def _mirror_notch(spec, name, lid, nid):
    """[(piece, line id, that line's notch id or None, the mirror image point)] of notch nid of line lid."""
    from . import draft as D
    it = D.internal(D.piece(spec, name), lid)
    n = _find(it, nid)
    if n is None:
        return []
    q = point(it, n['u'])
    out = []
    for p, l, M in _mirrors(spec, name, lid):
        jt = D.internal(D.piece(spec, p), l)
        mq = np.asarray(M(np.asarray([q], float)), float).reshape(-1, 2)[0]
        on_center = p == name and l == lid and float(np.linalg.norm(mq - q)) < MIRROR_MM
        best = None
        for m in notches(jt):
            if p == name and l == lid and m['id'] == nid:
                continue
            d = float(np.linalg.norm(point(jt, m['u']) - mq))
            if d < MIRROR_MM and (best is None or d < best[0]):
                best = (d, m['id'])
        if on_center and best is None:
            continue                              # on the center line: its own mirror image
        # on the center line with a notch on it as well: the pair dragged onto the center, kept a pair (it comes
        # apart again when one is moved off, as on the outline)
        out.append((p, l, best[1] if best else None, mq))
    return out


def add(spec, name, lid, u, kind='slit', twins=True):
    """A notch at fraction u of internal line lid of piece name, and its mirror images. Returns {(piece, line): id}.
    ValueError (said for the screen) where it cannot go."""
    from . import draft as D
    pc = D.piece(spec, name)
    it = D.internal(pc, lid)
    u = tidy(it, u)
    why = refuse(it, u)
    if why:
        raise ValueError(why)
    q = point(it, u)
    nid = D._new_notch_id(pc)
    it.setdefault('notches', []).append({'id': nid, 'u': u, 'kind': kind})
    out = {(name, lid): nid}
    for p, l, M in (_mirrors(spec, name, lid) if twins else []):
        jt = D.internal(D.piece(spec, p), l)
        mq = np.asarray(M(np.asarray([q], float)), float).reshape(-1, 2)[0]
        if p == name and l == lid and float(np.linalg.norm(mq - q)) < MIRROR_MM:
            continue
        mu, d = nearest_u(jt, mq)
        if d > MIRROR_MM or refuse(jt, mu):
            continue
        mid = D._new_notch_id(D.piece(spec, p))
        jt.setdefault('notches', []).append({'id': mid, 'u': tidy(jt, mu), 'kind': kind})
        out.setdefault((p, l), mid)
    return out


def move(spec, name, lid, nid, u, twins=True):
    """Put notch nid of line lid at fraction u (its mirror notches follow). Returns the pieces changed."""
    from . import draft as D
    it = D.internal(D.piece(spec, name), lid)
    u = tidy(it, u)
    why = refuse(it, u)
    if why:
        raise ValueError(why)
    mirrors = _mirror_notch(spec, name, lid, nid) if twins else []
    _find(it, nid)['u'] = u
    q = point(it, u)
    out = [name]
    for p, l, mid, _ in mirrors:
        if mid is None:
            continue
        jt = D.internal(D.piece(spec, p), l)
        M = next(M for pp, ll, M in _mirrors(spec, name, lid) if (pp, ll) == (p, l))
        mu, d = nearest_u(jt, np.asarray(M(np.asarray([q], float)), float).reshape(-1, 2)[0])
        if d <= MIRROR_MM and not refuse(jt, mu):
            _find(jt, mid)['u'] = tidy(jt, mu)
            out.append(p)
    return list(dict.fromkeys(out))


def remove(spec, name, lid, nid, twins=True):
    """Remove notch nid of line lid and its mirror notches. Returns the pieces changed."""
    from . import draft as D
    mirrors = _mirror_notch(spec, name, lid, nid) if twins else []
    out = [name]
    for p, l, i in [(name, lid, nid)] + [(p, l, m) for p, l, m, _ in mirrors if m]:
        jt = D.internal(D.piece(spec, p), l)
        jt['notches'] = [x for x in notches(jt) if x['id'] != i]
        if not jt['notches']:
            jt.pop('notches')
        out.append(p)
    return list(dict.fromkeys(out))


def all_ids(pc):
    """Every notch id of piece pc: the outline's and its lines'."""
    ids = {n['id'] for n in pc.get('notches') or []}
    for it in pc.get('internals') or []:
        ids.update(n['id'] for n in notches(it))
    return ids


def to_outline(spec, name, it):
    """The notches of internal line it of piece name (the line a cut followed, now an edge of both halves) as outline
    notches where their points lie on its outline (within MIRROR_MM). Returns how many."""
    from . import draft as D, spec as S
    pc = D.piece(spec, name)
    ol = S.Outline(pc)
    k = 0
    for n in notches(it):
        q = point(it, n['u'])
        eid, t = D.nearest_on_outline(pc, q)
        if float(np.linalg.norm(ol.at(ol.s_of(eid, t)) - q)) > MIRROR_MM:
            continue
        pc.setdefault('notches', []).append({'id': D._new_notch_id(pc), 'edge': eid, 't': round(float(t), 6),
                                             'kind': n.get('kind', 'slit')})
        k += 1
    return k
