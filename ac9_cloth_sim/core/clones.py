# SPDX-License-Identifier: GPL-3.0-or-later
"""Clones (0.8.0): pieces of one shape edited together, without the left / right of a pair.

spec['clones'] = [{'id': 'K1', 'members': [piece name, ...]}]: each row a group of two or more pieces of the same shape
(the same outline, internal lines and notches, with the same ids), each laid where it is (moved and turned, never
mirrored). A member is an ordinary piece; the row only says which pieces share their shape. Nothing else is stored:
which member was edited is found against the pattern before the edit, and the turn and move from one member to
another from their shapes then (saved numbers are rounded, a stored transform would drift).

sync(spec, before): after an edit, the member whose shape changed gives its shape to the others (each kept where it
lies). The points held on an outline from outside (seam ends, elastic, held lines, pattern measures) of every member
are re-stated by the edit itself: draft.point_refs and outline_sides list a member's siblings' too, so the rule the edit
applies to its own piece applies to theirs (Fable 12/19, a'). An edit that cannot carry the siblings (a dart, a slash,
an extension) refuses on a member (refuse()); Unlink Clone first.

One shape is what the person draws (DRAWN: outline, internal lines, notches). The aids of editing (AIDS: Symmetric Edit
and its center line) are passed on with it and never decide whether two members are one shape: a center line's stored
point taken for a difference broke groups apart (2026-12-25). An edit never ends a link by itself: members found to
have different shapes refuse the edit and the person chooses (Unlink Clone). A member leaves its group when it is
unlinked, deleted, cut, or moved to another AC9 item.
"""
import copy

import numpy as np

from ._i18n import rpt

KEY = 'clones'
DRAWN = ('edges', 'internals', 'notches')         # what makes the members one shape
AIDS = ('mirror_edit', 'mirror_axis')             # passed on with the shape
SHAPE = DRAWN + AIDS                              # what the members share
POINTS = ('pts', 'ctrl')          # the keys holding layout points (mm) in edges and internal lines
SKIP = ('mirror_id',)             # an internal line's mirror pair identity is each piece's own (internal_sync.KEY)
AXIS_DEG = 0.01                   # two center lines within RIGID_MM and this angle are one line
RIGID_MM = 1e-3                   # a member whose points fit its old ones turned and moved within this was only moved


def groups(spec):
    return spec.get(KEY) or []


def group_of(spec, name):
    return next((g for g in groups(spec) if name in g['members']), None)


def siblings(spec, name):
    g = group_of(spec, name)
    return [n for n in g['members'] if n != name] if g else []


def _new_id(spec):
    taken = {g['id'] for g in groups(spec)}
    return next(f"K{k}" for k in range(1, 10 ** 6) if f"K{k}" not in taken)


def link(spec, a, b):
    """Put piece b in a's group (made when a has none)."""
    g = group_of(spec, a)
    if g is None:
        g = {'id': _new_id(spec), 'members': [a]}
        spec.setdefault(KEY, []).append(g)
    if b not in g['members']:
        g['members'].append(b)
    return g['id']


def unlink(spec, name):
    """Take piece name out of its group (its shape stays); a group left with one member goes."""
    g = group_of(spec, name)
    if g is None:
        return False
    g['members'] = [n for n in g['members'] if n != name]
    _tidy(spec)
    return True


def _tidy(spec):
    if KEY in spec:
        for g in spec[KEY]:                         # an array's cells (core/arrays.py) follow its members
            a = g.get('array')
            if a is not None:
                a['cells'] = [c for c in a['cells'] if c[0] in g['members']]
                if not a['cells']:
                    g.pop('array')
        spec[KEY] = [g for g in spec[KEY] if len(g['members']) >= 2]
        if not spec[KEY]:
            spec.pop(KEY)


def refuse(spec, names, what):
    """Why an edit `what` (said for the screen) cannot be done on these pieces, or None: one of them is a clone."""
    for n in [names] if isinstance(names, str) else names:
        if group_of(spec, n):
            return rpt("{0} cannot be done on a clone: Unlink Clone first", what)
    return None


def pair_piece(spec, name):
    """True when piece name is one of a left / right pair (a pair and a clone at once: 0.8.0 does not do it -- the
    clone's new shape would not reach the mirror image, Fable 12/19)."""
    from . import spec as S
    return any(name in p for p in S.pair_relations(spec, any_state=True))


