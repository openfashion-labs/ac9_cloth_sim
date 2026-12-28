# SPDX-License-Identifier: GPL-3.0-or-later
"""Arrays (0.8.0): a clone group (core/clones.py) with a rule that lays its members out in a row and rows of
rows. The members are ordinary pieces, one shape through the clones' sync; the group keeps

    'array': {'count': [N, M], 'step': [[dx, dy], [ex, ey]], 'cells': [[name, i, j], ...]}

where a member of cell (i, j) lies at  the reference member + (i - i0) * step[0] + (j - j0) * step[1], the reference
being the remaining member of the lowest cell. Positions, turns and the lines of a foundation are not kept: they are
read from the pieces when needed.

A member whose edge is sewn to an internal line of another piece (its foundation) gets a line of its own on that
piece, as far along as the member is from the reference, turned as the sewn edge is turned onto the line, and the
same seam to it. Design: experiments/v080_item_2026-12-17/DESIGN_stage5_array.md (Fable 2026-12-19)."""
import copy

import numpy as np

from . import clones as CL
from ._i18n import rpt

KEY = 'array'


def group(spec, name):
    """The array name is a member of (its clone group, with 'array'), or None."""
    g = CL.group_of(spec, name)
    return g if g is not None and g.get(KEY) else None


def cell(g, name):
    return next(((c[1], c[2]) for c in g[KEY]['cells'] if c[0] == name), None)


def tidy(g, members):
    """Cells of pieces no longer in the group go; the rule goes with the last cell."""
    a = g.get(KEY)
    if a is None:
        return
    a['cells'] = [c for c in a['cells'] if c[0] in members]
    if not a['cells']:
        g.pop(KEY)


def _offset(step, i, j):
    s = np.asarray(step, float).reshape(2, 2)
    return i * s[0] + j * s[1]


def _reference(g):
    return min(g[KEY]['cells'], key=lambda c: (c[2], c[1]))


def _inside(pc, P):
    """Every point of P inside piece pc's outline (even-odd rule on its edges' points)."""
    poly = np.vstack([np.asarray(e['pts'], float).reshape(-1, 2) for e in pc['edges']])
    x, y = poly[:, 0], poly[:, 1]
    xn, yn = np.roll(x, -1), np.roll(y, -1)
    for px, py in np.asarray(P, float).reshape(-1, 2):
        cross = ((y > py) != (yn > py)) & (px < (xn - x) * (py - y) / np.where(yn == y, 1e-12, yn - y) + x)
        if not np.count_nonzero(cross) % 2:
            return False
    return True


def foundations(spec, name):
    """[(seam, member side key, piece B, line id)]: name's edges sewn to an internal line of another piece."""
    out = []
    for sm in spec.get('seams') or []:
        for k, o in (('a', 'b'), ('b', 'a')):
            mine, other = sm.get(k) or {}, sm.get(o) or {}
            if (mine.get('piece') == name and 'line' not in mine and isinstance(other, dict)
                    and other.get('line') and other.get('piece') not in (None, name)):
                out.append((sm, k, other['piece'], other['line']))
    return out


def lines_of(spec, name):
    """{(B, line id): [(seam, member side key)]}: the foundation lines of piece name, each with its seams."""
    out = {}
    for sm, k, B, lid in foundations(spec, name):
        out.setdefault((B, lid), []).append((sm, k))
    return out


def _edge_point(pc, eid, t):
    """The point at fraction t of edge eid's length."""
    P = np.asarray(next(e['pts'] for e in pc['edges'] if e['id'] == eid), float).reshape(-1, 2)
    d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    return np.array([np.interp(float(t) * d[-1], d, P[:, 0]), np.interp(float(t) * d[-1], d, P[:, 1])])


def _pairs(spec, name, B, lid, seams):
    """(member points, line points): each seam's two ends on the member's edge and on the line."""
    from . import draft as D, line_notch as LN
    pc, it = D.piece(spec, name), D.internal(D.piece(spec, B), lid)
    A, L = [], []
    for sm, k in seams:
        mine, other = sm[k], sm['a' if k == 'b' else 'b']
        for key in ('from', 'to'):
            A.append(_edge_point(pc, mine[key][0], mine[key][1]))
            L.append(LN.point(it, other[key]))
    return np.asarray(A, float), np.asarray(L, float)


