# SPDX-License-Identifier: GPL-3.0-or-later
"""Who refers to whom inside a spec, in one list (no bpy).

Many parts of a spec point at a piece by its name: a seam's two sides, a fold, elastic, a held line, a zipper, a
button and its hole, a tack, a pattern measurement, a placement (keyed by the name), a pair, a closure. An operation
that renames pieces, copies a group of pieces or takes a group out of one spec and into another goes through this
module, so no kind of reference is left behind (the old Duplicate copied seams and folds only).

    piece_slots(spec)            every place that holds a piece name, as Slot(kind, get, put)
    rename_pieces(spec, mapping) rename pieces everywhere ({old: new})
    owners(kind, entry)          the pieces an entry of spec[kind] refers to
    extract(spec, names)         a fragment: the pieces and every entry whose pieces are all among them
    insert(spec, frag, ...)      add a fragment: names and ids made unique, the layout moved by (dx, dy)
    line_sides(spec, name, lid)  the stretches held on internal line lid as fractions of the line's length

Not in the list: Blender objects (the dressed garment's piece names, the pattern view, the placed shapes, the
selection) and the pin paint (a Text property keyed by piece name). Those are made again from the spec or keyed by
pieces that exist already; nothing here renames a piece that is already in a scene.

tests/test_refs.py (Guard) walks every value of a sample spec and fails when a piece name sits somewhere this list does not
know: a new feature that names a piece must add itself here.
"""
import copy
from collections import namedtuple

Slot = namedtuple('Slot', 'kind get put')

# spec keys whose entries refer to pieces, in the order they are copied
ENTRY_KINDS = ('seams', 'folds', 'elastic', 'attach', 'zippers', 'buttons', 'tacks', 'measure', 'pairs', 'closures')


def _key_slot(kind, d, k):
    """A slot for d[k]: a dict's key or a list's index (a pair's or a closure's two names)."""
    def get():
        return d[k] if isinstance(d, list) else d.get(k)

    def put(v):
        d[k] = v
    return Slot(kind, get, put)


def piece_slots(spec):
    """Every place in spec that holds a piece's name (pieces[].name and placement's keys aside: rename_pieces
    handles those), as [Slot(kind, get, put)]."""
    out = []
    for sm in spec.get('seams') or []:
        for k in ('a', 'b'):
            if isinstance(sm.get(k), dict):
                out.append(_key_slot('seams', sm[k], 'piece'))
    for f in spec.get('folds') or []:
        for k in ('piece', 'turn'):
            if f.get(k) is not None:
                out.append(_key_slot('folds', f, k))
    for kind in ('pairs', 'closures'):
        for row in spec.get(kind) or []:
            for i in range(len(row)):
                out.append(_key_slot(kind, row, i))
    for pc in spec.get('pieces') or []:
        if pc.get('closes_onto') is not None:
            out.append(_key_slot('closes_onto', pc, 'closes_onto'))
    for el in spec.get('elastic') or []:
        out.append(_key_slot('elastic', el, 'piece'))
        if isinstance(el.get('side'), dict) and 'piece' in el['side']:
            out.append(_key_slot('elastic', el['side'], 'piece'))
    for m in (spec.get('measure') or {}).get('pattern') or []:
        for k in ('a', 'b'):
            if isinstance(m.get(k), dict) and 'piece' in m[k]:
                out.append(_key_slot('measure', m[k], 'piece'))
    for at in spec.get('attach') or []:
        if isinstance(at.get('side'), dict) and 'piece' in at['side']:
            out.append(_key_slot('attach', at['side'], 'piece'))
    for t in spec.get('tacks') or []:
        for k in ('a', 'b'):
            if t.get(k) is not None:
                out.append(_key_slot('tacks', t, k))
    for z in spec.get('zippers') or []:
        for k in ('a', 'b'):
            if isinstance(z.get(k), dict):
                out.append(_key_slot('zippers', z[k], 'piece'))
    for b in spec.get('buttons') or []:
        out.append(_key_slot('buttons', b, 'piece'))
        if isinstance(b.get('hole'), dict):
            out.append(_key_slot('buttons', b['hole'], 'piece'))
    for g in spec.get('clones') or []:               # 0.8.0 (core/clones.py): not copied by extract, a copy is
        for i in range(len(g['members'])):           # no clone of anything
            out.append(_key_slot('clones', g['members'], i))
        for c in (g.get('array') or {}).get('cells') or []:     # an array's cells (core/arrays.py)
            out.append(_key_slot('clones', c, 0))
    for p in (spec.get('placement') or {}).values():
        born = p.get('born') if isinstance(p, dict) else None
        if isinstance(born, dict) and born.get('from') is not None:
            out.append(_key_slot('placement', born, 'from'))
    return out


