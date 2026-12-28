# SPDX-License-Identifier: GPL-3.0-or-later
"""Item presets (0.8.0): a small pattern saved to a file and added back as a sixth way in (core/item.add).

A preset is "the spec copied, with every piece not chosen deleted as Delete does" (Fable 2026-12-19): the chosen
pieces and what is held inside them (seams between them, folds, elastic, zippers, buttons, tacks, measurements,
pairs, clones and arrays, fabrics, looks, placement records, their items). Not the body, the dressed shape, the
guides, pins or job history; file paths (BOM, FBX) are left empty. Design:
experiments/v080_item_2026-12-17/DESIGN_stage6_preset.md."""
import copy
import json

from . import guide_kind as GK, spec as S
from ._i18n import rpt

FORMAT = 1
TAG = 'ac9_preset'
IDS = 'guide_ids'       # {guide key: guide_kind.ident} of the guides a preset's pieces and seams are on; not in a pattern
# what a preset keeps of the spec (the rest: the body, guides, pins, job and solver settings)
KEEP = ('version', 'name', 'units', 'source', 'sources', 'pieces', 'seams', 'placement', 'folds', 'garments',
        'fabrics', 'interlinings', 'default_fabric_id', 'default_look', 'buttons', 'elastic', 'attach', 'measure',
        'zippers', 'tacks', 'pairs', 'closures', 'symmetry', 'clones')


def _no_paths(src):
    """Every file path in src emptied, nested ones too (a BOM's drape FBX: source['drape']['path'])."""
    if isinstance(src, dict):
        for k, v in src.items():
            if 'path' in k and isinstance(v, str):
                src[k] = ''
            else:
                _no_paths(v)
    elif isinstance(src, list):
        for v in src:
            _no_paths(v)


def make(spec, names):
    """(preset spec, dropped {kind: n}) of the pieces `names` of spec. spec is not changed."""
    from . import draft as D, item as IT, refs as R
    keep = [p['name'] for p in spec.get('pieces') or [] if p['name'] in set(names)]
    if not keep:
        raise ValueError(rpt("Select the pieces to save"))
    dropped = dict(R.extract(spec, keep)['dropped'])
    out = copy.deepcopy(spec)
    IT.normalize(out)
    for p in [p['name'] for p in out['pieces'] if p['name'] not in set(keep)]:
        D.delete_piece(out, p)
    out = {k: out[k] for k in KEEP if k in out}
    used = {p.get('garment') for p in out['pieces']}
    out['garments'] = [g for g in out.get('garments') or [] if g['id'] in used]
    srcs = {g.get('src') for g in out['garments']} | {(p.get('bom') or {}).get('src') for p in out['pieces']}
    out['sources'] = {k: v for k, v in (out.get('sources') or {}).items() if k in srcs}
    for v in out['sources'].values():
        _no_paths(v)
    _no_paths(out.get('source'))
    pl = out.get('placement') or {}
    for v in pl.values():
        b = v.get('born') if isinstance(v, dict) else None
        if isinstance(b, dict) and b.get('from') not in set(keep):
            v.pop('born')
    guides = spec.get('guides') or {}
    ids = {g: list(GK.ident(g, guides[g])) for g in _guide_keys(out) if g in guides}
    if ids:
        out[IDS] = ids
    return out, dropped


def _guided(placement, seams):
    """The dicts naming a guide by its key: placement records, and the paths of seams pulled round one."""
    return [r for r in [*(placement or {}).values(), *(sm.get('path') for sm in seams or ())]
            if isinstance(r, dict) and r.get('guide') not in (None, S.FLAT)]


def _guide_keys(preset):
    return sorted({r['guide'] for r in _guided(preset.get('placement'), preset.get('seams'))})


def to_guides(placement, seams, ids, guides):
    """The placement records and seams of a preset put on guides, in place: a guide is found by its part, number and
    side (guide_kind.find; ids: preset[IDS]), never by a near one or by a like name; by its key where ids says
    nothing (a preset saved before 2026-12-24). A piece whose guide is not there loses its record.
    Returns (pieces left out, the idents not found; a guide with no ident counts only in the first)."""
    ids, to, missing = ids or {}, {}, []
    for r in _guided(placement, seams):
        k = r['guide']
        if k not in to:
            to[k] = GK.find(guides, ids[k]) if k in ids else k if k in (guides or {}) else None
    gone = [n for n, r in placement.items()
            if not isinstance(r, dict) or (r.get('guide') not in (None, S.FLAT) and to[r['guide']] is None)]
    for n in gone:
        r = placement.pop(n)
        i = ids.get(r.get('guide')) if isinstance(r, dict) else None
        if i is not None and i not in missing:
            missing.append(i)
    for r in _guided(placement, seams):
        if to[r['guide']] is None:
            r.pop('guide')                  # a seam's path: round the guide its piece is on (seam_path.guide_of)
        else:
            r['guide'] = to[r['guide']]
    return len(gone), missing


def dumps(preset, addon=''):
    return json.dumps({TAG: FORMAT, 'addon': addon, 'spec': preset}, ensure_ascii=False, indent=1)


def loads(text):
    """The spec of a preset's text; ValueError (nothing changed) for a text that is not one, or of a newer format."""
    try:
        d = json.loads(text)
    except (TypeError, ValueError):
        raise ValueError(rpt("This file holds no item preset"))
    if not isinstance(d, dict) or TAG not in d or not isinstance(d.get('spec'), dict):
        raise ValueError(rpt("This file holds no item preset"))
    if not isinstance(d[TAG], int) or d[TAG] > FORMAT:
        raise ValueError(rpt("This item preset was saved by a newer version of the add-on"))
    return S.loads(json.dumps(d['spec']))


def add(spec, preset):
    """Add preset (a spec, used up) to spec: core/item.add, with its clone groups and arrays carried (new group ids,
    the members' new names). Returns (piece renames, new item ids)."""
    from . import clones as CL, item as IT
    groups = copy.deepcopy(preset.pop(CL.KEY, None) or [])
    names, gids = IT.add(spec, preset)
    for g in groups:
        mem = [names[n] for n in g['members'] if n in names]
        if len(mem) < 2:
            continue
        row = {'id': CL._new_id(spec), 'members': mem}
        a = g.get('array')
        if a is not None:
            row['array'] = dict(copy.deepcopy(a), cells=[[names[c[0]], c[1], c[2]] for c in a['cells']
                                                         if c[0] in names])
        spec.setdefault(CL.KEY, []).append(row)
    CL._tidy(spec)
    return names, gids