def _fit(spec, name, B, lid, seams):
    """(R, member centroid, line centroid): the turn taking the member's sewn stretches onto the line (one per line,
    from every seam's two ends: clones.fit). A line that fits only mirrored is refused."""
    A, L = _pairs(spec, name, B, lid, seams)
    R, _t, res = CL.fit(A, L)
    if len(A) >= 3 and res > 1.0:
        Rm, _tm, rm = CL.fit(A * [-1.0, 1.0], L)
        if rm < 0.5 * res:
            raise ValueError(rpt("{0}: it is sewn to {1} mirrored: an array cannot follow it", name, B))
    return R, A.mean(0), L.mean(0)


def _turned(R):
    return abs(float(np.arctan2(R[1, 0], R[0, 0]))) > 1e-3     # above the noise of a piece turned and back


def _shift(d):
    d = np.asarray(d, float)

    def f(P):
        return np.asarray(P, float).reshape(-1, 2) + d
    return f


def _move_line(spec, B, lid, d):
    """Move internal line lid of B by d, its curve (nodes, handles, spans) with it (draft.xform_internal)."""
    from . import draft as D
    D.xform_internal(D.internal(D.piece(spec, B), lid), _shift(d))


def _seam_id(spec):
    used = {sm['id'] for sm in spec.get('seams', [])}
    return next(f"U{k}" for k in range(1, 10 ** 6) if f"U{k}" not in used)


def _found(spec, ref, member, d, made_lines):
    """member (at d from ref) gets each of ref's foundation lines once, moved by the turned d, and all its seams to
    that line."""
    from . import draft as D, internal_sync as IS
    group_id = CL.group_of(spec, ref)['id']
    for (B, lid), seams in lines_of(spec, ref).items():
        if CL.group_of(spec, B) is not None and CL.group_of(spec, B) is CL.group_of(spec, ref):
            raise ValueError(rpt("{0}: it is sewn to {1}, a clone of the same group", ref, B))
        R, _a, _l = _fit(spec, ref, B, lid, seams)
        it = D.internal(D.piece(spec, B), lid)
        v = R @ np.asarray(d, float)
        P = np.asarray(it['pts'], float).reshape(-1, 2) + v
        if not _inside(D.piece(spec, B), P):
            raise ValueError(rpt("{0}: its line on {1} would leave {1}", member, B))
        peer = IS.partner(spec, B)
        destinations = [D.piece(spec, name) for name in (B, peer) if name is not None]
        starts = [len(pc.get('internals', [])) for pc in destinations]
        new = D.add_internal(spec, B, P.tolist(), kind=it.get('kind', 'line'), closed=bool(it.get('closed')),
                             mirror=True)
        if it.get('ctrl'):                          # a curve stays a curve: the line itself, moved
            mine = D.internal(D.piece(spec, B), new)
            cp = D.xform_internal(copy.deepcopy(it), _shift(v))
            cp['id'] = new
            for k in ('mirror_id',):
                if k in mine:
                    cp[k] = mine[k]
                else:
                    cp.pop(k, None)
            mine.clear()
            mine.update(cp)
        marker = f"{group_id}:{B}:{new}:{_seam_id(spec)}"
        for pc, start in zip(destinations, starts):
            for line in pc['internals'][start:]:
                line['array_foundation'] = marker
        for sm, k in seams:
            s2 = copy.deepcopy(sm)
            s2['id'] = _seam_id(spec)
            s2[k]['piece'] = member
            s2['a' if k == 'b' else 'b']['line'] = new
            s2['source'] = 'user'
            s2['array_foundation'] = marker
            spec['seams'].append(s2)
        made_lines.append((B, new))


def _make_cell(spec, g, ref, i0, j0, i, j, made_lines, found=True):
    from . import draft as D
    m, _ids = D.duplicate_group(spec, [ref])
    m = m[ref]
    g['members'].append(m)
    d = _offset(g[KEY]['step'], i - i0, j - j0)
    c = D.piece_center(D.piece(spec, ref)) + d - D.piece_center(D.piece(spec, m))
    D.transform_piece(spec, m, shift=tuple(c))
    if found:
        _found(spec, ref, m, d, made_lines)
    g[KEY]['cells'].append([m, i, j])
    return m


