# SPDX-License-Identifier: GPL-3.0-or-later
"""The ways in (New, Import DXF, Import SVG, From Mesh, Import BOM) with a pattern in the scene add an AC9 Item to it
(core/item.py); with none they start the scene's pattern as before. DECISIONS cloth-sim-one-pattern-per-scene."""
import bpy

from . import store
from . import pattern_view as PV
from .core import item as I
from .core import spec as S


def busy(cls, context):
    """poll for a way in: refused while a simulation runs or outside Object Mode (an added item writes the spec the
    simulation reads). True when it may run."""
    from .i18n import tx
    from .dress import AC9_OT_SimDress
    if AC9_OT_SimDress.running() is not None:
        cls.poll_message_set(tx("Stop the simulation to use this"))
        return False
    if context.mode != 'OBJECT':
        cls.poll_message_set(tx("Return to Object Mode first"))
        return False
    return True


def take_in(context, incoming, adder=None):
    """Put the pattern incoming into the scene: the scene's first pattern (a new Text, the pattern view made again),
    else added to the one there as new AC9 Items, its pieces laid out to the right. Returns (the renames of its
    pieces, or None when it started the pattern; a report line about the 3D, or '')."""
    spec, _ = store.get(context)
    if spec is None:
        if not incoming.get('garments') and not S.from_bom(incoming):
            I.normalize(incoming)                     # its one AC9 Item has a row in the list (user 2026-12-24)
        store.new_text(context, incoming['name'])
        store.put(context, incoming)
        sp, outlines = store.get(context)
        PV.rebuild(context, sp, outlines, switch_document=True)
        return None, ''
    spec = S.loads(S.dumps(spec))
    names, _ = (adder or I.add)(spec, incoming)     # an item preset carries its clones (core/preset.add)
    from . import draft_tool as DT
    return names, DT.commit(context, spec, list(names.values())) or ''


DRAW_KEY = 'ac9_draw_item'      # on the pattern's Text (as MERGED_KEY: saved with the file, Undo takes it back)


def set_draw_item(context, gid):
    """The AC9 Item whose row was pressed last: a piece drawn next joins it (user 2026-12-25)."""
    t = store.text(context)
    if t is not None and t.get(DRAW_KEY) != gid:
        t[DRAW_KEY] = gid


def draw_item(context, spec):
    """The AC9 Item a piece drawn next joins, or None (unsorted)."""
    from .core import draft as D
    t = store.text(context)
    return D.drawn_item(spec, t.get(DRAW_KEY) if t is not None else None)


def new_item(context, name):
    """New with a pattern there: an empty AC9 Item (a piece drawn next joins it). Returns its id."""
    spec, _ = store.get(context)
    spec = S.loads(S.dumps(spec))
    gid = I.new_item(spec, name)
    store.put(context, spec)
    set_draw_item(context, gid)
    return gid


def redraw(context):
    from . import overlay
    overlay.invalidate()
    for a in context.screen.areas if context.screen else ():
        a.tag_redraw()


MERGED_KEY = 'merged_into'      # a pattern Text merged into the scene's pattern: no longer a garment of the file
                                # (an ID property of the Text, read without parsing it; Undo takes it back)


def others(context):
    """The file's other pattern Texts not merged yet. Cheap enough for a panel: names and ID properties only, no
    Text read (pattern_view: full Text reads never in Panel.draw)."""
    cur = store.text(context)
    return [t for t in bpy.data.texts
            if t != cur and t.name.startswith(store.TEXT_NAME) and not t.get(MERGED_KEY)]


def merge(context):
    """Merge every other pattern of the file into the scene's pattern as AC9 Items (an older file made one pattern
    per garment). Their dressed garments are put away (renamed, hidden: no longer obstacles, dress.other_garments)
    and their placed objects hidden; their pieces come in laid out to the right, to be dressed again; their painted
    pins come along, renamed with the pieces. A pattern dressed on another body is left. Returns (patterns merged,
    those left)."""
    from . import dress as D
    from . import placed_view as PLV
    from . import draft_tool as DT
    from . import pin_paint as PINP
    from .core import draft as D_
    import numpy as np
    spec, _ = store.get(context)
    spec = S.loads(S.dumps(spec))
    cur = store.text(context)
    mine = set(others(context))
    pins = PINP.load(text=cur)
    done, made, left = 0, [], []
    for t, sp in [(t, sp) for t, sp in D.garment_records() if t in mine]:
        body, here = (sp.get('body') or {}).get('object'), (spec.get('body') or {}).get('object')
        if body and here and body != here:
            left.append(sp.get('name') or t.name)
            continue
        g = D.garment(sp, context, owner=t)
        names, _ = I.add(spec, S.loads(S.dumps(sp)))
        made += list(names.values())
        ids = {p['id'] for p in pins}
        shift = {}                      # each piece laid out to the right: its paint (pattern mm) moves with it
        for o, n in names.items():
            a0 = np.asarray(D_.piece(sp, o)['edges'][0]['pts'][0], float)
            shift[n] = np.asarray(D_.piece(spec, n)['edges'][0]['pts'][0], float) - a0
        for p in PINP.load(text=t):
            fields = {}
            for k, f in (p.get('fields') or {}).items():
                if k in names:
                    f = dict(f)
                    if f.get('pts'):
                        f['pts'] = (np.asarray(f['pts'], float) + shift[names[k]]).round(4).tolist()
                    fields[names[k]] = f
            p = dict(p, fields=fields)
            while p['id'] in ids:
                p['id'] += 'm'
            ids.add(p['id'])
            pins.append(p)
        if g is not None:
            g.name = 'AC9_Merged_' + sp['name']           # off GARMENT_PREFIX: not an obstacle any more
            g.hide_set(True)
            g.hide_render = True
        for ob in set(PLV.objects(sp, owner=t).values()):
            ob.hide_set(True)
        t[MERGED_KEY] = cur.name
        done += 1
    if done:
        DT.commit(context, spec, made)
        PINP.save(context, pins, text=cur)
        store.invalidate()
    return done, left