def clone(spec, names):
    """A clone of each piece of `names` (one group per piece, the copies laid right of every piece as Duplicate lays
    them, with what is held inside the piece: draft.duplicate_group). Returns ({piece: its clone}, seam ids made)."""
    from . import draft as D
    bad = [n for n in names if pair_piece(spec, n)]
    if bad:
        raise ValueError(rpt("{0}: a piece of a left / right pair cannot be cloned", ", ".join(bad)))
    made, seams = {}, []
    for n in names:
        m, ids = D.duplicate_group(spec, [n])
        made[n] = m[n]
        seams += ids
        link(spec, n, m[n])
    return made, seams


# ---------------------------------------------------------------- shapes

def _walk_points(x, fn):
    """x with every layout point under POINTS replaced by fn(point) (a copy)."""
    if isinstance(x, dict):
        return {k: (_map_pts(v, fn) if k in POINTS else _walk_points(v, fn)) for k, v in x.items() if k not in SKIP}
    if isinstance(x, list):
        return [_walk_points(v, fn) for v in x]
    return x


def _map_pts(v, fn):
    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(c, (int, float)) for c in v):
        return fn(v)
    if isinstance(v, (list, tuple)):
        return [_map_pts(w, fn) for w in v]
    return v


def shape(pc, keys=SHAPE):
    return {k: copy.deepcopy(pc[k]) for k in keys if k in pc}


def _frame(pc):
    """(the drawn shape with its points taken out -- its structure and ids --, the points (n, 2))."""
    P = []

    def take(q):
        P.append([float(q[0]), float(q[1])])
        return None
    return _walk_points({k: pc[k] for k in DRAWN if k in pc}, take), np.asarray(P, float).reshape(-1, 2)


def _axis(pc):
    """The center line of a piece as (a point of it, its angle in deg), or None. The stored point slides along the line
    whenever it is worked out again (draft.symmetric_edit) and may not be stored yet: while the piece is symmetric, the
    line is the one through its centroid."""
    ax = pc.get('mirror_axis')
    if not ax and not pc.get('mirror_edit'):
        return None
    from . import draft as D
    if pc.get('mirror_edit'):
        c = D.outline_centroid(pc)
        if not ax or D.self_mirror_map(pc, c) is not None:
            return c, D.axis_angle(pc)
    return np.asarray(ax[:2], float), float(ax[2])


def same_aids(pa, pb, R, t):
    """Whether pb is edited symmetrically as pa is, about pa's center line taken there by (R, t)."""
    if bool(pa.get('mirror_edit')) != bool(pb.get('mirror_edit')):
        return False
    a, b = _axis(pa), _axis(pb)
    if a is None or b is None:
        return True                               # switched off and never kept on one of them: nothing to pass on
    turn = a[1] + float(np.degrees(np.arctan2(R[1, 0], R[0, 0])))
    d = b[0] - (a[0] @ R.T + t)
    w = np.radians(b[1])
    return abs((b[1] - turn + 90.0) % 180.0 - 90.0) <= AXIS_DEG and \
        abs(float(d @ np.array([np.cos(w), np.sin(w)]))) <= RIGID_MM


def fit(A, B):
    """(R, t, residual mm): B ~ A @ R.T + t, a turn and a move (no mirror), least squares."""
    if len(A) == 0:
        return np.eye(2), np.zeros(2), 0.0
    ca, cb = A.mean(0), B.mean(0)
    H = (A - ca).T @ (B - cb)
    U, _s, Vt = np.linalg.svd(H)
    R = Vt.T @ U.T
    if np.linalg.det(R) < 0:
        Vt[-1] *= -1
        R = Vt.T @ U.T
    t = cb - ca @ R.T
    res = float(np.linalg.norm(A @ R.T + t - B, axis=1).max())
    return R, t, res


def same_shape(pa, pb, tol=RIGID_MM, memo=None):
    """(R, t) taking piece pa's shape onto pb's when they are one shape (what is drawn: same ids, points turned and
    moved within tol), else None. memo: a dict kept by a caller comparing many pieces that do not change meanwhile."""
    memo = {} if memo is None else memo
    for p in (pa, pb):
        if id(p) not in memo:
            memo[id(p)] = _frame(p)
    (fa, A), (fb, B) = memo[id(pa)], memo[id(pb)]
    if fa != fb or A.shape != B.shape:
        return None
    R, t, res = fit(A, B)
    return (R, t) if res <= tol else None