def rename_pieces(spec, mapping):
    """Rename pieces everywhere: {old name: new name}. Names not in mapping are left alone."""
    if not mapping:
        return
    for pc in spec.get('pieces') or []:
        if pc['name'] in mapping:
            pc['name'] = mapping[pc['name']]
    for s in piece_slots(spec):
        v = s.get()
        if v in mapping:
            s.put(mapping[v])
    pl = spec.get('placement')
    if pl:
        spec['placement'] = {mapping.get(k, k): v for k, v in pl.items()}
    # a renamed piece still owns its material region (material_frame.region_path wants its own name first);
    # insert() does not do this: a copy is a new owner
    for pc in spec.get('pieces') or []:
        path = (pc.get('material_frame') or {}).get('regions') if isinstance(pc.get('material_frame'), dict) else None
        if isinstance(path, list) and path and isinstance(path[0], list) and path[0] and path[0][0] in mapping:
            path[0][0] = mapping[path[0][0]]


def owners(kind, entry):
    """The set of piece names entry (one of spec[kind], or of spec['measure']['pattern'] for 'measure') refers to.
    A fold on a seam names its turning piece only (the seam's own pieces come with the seam)."""
    if kind == 'seams':
        return {entry['a']['piece'], entry['b']['piece']}
    if kind == 'folds':
        return {entry[k] for k in ('piece', 'turn') if entry.get(k) is not None}
    if kind in ('pairs', 'closures'):
        return set(entry)
    if kind == 'elastic':
        s = {entry.get('piece')}
        if isinstance(entry.get('side'), dict) and 'piece' in entry['side']:
            s.add(entry['side']['piece'])
        return s - {None}
    if kind == 'attach':
        side = entry.get('side')
        return {side['piece']} if isinstance(side, dict) and 'piece' in side else set()
    if kind == 'tacks':
        return {entry[k] for k in ('a', 'b') if entry.get(k) is not None}
    if kind == 'zippers':
        return {entry[k]['piece'] for k in ('a', 'b')}
    if kind == 'buttons':
        return {entry['piece']}                     # the hole is optional: extract drops it when it lies outside
    if kind == 'measure':
        return {entry[k]['piece'] for k in ('a', 'b') if isinstance(entry.get(k), dict) and 'piece' in entry[k]}
    raise KeyError(kind)


def _entries(spec, kind):
    if kind == 'measure':
        return (spec.get('measure') or {}).get('pattern') or []
    return spec.get(kind) or []


def extract(spec, names, kinds=ENTRY_KINDS):
    """A fragment of spec: deep copies of the pieces `names` (in the spec's order) and of every entry of `kinds`
    whose pieces are all among them, as {'pieces': [...], kind: [...], 'dropped': {kind: n}}. A seam to a piece
    outside is not taken (counted in 'dropped'), nor a fold or held line on such a seam. A button whose hole lies
    outside comes without its hole and unfastened (as delete_piece leaves it). The spec is not changed."""
    keep = set(names)
    frag = {'pieces': [copy.deepcopy(p) for p in spec.get('pieces') or [] if p['name'] in keep], 'dropped': {}}
    taken_seams = set()
    for kind in kinds:
        rows = []
        for e in _entries(spec, kind):
            inside = owners(kind, e) <= keep and bool(owners(kind, e))
            if kind == 'folds' and 'seam' in e:
                # a fold on a seam may name no turning piece: then the seam alone decides
                inside = e['seam'] in taken_seams and owners(kind, e) <= keep
            if kind == 'attach' and 'seam' in e:
                inside = e['seam'] in taken_seams
            if inside:
                row = copy.deepcopy(e)
                if kind == 'buttons' and isinstance(row.get('hole'), dict) and row['hole'].get('piece') not in keep:
                    row['hole'], row['fastened'] = None, False
                    frag['dropped']['button_holes'] = frag['dropped'].get('button_holes', 0) + 1
                rows.append(row)
                if kind == 'seams':
                    taken_seams.add(e['id'])
            elif owners(kind, e) & keep or (kind == 'buttons' and (e.get('hole') or {}).get('piece') in keep) or (
                    kind in ('folds', 'attach') and e.get('seam') in
                                             {s['id'] for s in _entries(spec, 'seams')
                                              if owners('seams', s) & keep}):
                frag['dropped'][kind] = frag['dropped'].get(kind, 0) + 1
        frag[kind] = rows
    return frag


def _free(base, taken, suffix):
    v = base
    while v in taken:
        v += suffix
    taken.add(v)
    return v


