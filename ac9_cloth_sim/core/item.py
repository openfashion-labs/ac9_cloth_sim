"""AC9 Items: the garments of the one pattern of a scene (no bpy).

An item is a row of spec['garments'] ({'id', 'name', 'source', 'check', 'src'}); a piece belongs to the item its
pieces[].garment names (none: the unsorted pieces). DECISIONS cloth-sim-one-pattern-per-scene-2026-12-07: the ways
in (New, DXF, SVG, From Mesh, BOM) add an item to the pattern that is there instead of starting another one.

Where an item came from is spec['sources'] = {sid: {...}} (a source as spec['source'] holds it: kind, path, drape,
drape_note, object) and garments[].src = sid. A spec without 'sources' (every spec before 0.8.0, and one that was
never added to) has spec['source'] as its only source. spec['source'] stays: an older add-on reads it.

    normalize(spec)            give spec its garments and sources (in place), as a spec that is added to needs
    add(spec, incoming, gap)   add the pattern incoming (a fresh spec from a way in) to spec as new items
    source_of(spec, gid)       the source of item gid
    bom_sources(spec)          {sid: source} of the BOM sources
"""
import copy
import re

from . import refs as R
from . import spec as S

GAP_MM = 100.0


def _free_id(taken, base):
    k = 1
    while f"{base}{k}" in taken:
        k += 1
    taken.add(f"{base}{k}")
    return f"{base}{k}"


def normalize(spec, name=None):
    """Give spec garments (a BOM's split as its import does, else one item holding every piece) and sources
    ({'src1': spec['source']}, every item pointing at it), in place. Pieces without an item stay unsorted unless
    the spec had no items at all. Idempotent."""
    if not spec.get('garments'):
        if S.from_bom(spec) and spec.get('pieces') and all('bom' in pc for pc in spec['pieces']):
            from . import bom_to_spec as BS
            before = copy.deepcopy(spec)
            try:
                # split as the import does, every BOM seam remade within its item with what a person set on it kept
                # (a seam without bom.garment would be dropped by a later rebuild of one item, Fable review 12/17)
                BS.rebuild_seams(spec, None, spec['source'].get('path', ''))
                gone = {sm['id'] for sm in before['seams']} - {sm['id'] for sm in spec['seams']}
                if any(e.get('seam') in gone for k in ('folds', 'attach') for e in spec.get(k) or []):
                    raise ValueError('a fold or held line on a seam the split drops')
            except (OSError, ValueError, KeyError):      # the BOM moved away, or the split loses a seam: one item
                spec.clear()
                spec.update(before)
                spec['garments'] = []
                for pc in spec['pieces']:
                    pc.pop('garment', None)
        if not spec.get('garments'):
            spec['garments'] = [{'id': 'G1', 'name': name or spec.get('name') or 'Item 1',
                                 'source': 'user', 'check': ''}]
            for pc in spec['pieces']:
                pc['garment'] = 'G1'
    if 'sources' not in spec:
        spec['sources'] = {'src1': copy.deepcopy(spec.get('source') or {'kind': 'manual'})}
        if spec.get('closures') is not None:      # its closures were declared (none too): roles.closures reads them
            for g in spec['garments']:
                g['closures_declared'] = True
    first = next(iter(spec['sources']), None)
    for g in spec['garments']:
        if g.get('src') not in spec['sources']:
            g['src'] = first
    for pc in spec['pieces']:                     # a BOM piece knows its BOM (an item may mix them, Fable 12/17)
        if isinstance(pc.get('bom'), dict) and pc['bom'].get('src') not in spec['sources']:
            pc['bom']['src'] = first
    return spec


def source_of(spec, gid):
    """The source of item gid (spec['source'] for a spec never added to)."""
    if 'sources' not in spec:
        return spec.get('source') or {}
    g = next((g for g in spec.get('garments', []) if g['id'] == gid), None)
    return spec['sources'].get((g or {}).get('src'), {}) if g else {}


def bom_sources(spec):
    """{sid: source} of the BOM sources ({'': spec['source']} for a BOM spec never added to)."""
    if 'sources' not in spec:
        return {'': spec['source']} if S.from_bom(spec) else {}
    held = {(pc.get('bom') or {}).get('src') for pc in spec['pieces']}
    return {k: v for k, v in spec['sources'].items() if k in held and S.from_bom({'source': v})}