def can_make(spec, name):
    """Why piece name cannot be made an array ('' when it can)."""
    if CL.pair_piece(spec, name):
        return rpt("{0}: a piece of a left / right pair cannot be cloned", name)
    if CL.group_of(spec, name) is not None:
        return rpt("{0}: a clone cannot be made an array: Unlink Clone first", name)
    return ''


def make(spec, name, count=(2, 1), step=((100.0, 0.0), (0.0, 100.0)), found=True):
    """Make piece name an array of count[0] x count[1] (the piece itself cell (0, 0)). Returns ([pieces made],
    [(piece, line) made on foundations])."""
    why = can_make(spec, name)
    if why:
        raise ValueError(why)
    N, M = int(count[0]), int(count[1])
    if N < 1 or M < 1 or N * M < 2:
        raise ValueError(rpt("An array needs 2 pieces or more"))
    g = {'id': CL._new_id(spec), 'members': [name],
         KEY: {'count': [N, M], 'step': np.asarray(step, float).round(4).tolist(), 'cells': [[name, 0, 0]]}}
    spec.setdefault(CL.KEY, []).append(g)
    made, lines = [], []
    for j in range(M):
        for i in range(N):
            if (i, j) != (0, 0):
                made.append(_make_cell(spec, g, name, 0, 0, i, j, lines, found))
    return made, lines


def settle(spec, name, step):
    """After the Array command placed its second piece by hand: the rule takes that step, and the members are sewn
    to their foundations (make(found=False) left them). Returns [(piece, line) made]."""
    g = group(spec, name)
    g[KEY]['step'] = np.asarray(step, float).round(4).tolist()
    ref, i0, j0 = _reference(g)
    lines = []
    for m, i, j in g[KEY]['cells']:
        if m != ref:
            _found(spec, ref, m, _offset(g[KEY]['step'], i - i0, j - j0), lines)
    return lines


def births(spec, name, made, lines):
    """({member: born record}, [members left unplaced]) for the members sewn to a foundation line: born on their own
    line (the centroid of the sewn ends onto the line's). One turned against its line is not guessed: no record, it
    is not placed (born records hold a move or a mirror only). A member with no foundation gets none either."""
    from .born import shift_map
    out, turned = {}, []
    for m in made:
        for (B, lid), seams in lines_of(spec, m).items():
            if (B, lid) not in lines:
                continue
            R, a, l = _fit(spec, m, B, lid, seams)
            if _turned(R):
                turned.append(m)
            else:
                out[m] = {'from': B, 'map': shift_map(a, l)}
            break
    return out, turned


def set_count(spec, name, N, M):
    """Change the count: cells beyond it are deleted as Delete does (with their foundation lines when nothing else
    holds them); cells beyond the old count are made. Members moved by hand stay. Returns (made, deleted)."""
    from . import draft as D, refs as RF
    g = group(spec, name)
    if g is None:
        raise ValueError(rpt("{0} is not in an array", name))
    N, M = int(N), int(M)
    if N < 1 or M < 1:
        raise ValueError(rpt("An array needs 2 pieces or more"))
    a = g[KEY]
    N0, M0 = a['count']
    ref, i0, j0 = _surviving_reference(a, name, N, M)
    gone = [c[0] for c in a['cells'] if c[1] >= N or c[2] >= M]
    made, lines = [], []
    for j in range(M):
        for i in range(N):
            if i >= N0 or j >= M0:
                made.append(_make_cell(spec, g, ref, i0, j0, i, j, lines))
    a['count'] = [N, M]
    for m in gone:
        held = {}
        for B, lid in _generated_lines(spec, m, g['id']):
            marker = D.internal(D.piece(spec, B), lid)['array_foundation']
            targets = [(B, lid)] + [(p, l) for p, l, _ in D.mirror_lines(spec, B, lid)]
            for p, l in targets:
                if D.internal(D.piece(spec, p), l).get('array_foundation') == marker:
                    held[p, l] = marker
        D.delete_piece(spec, m)
        for (B, lid), marker in held.items():
            if (any(p['name'] == B for p in spec['pieces'])
                    and D.internal(D.piece(spec, B), lid).get('array_foundation') == marker
                    and next(iter(RF.line_sides(spec, B, lid)), None) is None
                    and not any(f.get('piece') == B and f.get('line') == lid for f in spec.get('folds') or [])):
                D.delete_internal(spec, B, lid, mirror=False)
    return made, gone