def _move(frag, dx, dy):
    if not (dx or dy):
        return
    import numpy as np
    from . import draft as D

    def f(P):
        return D._r(np.asarray(P, float).reshape(-1, 2) + [dx, dy])
    for pc in frag['pieces']:
        for e in pc['edges']:
            e['pts'] = f(e['pts'])
            if e.get('ctrl'):
                e['ctrl'] = f(e['ctrl'])
        for it in pc.get('internals', []):
            D.xform_internal(it, f)
        if pc.get('mirror_axis'):
            pc['mirror_axis'] = f([pc['mirror_axis'][:2]])[0] + [pc['mirror_axis'][2]]
    for b in frag.get('buttons') or []:
        b['pt'] = f([b['pt']])[0]
        if isinstance(b.get('hole'), dict):
            b['hole']['pt'] = f([b['hole']['pt']])[0]
    for t in frag.get('tacks') or []:
        for k in ('pa', 'pb'):
            if t.get(k) is not None:
                t[k] = f([t[k]])[0]


def insert(spec, frag, dx=0.0, dy=0.0, seam_source=None):
    """Add fragment frag (from extract; it is used up) to spec: its pieces renamed apart from spec's (Blender's
    numbering, "Front.001", a label numbered the same way), every id it brings made apart from spec's (a seam
    "S3" -> "S3c"), its references renamed to match, its layout moved by (dx, dy). seam_source, when given, is the
    'source' the added seams take (a BOM seam's 'bom' record then goes: it no longer stands for a row of the file).
    Returns ({old piece name: new}, {old seam id: new})."""
    from . import draft as D
    _move(frag, dx, dy)
    names = {}
    for pc in frag['pieces']:
        new = D.unique_name(spec, pc['name'])
        lab = D.unique_label(spec, pc)
        if lab:
            pc['label'] = lab
        names[pc['name']] = new
        pc['name'] = new
        spec.setdefault('pieces', []).append(pc)
    sub = {k: frag.get(k) or [] for k in ENTRY_KINDS if k != 'measure'}
    sub['measure'] = {'pattern': frag.get('measure') or []}
    sub['pieces'] = []
    # the fragment's own references follow its renamed pieces (extract took only entries whose pieces are all in it)
    for s in piece_slots(sub):
        v = s.get()
        if v in names:
            s.put(names[v])
    for pc in frag['pieces']:                    # closes_onto: kept inside the fragment, dropped when it led outside
        if pc.get('closes_onto') in names:
            pc['closes_onto'] = names[pc['closes_onto']]
        else:
            pc.pop('closes_onto', None)
    seam_ids = {s['id'] for s in spec.get('seams') or []}
    seams = {}
    for sm in sub['seams']:
        old = sm['id']
        sm['id'] = _free(old + 'c', seam_ids, 'c') if old in seam_ids else _free(old, seam_ids, 'c')
        seams[old] = sm['id']
        if seam_source is not None:
            sm.pop('bom', None)
            sm['source'] = seam_source
    for kind in ('folds', 'attach'):
        for e in sub[kind]:
            if e.get('seam') in seams:
                e['seam'] = seams[e['seam']]
    for kind in ('elastic', 'attach', 'zippers', 'buttons', 'tacks'):
        taken = {e['id'] for e in spec.get(kind) or [] if 'id' in e}
        for e in sub[kind]:
            if 'id' in e:
                e['id'] = _free(e['id'] + 'c', taken, 'c') if e['id'] in taken else _free(e['id'], taken, 'c')
    taken = {m.get('name') for m in (spec.get('measure') or {}).get('pattern') or []}
    for m in sub['measure']['pattern']:
        if m.get('name') in taken:
            if m.get('name'):
                m['name'] = D._next_free(m['name'], taken)
        taken.add(m.get('name'))
    for kind in ENTRY_KINDS:
        rows = sub['measure']['pattern'] if kind == 'measure' else sub[kind]
        if not rows:
            continue
        if kind == 'measure':
            spec.setdefault('measure', {}).setdefault('pattern', []).extend(rows)
        else:
            spec.setdefault(kind, []).extend(rows)
    return names, seams


def node_fractions(it):
    """(vertices (n, 2), each vertex's fraction of internal line it's length, closed) of internal line it. A vertex's
    point is found by its index (the line's nodes, else every point is a vertex), not by its position: two vertices
    at one place (a line drawn back to its start) stay apart."""
    import numpy as np
    from . import iline as IL
    N, _, closed, own = IL.shape(it)
    P = np.asarray(it['pts'], float)
    cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    L = cum[-1] if cum[-1] > 0 else 1.0
    if own and it.get('nodes') is not None:
        idx = [int(i) for i in it['nodes']]
    elif len(N) <= len(P):
        idx = list(range(len(N)))
    else:
        idx = [int(np.linalg.norm(P - n, axis=1).argmin()) for n in N]
    return np.asarray(N, float), cum[idx] / L, closed