def drop_gone_boms(spec):
    """A BOM whose pieces are all deleted goes, with its items: the read is in the file no more. Left behind, it stood
    in Setup as a second BOM, its empty items were counted to be checked, and moving a piece to an item failed
    (user's jacket read twice, 2026-12-24). Returns True when something went."""
    if 'sources' not in spec or not spec['pieces']:
        return False
    live = bom_sources(spec)
    held = {pc.get('garment') for pc in spec['pieces']}
    gone = {k for k, v in spec['sources'].items() if S.from_bom({'source': v}) and k not in live}
    if not gone:
        return False
    spec['garments'] = [g for g in spec.get('garments', []) if g.get('src') not in gone or g['id'] in held]
    if any(g.get('src') in gone for g in spec['garments']):      # an item of it holds another's pieces: it stays theirs
        for g in spec['garments']:
            if g.get('src') in gone:
                g['src'] = next(((pc.get('bom') or {}).get('src') for pc in spec['pieces']
                                 if pc.get('garment') == g['id'] and (pc.get('bom') or {}).get('src') in live), g['src'])
    kept = {g.get('src') for g in spec['garments']}
    spec['sources'] = {k: v for k, v in spec['sources'].items() if k not in gone or k in kept}
    first = next(iter(spec['sources']), None)
    if first is not None:
        spec['source'] = copy.deepcopy(spec['sources'][first])
    return True


def _bake_defaults(incoming):
    """What a piece of incoming read from incoming as a whole is written onto the piece (Fable review 2026-12-17
    B-3): its fabric when it followed the default, its look when it followed the default look."""
    from . import fabric as FA, look as LK
    default = FA.default_fabric(incoming)
    look = LK.default_look(incoming)
    for pc in incoming['pieces']:
        if not pc.get('fabric_id'):
            f = FA.piece_fabric(incoming, pc['name']) or default
            if f is not None:
                pc['fabric_id'] = f['id']
        if look and not pc.get('look') and LK.piece_look(incoming, pc['name']) is None:
            pc['look'] = copy.deepcopy(look)


def _merge_table(spec, incoming, key, same):
    """Copy incoming[key] (fabrics, interlinings) into spec[key]: an entry spec already has with the same numbers is
    shared, another gets an id of its own. Returns {incoming id: spec id}."""
    from . import fabric as FA
    have = spec.setdefault(key, [])
    out = {}
    for e in incoming.get(key) or []:
        twin = next((h for h in have if same(h, e) and h.get('name') == e.get('name')), None)
        if twin is not None:
            out[e['id']] = twin['id']
            continue
        row = copy.deepcopy(e)
        row['id'] = FA._new_id(have, e['id']) if any(h['id'] == e['id'] for h in have) else e['id']
        have.append(row)
        out[e['id']] = row['id']
    return out


def _same_fabric(a, b):
    keys = ('weight_gsm', 'bending_uNm', 'stretch_N_m', 'shear_N_m', 'bend_hyst_per_m', 'thickness_mm', 'preset')
    return all(a.get(k) == b.get(k) for k in keys)


def _same_bond(a, b):
    return all(a.get(k) == b.get(k) for k in ('weight_gsm', 'bending_uNm', 'preset'))


def _bounds_x(spec):
    xs = [p[0] for pc in spec.get('pieces') or [] for e in pc['edges'] for p in e['pts']]
    return (min(xs), max(xs)) if xs else None