def put_shape(src, dst, R, t):
    """dst takes src's shape, turned by R and moved by t (its own mirror line identities kept)."""
    def mv(q):
        p = np.asarray(q, float) @ R.T + t
        return [round(float(p[0]), 4), round(float(p[1]), 4)]
    own = {it['id']: {k: it[k] for k in SKIP if k in it} for it in dst.get('internals') or []}
    sh = shape(src)
    for k in SHAPE:
        if k != 'mirror_axis' or k in sh or sh.get('mirror_edit'):      # else dst's own slant, for the switch later
            dst.pop(k, None)
    if sh.get('mirror_edit') and not sh.get('mirror_axis'):
        # not kept yet (no drag of src so far): upright through its centroid. Left out, a turned dst lost its slant
        from . import draft as D
        sh['mirror_axis'] = [*map(float, D.outline_centroid(src)), 0.0]
    for k, v in sh.items():
        if k == 'mirror_axis':
            q = mv(v[:2])
            dst[k] = q + [round(float(v[2]) + float(np.degrees(np.arctan2(R[1, 0], R[0, 0]))), 6)]
        else:
            dst[k] = _walk_points(v, mv) if k in ('edges', 'internals') else copy.deepcopy(v)
    for it in dst.get('internals') or []:
        it.update(own.get(it['id'], {}))


# ---------------------------------------------------------------- after an edit

def apart(spec):
    """[(member, the group's first member)] of members that are not the first one's shape (an older version edited one
    of them). Read only: an edit of such a group is refused (sync), the person unlinks."""
    pcs, memo, out = {p['name']: p for p in spec['pieces']}, {}, []
    for g in groups(spec):
        mem = [n for n in g['members'] if n in pcs]
        out += [(n, mem[0]) for n in mem[1:] if same_shape(pcs[mem[0]], pcs[n], memo=memo) is None]
    return out


class Refused(ValueError):
    """An edit the clones cannot follow (draft_tool.commit refuses it: nothing is written)."""


def _line_pts(it):
    P = [q for e in (it.get('pts') or [], it.get('ctrl') or []) for q in e]
    return np.asarray(P, float).reshape(-1, 2)


def _held_lines(spec, name):
    """Internal lines of piece name that something outside its shape holds by a fraction of the line's length
    (a seam, elastic or held line along it, a fold on it)."""
    from . import refs as RF
    pc = next((p for p in spec['pieces'] if p['name'] == name), None)
    out = set()
    for it in (pc or {}).get('internals') or []:
        if next(iter(RF.line_sides(spec, name, it['id'])), None) is not None:
            out.add(it['id'])
    out |= {f.get('line') for f in spec.get('folds') or [] if f.get('piece') == name and f.get('line')}
    return out


def _refuse_lines(spec, src_old, src_new, others):
    """A clone whose internal line is held (seam, elastic, held line, fold): the edited member may not reshape or
    remove that line (the hold is a share of the line's length: the clone's would slide)."""
    new = {it['id']: it for it in src_new.get('internals') or []}
    for it in src_old.get('internals') or []:
        held = [n for n in others if it['id'] in _held_lines(spec, n)]
        if not held:
            continue
        nw = new.get(it['id'])
        A, B = _line_pts(it), (_line_pts(nw) if nw is not None else None)
        if B is None or A.shape != B.shape or fit(A, B)[2] > RIGID_MM:
            raise Refused(rpt("{0}: line {1} of clone {2} has a seam or a fold on it: Unlink Clone first", src_new['name'], it['id'], ", ".join(held)))