def restate_line(spec, name, lid, before, mapping=None, tol=1e-3):
    """After a point edit of internal line lid (vertices added, removed or moved): every stretch held on it
    (line_sides) keeps its place between the same vertices. before = node_fractions(line) taken before the edit;
    mapping = {old vertex: new vertex} when the edit knows it (insert / delete give it). Without one: the same
    number of vertices is vertex k to vertex k, else a vertex is the one at the same place. A fraction between two
    kept vertices keeps its share of the stretch between them; on an open line one beyond the last kept vertex stays
    at it; a closed line goes round (its start may be the vertex removed)."""
    import numpy as np
    from . import draft as D
    sides = list(line_sides(spec, name, lid))
    marks = list(line_notches(spec, name, lid))
    if not sides and not marks:
        return
    N0, f0, closed = before
    N1, f1, _ = node_fractions(D.internal(D.piece(spec, name), lid))
    if mapping is not None:
        pairs = [(f0[o], f1[n]) for o, n in mapping.items() if 0 <= o < len(f0) and 0 <= n < len(f1)]
    elif len(N0) == len(N1):
        pairs = list(zip(f0, f1))
    else:
        pairs = []
        for k, n in enumerate(N0):
            d = np.linalg.norm(N1 - n, axis=1)
            if len(d) and d.min() < tol:
                pairs.append((f0[k], f1[int(d.argmin())]))
    if len(pairs) < 2:
        return
    pairs.sort()
    a = np.array([p[0] for p in pairs], float)
    b = np.array([p[1] for p in pairs], float)
    if not closed:
        for n in marks:
            n['u'] = round(float(np.interp(float(n['u']), a, b)), 9)
        for sd in sides:
            for k in ('from', 'to'):
                old = float(sd[k])
                t = float(np.interp(old, a, b))
                if abs(t - old) > 1e-9:          # untouched when the edit left it in place (no rounding drift)
                    sd[k] = round(t, 9)
        return
    # a closed line: a stretch is its start and its signed length round the loop (line_track.side_span); it is
    # mapped as one, through a map that goes round with the loop (g(x + 1) = g(x) + 1)
    b = b[0] + np.r_[0.0, np.cumsum(np.diff(b) % 1.0)]       # unwrap: round the loop once, in order
    a = np.r_[a[-1] - 1.0, a, a[0] + 1.0]
    b = np.r_[b[-1] - 1.0, b, b[0] + 1.0]

    def g(x):
        k = np.floor(x)
        return float(np.interp(x - k, a, b) + k)
    for n in marks:                                    # a point on the loop: where it maps, round once
        u = g(float(n['u'])) % 1.0
        n['u'] = 0.0 if u > 1.0 - 1e-9 else round(u, 9)
    for sd in sides:
        f, t, w = float(sd['from']), float(sd['to']), int(sd.get('wrap', 0))
        if f in (0.0, 1.0) and t in (0.0, 1.0) and abs(t - f + w) == 1.0:
            continue                                   # the whole loop either way: still the whole loop
        u0, u1 = g(f), g(t + w)
        d = u1 - u0
        f2 = u0 % 1.0
        if f == 1.0 and f2 < 1e-9:
            f2 = 1.0
        x = f2 + d
        t2 = x - np.floor(x)
        if t2 < 1e-9 and d > 0:
            t2 = 1.0                                   # ends where the loop starts: at its end, not its start
        elif t2 > 1 - 1e-9 and d < 0:
            t2 = 0.0
        f2, t2 = float(f2), float(t2)
        w2 = int(round(d - (t2 - f2)))
        if abs(f2 - f) < 1e-9 and abs(d - (t - f + w)) < 1e-9:
            continue                                   # the same stretch: not written another way
        if abs(f2 - f) > 1e-9:
            sd['from'] = round(f2, 9)
        if abs(t2 - t) > 1e-9:
            sd['to'] = round(t2, 9)
        if w2 != w and (w2 or 'wrap' in sd):
            sd['wrap'] = w2


def line_notches(spec, name, lid):
    """The notches on internal line lid of piece name ({'id', 'u', 'kind'}, core/line_notch.py): held like the
    stretches of line_sides, a fraction of the line's whole length."""
    pc = next((p for p in spec.get('pieces') or [] if p['name'] == name), None)
    it = next((x for x in (pc or {}).get('internals') or [] if x['id'] == lid), None)
    yield from (it or {}).get('notches') or []


def line_sides(spec, name, lid):
    """The stretches held on internal line lid of piece name as fractions of the line's whole length ({'from': t,
    'to': t}): seam sides, elastic and held lines along it. Point edits of the line restate them (core/iline.py)."""
    for sm in spec.get('seams') or []:
        for k in ('a', 'b'):
            sd = sm.get(k)
            if isinstance(sd, dict) and sd.get('piece') == name and sd.get('line') == lid:
                yield sd
    for kind in ('elastic', 'attach'):
        for e in spec.get(kind) or []:
            sd = e.get('side')
            if isinstance(sd, dict) and sd.get('piece') == name and sd.get('line') == lid and 'from' in sd:
                yield sd