def add(spec, incoming, gap=GAP_MM):
    """Add the pattern incoming (a fresh spec from a way in; used up) to spec as new items, in place: its pieces laid
    to the right of spec's (gap mm apart), renamed apart (refs.insert), with its own items and source. What incoming
    held for the whole pattern is written onto its pieces first (fabric, look); fabrics and interlinings are shared
    when the same, pair families made apart. spec's own pieces and everything they read do not change.
    Returns (piece renames {incoming name: name}, the new item ids)."""
    normalize(spec)
    normalize(incoming)
    _bake_defaults(incoming)
    fab = _merge_table(spec, incoming, 'fabrics', _same_fabric)
    bond = _merge_table(spec, incoming, 'interlinings', _same_bond)
    for pc in incoming['pieces']:
        if pc.get('fabric_id') in fab:
            pc['fabric_id'] = fab[pc['fabric_id']]
        if pc.get('bond_id') in bond:
            pc['bond_id'] = bond[pc['bond_id']]
    # items and sources: new ids
    taken_g = {g['id'] for g in spec['garments']}
    gmap = {g['id']: _free_id(taken_g, 'G') for g in incoming['garments']}
    taken_s = set(spec['sources'])
    smap = {k: _free_id(taken_s, 'src') for k in incoming['sources']}
    for k, v in incoming['sources'].items():
        spec['sources'][smap[k]] = v
    for pc in incoming['pieces']:
        if pc.get('garment') in gmap:
            pc['garment'] = gmap[pc['garment']]
        if isinstance(pc.get('bom'), dict) and pc['bom'].get('src') in smap:
            pc['bom']['src'] = smap[pc['bom']['src']]
    for g in incoming['garments']:               # a default name follows the new id (bom_to_spec.refresh_seams
        if S.is_item_name(g.get('name'), g['id'][1:]):   # reads the default name of G<n> as not renamed)
            g['name'] = S.item_name(gmap[g['id']][1:])
    for sm in incoming.get('seams') or []:
        b = sm.get('bom')
        if isinstance(b, dict) and b.get('garment') in gmap:
            b['garment'] = gmap[b['garment']]
    # pair families apart from spec's (the same BOM added twice: four pieces of one family pair none, S.twins)
    fams = {pc.get('family') or (pc.get('bom') or {}).get('family') for pc in spec['pieces']} - {None, ''}
    ren = {}
    for pc in incoming['pieces']:
        f = pc.get('family') or (pc.get('bom') or {}).get('family')
        if f and f in fams:
            if f not in ren:
                n, k = f, 2
                while n in fams or n in ren.values():
                    n, k = f"{f}~{k}", k + 1
                ren[f] = n
            pc['family'] = ren[f]
    # lay it out to the right and put it in
    have, got = _bounds_x(spec), _bounds_x(incoming)
    dx = (have[1] + gap - got[0]) if have and got else 0.0
    place = incoming.get('placement') or {}
    frag = R.extract(incoming, [pc['name'] for pc in incoming['pieces']])
    names, _seams = R.insert(spec, frag, dx=dx)
    pl = spec.setdefault('placement', {})
    guides = set(spec.get('guides') or {})
    for old, new in names.items():
        g = (place.get(old) or {}).get('guide')
        if g not in (None, S.FLAT) and g not in guides:
            continue                    # its guide is not on this pattern's body: the piece comes in unplaced
        if old in place:
            row = copy.deepcopy(place[old])
            born = row.get('born')
            if isinstance(born, dict) and born.get('from') in names:
                born['from'] = names[born['from']]
            elif isinstance(born, dict):
                row.pop('born')
            pl[new] = row
    for g in incoming['garments']:
        row = dict(g, id=gmap[g['id']], src=smap.get(g.get('src'), g.get('src')))
        spec['garments'].append(row)
    return names, [gmap[g['id']] for g in incoming['garments']]


# ---------------------------------------------------------------- one BOM source at a time
# The BOM functions (bom_to_spec.refresh_seams, apply_drape, rebuild_seams) read spec['source'] and the BOM's own piece
# names. With several sources each runs on a view of one source: its pieces under their BOM names and the entries
# held between them, then put back (Fable review 2026-12-17). A seam between items is a person's and stays outside.

def source_pieces(spec, sid):
    """The names of the pieces read from source sid ('' : every BOM piece of a spec never added to)."""
    return [pc['name'] for pc in spec['pieces'] if isinstance(pc.get('bom'), dict)
            and (sid == '' or pc['bom'].get('src') == sid)]


def _bom_names(path):
    from . import bom_parse as B, bom_to_spec as BS
    bom = B.load_bom(path)
    return {p['idx']: lab for p, lab in zip(bom['pieces'], BS._pieces(bom))}


def view(spec, sid):
    """(a spec of source sid alone, {BOM name: spec name}). The pieces carry their BOM names, the source is
    spec['source']; the other items are there as empty rows so that a new item id does not take one of theirs."""
    if sid == '':
        return copy.deepcopy(spec), {}
    names = source_pieces(spec, sid)
    frag = R.extract(spec, names)
    v = {k: copy.deepcopy(spec[k]) for k in ('version', 'name', 'units', 'fabrics', 'default_fabric_id',
                                              'interlinings', 'default_look', 'body', 'guides') if k in spec}
    v['source'] = copy.deepcopy(spec['sources'][sid])
    for k in ('pieces',) + R.ENTRY_KINDS:
        if k == 'measure':
            if frag.get('measure'):
                v['measure'] = {'pattern': frag['measure']}
        elif frag.get(k):
            v[k] = frag[k]
    v.setdefault('seams', [])
    v['placement'] = {n: copy.deepcopy(r) for n, r in (spec.get('placement') or {}).items() if n in set(names)}
    mine = {pc.get('garment') for pc in v['pieces']}
    v['garments'] = [copy.deepcopy(g) for g in spec.get('garments', []) if g['id'] in mine]
    v['garments'] += [dict(g, _other=True) for g in copy.deepcopy(spec.get('garments', [])) if g['id'] not in mine]
    by_idx = _bom_names(v['source'].get('path', ''))
    ren = {}
    for pc in v['pieces']:
        lab = by_idx.get(pc['bom'].get('idx'))
        if lab and lab != pc['name']:
            ren[pc['name']] = lab
    if len(set(ren.values()) | ({pc['name'] for pc in v['pieces']} - set(ren))) != len(v['pieces']):
        raise ValueError('BOM piece names collide')
    R.rename_pieces(v, ren)
    return v, {b: a for a, b in ren.items()}