def _generated_lines(spec, member, group_id):
    """Foundation lines made for this array. Older files cannot prove ownership."""
    from . import draft as D
    generated = {}
    for (piece, line), seams in lines_of(spec, member).items():
        marker = D.internal(D.piece(spec, piece), line).get('array_foundation', '')
        if marker.startswith(group_id + ':') and all(seam.get('array_foundation') == marker for seam, _ in seams):
            generated[piece, line] = seams
    return generated


def _surviving_reference(array, name, count, rows):
    cells = [cell for cell in array['cells'] if cell[1] < count and cell[2] < rows]
    if not cells:
        raise ValueError(rpt("{0}: the array would have no piece left", name))
    return _reference({KEY: {'cells': cells}})


def resize(spec, name, count, rows, step):
    """Plan the final array on a copy, keeping the same starting point when a selected member is removed."""
    from . import spec as S
    result = S.loads(S.dumps(spec))
    group_before = group(result, name)
    if group_before is None:
        raise ValueError(rpt("{0} is not in an array", name))
    array = group_before[KEY]
    reference = _surviving_reference(array, name, count, rows)
    spacing = np.asarray(step, float).round(4)
    old_spacing = array['step']
    moved = ((count > 1 and not np.array_equal(spacing[0], old_spacing[0]))
             or (rows > 1 and not np.array_equal(spacing[1], old_spacing[1])))
    if rows > array['count'][1] and not spacing[1].any():
        raise ValueError(rpt("Set a row spacing to keep the new rows from overlapping"))
    array['step'] = spacing.tolist()
    made, gone = set_count(result, name, count, rows)
    if moved and group(result, reference[0]) is not None:
        set_step(result, reference[0], spacing, reference=reference)
    return result, made, gone, reference[0]


def set_step(spec, name, step, *, reference=None):
    """Lay every member at its cell again by the new step (from the reference member), and its foundation lines at
    the reference's lines plus the turned offset (where they belong, not by how far the member moved). Returns the
    pieces moved or changed."""
    from . import draft as D
    g = group(spec, name)
    if g is None:
        raise ValueError(rpt("{0} is not in an array", name))
    a = g[KEY]
    a['step'] = np.asarray(step, float).round(4).tolist()
    ref, i0, j0 = reference if reference is not None else _reference(g)
    c0 = D.piece_center(D.piece(spec, ref))
    rl = {tuple(sorted(sm[k]['from'][0] for sm, k in seams)): (B, lid, seams)
          for (B, lid), seams in lines_of(spec, ref).items()}
    moved = []
    for m, i, j in a['cells']:
        if m == ref:
            continue
        off = _offset(a['step'], i - i0, j - j0)
        for (B, lid), seams in _generated_lines(spec, m, g['id']).items():
            r = rl.get(tuple(sorted(sm[k]['from'][0] for sm, k in seams)))
            if r is None or r[0] != B:
                continue
            R, _a, _l = _fit(spec, ref, r[0], r[1], r[2])
            want = np.asarray(D.internal(D.piece(spec, B), r[1])['pts'], float).reshape(-1, 2)[0] + R @ off
            now = np.asarray(D.internal(D.piece(spec, B), lid)['pts'], float).reshape(-1, 2)[0]
            if np.linalg.norm(want - now) > 1e-6:
                _move_line(spec, B, lid, want - now)
                if not _inside(D.piece(spec, B), D.internal(D.piece(spec, B), lid)['pts']):
                    raise ValueError(rpt("{0}: its line on {1} would leave {1}", m, B))
                moved.append(B)
        d = c0 + off - D.piece_center(D.piece(spec, m))
        if np.linalg.norm(d) > 1e-6:
            D.transform_piece(spec, m, shift=tuple(d))
            moved.append(m)
    return list(dict.fromkeys(moved))
