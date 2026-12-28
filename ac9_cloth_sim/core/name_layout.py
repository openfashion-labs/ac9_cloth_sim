# SPDX-License-Identifier: GPL-3.0-or-later
"""Local, screen-space admission of piece names. No scene data or selection is changed."""
from .seam_labels import overlaps


def automatic(groups, viewport, previous=None):
    """groups: id/anchor/size/footprint/priority/force. Return index/rect pairs and relative history.

    Keep text full-size. An overfull neighborhood drops ordinary names instead of sending them across the canvas.
    History stores offsets, not absolute screen locations, so panning carries the name with its own piece.
    """
    previous = previous or {}
    vw, vh = viewport
    taken, result, history = [], [], {}
    order = sorted(range(len(groups)), key=lambda i: (groups[i]['priority'],
                   not previous.get(groups[i]['id'], {}).get('shown', False),
                   -groups[i]['footprint'][0] * groups[i]['footprint'][1], groups[i]['id']))
    for i in order:
        g = groups[i]; ident = g['id']; x, y = g['anchor']; w, h = g['size']
        pw, ph = g['footprint']; old = previous.get(ident, {}); force = g.get('force', False)
        keep = old.get('shown', False)
        # A long narrow belt can fit a name; neither area nor width alone is enough.
        fit = max(pw / max(w + 8., 1.), ph / max(h + 4., 1.))
        area = pw * ph / max(w * h, 1.)
        if not force and (fit < (.72 if keep else .90) or area < (.32 if keep else .42)):
            history[ident] = {'shown': False}; continue
        shifts = [(0., 0.), (0., h + 5.), (0., -h - 5.), (min(24., w*.3), 0.), (-min(24., w*.3), 0.)]
        if keep:
            shifts.insert(0, tuple(old['offset']))
        if force:
            shifts += [(0., k*(h+5.)) for k in (2,-2,3,-3)]
        candidates = []
        for dx, dy in dict.fromkeys(shifts):
            a = max(2., min(x-w/2+dx, vw-w-2.)); b = max(2., min(y-h/2+dy, vh-h-2.))
            rect = (a,b,a+w,b+h)
            pad = 2. if keep else 4.
            clashes = sum(overlaps((a-pad,b-pad,a+w+pad,b+h+pad), other) for other in taken)
            candidates.append((clashes, rect))
            if not clashes:
                break
        clear = next((r for n,r in candidates if not n), None)
        if clear is None and not force:
            history[ident] = {'shown': False}; continue
        rect = clear or min(candidates, key=lambda q:q[0])[1]
        result.append((i, rect)); taken.append(rect)
        history[ident] = {'shown': True, 'offset': ((rect[0]+rect[2])/2-x, (rect[1]+rect[3])/2-y)}
    return sorted(result), history
