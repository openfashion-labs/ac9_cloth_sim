# SPDX-License-Identifier: GPL-3.0-or-later
"""Screen-space layout for the selected seam's two lengths and difference."""


def overlaps(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _nearest(candidates, taken, labels):
    """Same minimum as a full search; stop beyond the nearest clear distance."""
    protected = [(a-2,b-2,c+2,d+2) for a,b,c,d in taken]
    candidates.sort(key=lambda q:q[0])
    best = None
    for distance,rank,box in candidates:
        if best is not None and distance > best[0][0]:
            break
        if any(overlaps(box,r) for r in protected):
            continue
        a,b,c,d=box
        covers=sum(a<=x<=c and b<=y<=d for x,y,_,_ in labels)
        score=(distance,covers,rank)
        if best is None or score < best[0]:
            best=(score,box)
    if best is not None:
        return best[1]
    # An overfull viewport still keeps every label; preserve the least-clash fallback.
    options=[]
    for distance,rank,box in candidates:
        a,b,c,d=box
        score=(sum(overlaps(box,r) for r in protected),distance,
               sum(a<=x<=c and b<=y<=d for x,y,_,_ in labels),rank)
        options.append((score,box))
    return min(options,key=lambda q:q[0])[1]


def boxes(labels, viewport, obstacles=(), paired=True):
    """Each (x, y, width, height) has an anchor and a padded size in pixels.
    Preserve clear labels. Mark both ends of a collision for repositioning.
    The same index links every result to its original side, regardless of x order.
    """
    width, height = viewport
    original = [(x - w / 2, y + 2, x + w / 2, y + 2 + h) for x, y, w, h in labels]
    fixed = list(obstacles)
    out = []
    for i, b in enumerate(original):
        outside = b[0] < 0 or b[1] < 0 or b[2] > width or b[3] > height
        collide = any(j != i and overlaps(b, r) for j, r in enumerate(original))
        out.append(None if outside or collide or any(overlaps(b, r) for r in fixed) else b)
    taken = fixed + [b for b in out if b is not None]
    for i, (x, y, w, h) in enumerate(labels):
        if out[i] is not None:
            continue
        # First try to leave the gap between the seam sides clear.
        left, right = x - w - 10, x + 10
        if len(labels) >= 2 and i < 2 and x > labels[1 - i][0]:
            left, right = right, left
        options = []
        base = max(0, min(y + 2, height - h))
        offsets = (0, h + 5, -h - 5, 2 * (h + 5), -2 * (h + 5), 3 * (h + 5), -3 * (h + 5))
        if not paired:
            offsets = (0,) + tuple(sign * k * (h + 5) for k in range(1, 17) for sign in (1, -1))
        for dy in offsets:
            for rank, u in enumerate((left, right, x - w / 2)):
                a = max(0, min(u, width - w))
                b = max(0, min(base + dy, height - h))
                box = (a, b, a + w, b + h)
                if not paired:
                    options.append(((a-original[i][0])**2+(b-original[i][1])**2,rank,box))
                    continue
                clash = sum(overlaps(box, other) for other in taken)
                covers = sum(a <= px <= a + w and b <= py <= b + h for px, py, _, _ in labels)
                score = (clash, covers, abs(dy), rank, abs(a - u))
                options.append((score, box))
        out[i] = min(options, key=lambda pair: pair[0])[1] if paired else _nearest(options,taken,labels)
        taken.append(out[i])
    return out