SWAPPED = ('seams', 'folds', 'attach')     # what a view puts back (the kinds the BOM functions change)


def put_back(spec, sid, v, back):
    """Put the view v of source sid (after a BOM function changed it) back into spec, in place: its pieces under
    their names in spec, the entries between them replaced, its items and its source written back."""
    if sid == '':
        spec.clear()
        spec.update(v)
        return
    v = copy.deepcopy(v)
    R.rename_pieces(v, back)
    names = set(source_pieces(spec, sid))
    was = {pc.get('garment') for pc in spec['pieces'] if pc['name'] in names}
    by = {pc['name']: pc for pc in v['pieces']}
    spec['pieces'] = [by.get(pc['name'], pc) for pc in spec['pieces']]
    # drop the seams the view held (all between its pieces) and the folds and held lines on them, keep the rest: the
    # BOM functions change seams alone, so buttons, zippers, ... stay as they are, also one whose hole or other side
    # is on a piece of another source (the view would have dropped it, Fable review 12/17)
    taken = set()
    for kind in SWAPPED:
        rows = R._entries(spec, kind)
        keep = []
        for e in rows:
            own = R.owners(kind, e)
            inside = bool(own) and own <= names
            if kind in ('folds', 'attach') and 'seam' in e:
                inside = e['seam'] in taken and own <= names
            if inside:
                if kind == 'seams':
                    taken.add(e['id'])
                continue
            keep.append(e)
        if kind == 'measure':
            if spec.get('measure') is not None:
                spec['measure']['pattern'] = keep
        else:
            spec[kind] = keep
    # the view's entries: a seam id another item holds is made apart (its folds and held lines follow)
    used = {sm['id'] for sm in spec['seams']}
    ren = {}
    for sm in v.get('seams') or []:
        if sm['id'] in used:
            n = sm['id']
            while n in used:
                n += 'c'
            ren[sm['id']] = n
            sm['id'] = n
        used.add(sm['id'])
    for kind in ('folds', 'attach'):
        for e in v.get(kind) or []:
            if e.get('seam') in ren:
                e['seam'] = ren[e['seam']]
    for kind in SWAPPED:
        rows = v.get(kind)
        if rows:
            spec.setdefault(kind, []).extend(rows)
    # items: the view's own rows replace theirs; a BOM row it emptied goes, a hand-made one stays empty (as move_to
    # keeps it), the others stay as they were
    vrows = [g for g in v.get('garments', []) if not g.get('_other')]
    held = {pc.get('garment') for pc in spec['pieces']}
    byid = {g['id']: g for g in vrows}
    rows = []
    for g in spec.get('garments', []):              # each row where it was: the last row decides drawn pieces
        mine = made_by_hand(spec, g)
        if g['id'] in byid:
            g = byid.pop(g['id'])
            g.setdefault('src', sid)
            if g['id'] in held or mine:
                rows.append(g)
        elif g['id'] in held or g['id'] not in was or mine:
            rows.append(g)
    for g in byid.values():                         # rows the operation made, at the end
        g.setdefault('src', sid)
        if g['id'] in held:
            rows.append(g)
    spec['garments'] = rows
    spec['sources'][sid] = v['source']
    if sid == next(iter(spec['sources'])):
        spec['source'] = copy.deepcopy(v['source'])


def on_source(spec, sid, fn):
    """(a copy of spec with fn run on the view of source sid and put back, what else fn returned). fn(view) changes
    the view in place (returns None or report lines) or returns (a new view, report lines) as the BOM functions do."""
    out = copy.deepcopy(spec)
    v, back = view(out, sid)
    got = fn(v)
    if isinstance(got, tuple):
        v, got = got[0], got[1] if len(got) > 1 else None
    put_back(out, sid, v, back)
    return out, got