def sync(spec, before, strict=False):
    """After an edit: in each group, the member the edit changed gives its shape to the others. strict
    (draft_tool.commit, before anything is written): refuse (Refused) an edit of two members of one group (each edit
    re-states the other's seam ends: they would move twice), the reshaping of an internal line a clone holds a seam on,
    and an edit of a group whose members had different shapes already. Not strict (store.write, the last net): such a
    group is left as it is and said. No link is ended here for a difference of shape. Returns (names changed, [lines
    said for the screen])."""
    if not groups(spec):
        return [], []
    pcs = {p['name']: p for p in spec['pieces']}
    old = {p['name']: p for p in (before or {}).get('pieces') or []}
    said = _leave_items(spec, pcs, old)
    plan, memo = [], {}
    for g in groups(spec):
        mem = [n for n in g['members'] if n in pcs]
        drawn, aids = [], []
        for n in mem:
            if n not in old or old[n] is pcs[n]:
                continue
            rt = same_shape(old[n], pcs[n], memo=memo)
            if rt is None:
                drawn.append(n)
            elif not same_aids(old[n], pcs[n], *rt):
                aids.append(n)
        if len(mem) < 2 or not (drawn or aids):
            continue
        if strict and len(drawn) > 1:
            raise Refused(rpt("{0} are clones of one another: edit one of them, the others follow",
                              ", ".join(drawn)))
        src = (drawn or aids)[0]
        rest = []
        for n in mem:
            if n != src:
                rt = same_shape(pcs[src], pcs[n], memo=memo)
                if rt is None or not same_aids(pcs[src], pcs[n], *rt):
                    rest.append(n)
        if not rest:
            continue
        if len(drawn) > 1:
            said.append(rpt("{0} were edited together: the clones take {1}'s shape", ", ".join(drawn), src))
        if strict and drawn:
            _refuse_lines(spec, old[src], pcs[src], [n for n in mem if n != src])
        lost = []
        for n in rest:
            rt = same_shape(old[src], old[n], memo=memo) if n in old else None
            if rt is None:
                lost.append(n)
            else:
                plan.append((src, n, rt))
        if lost:
            line = rpt("{0} and its clone {1} have different shapes: Unlink Clone first", src, ", ".join(lost))
            if strict:
                raise Refused(line)
            said.append(line)
    changed = []
    idx = {p['name']: i for i, p in enumerate(spec['pieces'])}
    for src, n, rt in plan:
        # its own copy first: an edit copies only the pieces it edits, and this one is still shared with the spec
        # before the edit (the undo state, the cache): writing into it would change "before" too
        mine = copy.deepcopy(pcs[n])
        spec['pieces'] = list(spec['pieces'])
        spec['pieces'][idx[n]] = mine
        pcs[n] = mine
        put_shape(pcs[src], mine, *rt)
        changed.append(n)
    for g in groups(spec):                          # deleted pieces
        g['members'] = [n for n in g['members'] if n in pcs]
    _tidy(spec)
    return changed, said


def _leave_items(spec, pcs, old):
    """Members moved to another AC9 item leave their group before any shape is passed on (a clone stays in its
    item, DECISIONS D-1)."""
    out = []
    for g in groups(spec):
        keep = [n for n in g['members'] if n in pcs]
        if not keep:
            continue
        # the group stays with the members that were not moved, whichever of them is listed first; every one given an
        # item now (a drawn pattern's first split): with the item most of them are in
        now = [pcs[n].get('garment') for n in keep]
        still = [n for n in keep if n in old and old[n].get('garment') == pcs[n].get('garment')]
        home = pcs[still[0]].get('garment') if still else max(now, key=now.count)
        gone = [n for n in keep if pcs[n].get('garment') != home]
        if gone:
            g['members'] = [n for n in g['members'] if n not in gone]
            out.append(rpt("{0}: no longer a clone (not in the same AC9 Item as the others)", ", ".join(gone)))
    _tidy(spec)
    return out


def frames(spec, name):
    """[(sibling, R, t)]: how piece name's shape maps onto each of its clones now (taken before an edit)."""
    pcs = {p['name']: p for p in spec['pieces']}
    out = []
    for n in siblings(spec, name):
        rt = same_shape(pcs[name], pcs[n]) if n in pcs else None
        if rt is not None:
            out.append((n,) + tuple(rt))
    return out


def conjugate(f, R, t):
    """The map f of the edited piece, as its clone takes it (the clone = R x + t of the piece)."""
    def g(P):
        P = np.asarray(P, float).reshape(-1, 2)
        return np.asarray(f((P - t) @ R), float).reshape(-1, 2) @ R.T + t
    return g