def new_item(spec, name):
    """Add an empty AC9 Item a person makes (New with a pattern there): a piece drawn next joins it
    (draft.drawn_item). Returns its id."""
    normalize(spec)
    taken_s = set(spec['sources'])
    sid = _free_id(taken_s, 'src')
    spec['sources'][sid] = {'kind': 'manual'}
    gid = _free_id({g['id'] for g in spec['garments']}, 'G')
    spec['garments'].append({'id': gid, 'name': name or S.item_name(gid[1:]), 'source': 'user', 'check': '',
                             'src': sid})
    return gid


def move_to(spec, names, gid):
    """Put the pieces `names` into the AC9 Item gid (core/item.py): only their `garment` changes. An item this
    empties goes when a BOM made it; one a person made stays (New's empty item, operators._garment_from). Returns the items
    whose BOM seams are to be remade (where the pieces went from and to)."""
    rows = {g['id']: g for g in spec.get('garments', [])}
    if gid not in rows:
        raise ValueError(f"no item {gid}")
    old = {pc.get('garment', '') for pc in spec['pieces'] if pc['name'] in names} - {gid}
    for pc in spec['pieces']:
        if pc['name'] in names:
            pc['garment'] = gid
    drop_gone_boms(spec)
    left = {pc.get('garment', '') for pc in spec['pieces']}
    keep = lambda g: g['id'] in left or g['id'] not in old or made_by_hand(spec, g)
    spec['garments'] = [g for g in spec['garments'] if keep(g)]
    return (old & left) | {gid}


def made_by_hand(spec, g):
    """An item a person made (New, drawn pieces, New AC9 Item from Selection): its row stays when it is empty. A spec with no
    `sources` has never been added to: its rows are a BOM's (or one hand-made pattern's) and a BOM row is not."""
    if 'sources' not in spec or g.get('source') == 'bom':  # a BOM's row (apply_drape makes some with no src yet)
        return g.get('source') != 'bom'
    return ((spec['sources'].get(g.get('src')) or {}).get('kind', 'manual')) == 'manual'


def listed(spec):
    """The rows of Lists > Items: [(item id | bom_to_spec.ALONE | None, [piece names])], the items in the pattern's
    order, the pieces of each by the name shown (user 2026-12-24), a number in it as a number (Side 2 before
    Side 10). A pattern with one item has its row too (an item is made, picked and named there as a pin is, user
    2026-12-24). None: a pattern saved with no items, its pieces in one list without a head."""
    from .bom_to_spec import ALONE
    label = {pc['name']: pc.get('label') or pc['name'] for pc in spec['pieces']}
    key = lambda n: ([(0, int(t), '') if t.isdigit() else (1, 0, t.casefold())
                      for t in re.findall(r'[0-9]+|[^0-9]+', label[n])], n)
    rows, alone = groups(spec)
    out = rows + ([(ALONE, alone)] if alone else [])
    if not out:                                       # fewer than two: the one there is, with every piece
        held = {pc.get('garment', '') for pc in spec['pieces']}
        one = [g['id'] for g in spec.get('garments') or [] if g['id'] in held or not held]
        out = [(one[0] if one else None, list(label))]
    return [(gid, sorted(names, key=key)) for gid, names in out]


def remove_empty(spec, gid):
    """Take the AC9 Item gid out of the list. Only one with no piece: ValueError else."""
    if any(pc.get('garment', '') == gid for pc in spec['pieces']):
        raise ValueError(f"item {gid} has pieces")
    spec['garments'] = [g for g in spec.get('garments', []) if g['id'] != gid]


def groups(spec):
    """How the lists show the pattern's items: ([(item id, [piece names])], [pieces alone]). An item a person made
    has its row with any number of pieces; a BOM's one-piece group goes in `alone`; pieces in no item come last as
    item ''. ([], []) when there are fewer than two (one item: no list)."""
    rows = {g['id']: [] for g in spec.get('garments') or []}
    for pc in spec['pieces']:
        rows.setdefault(pc.get('garment', ''), []).append(pc['name'])
    info = {g['id']: g for g in spec.get('garments') or []}
    mine = {gid for gid, g in info.items() if 'sources' in spec and made_by_hand(spec, g)}
    rows = {gid: ns for gid, ns in rows.items() if ns or gid in mine}
    if len(rows) < 2:
        return [], []
    out, alone = [], []
    for gid, ns in rows.items():
        if len(ns) == 1 and gid not in mine and gid:
            alone.append(ns[0])
        else:
            out.append((gid, ns))
    return out, alone
