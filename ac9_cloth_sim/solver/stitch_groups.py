# SPDX-License-Identifier: GPL-3.0-or-later
"""Pairs of cloth points that stitches pull to one point without a stitch between them.

Several layers sewn on one line (a band with two overlapping plackets on it, a corner where four pieces meet) give
groups of 3 or more points that the stitches pull together, directly or through a third piece. Only directly stitched
pairs had their self-contact exempted, so the other pairs of a group were pulled together by the stitches and pushed a
cloth thickness apart by the contact at once, and never came to rest. stitch_group_pairs() lists those other pairs so
the solver can exempt them too.

Pure Python, no warp / newton: tests/test_stitch_groups.py runs it alone.
"""

MAX_GROUP = 64      # a group this big is not layers on one line; leave it as it was (and count it) instead of n^2 pairs


def stitch_group_pairs(edges, skip=None, max_group=MAX_GROUP):
    """edges: (a, b) stitched point pairs. skip(a, b) -> True leaves a stitch out of the grouping.

    Returns (pairs, info): pairs = sorted (i, j), i < j, in a group of 3+ points and not stitched directly;
    info = {'groups_3plus', 'pairs_added', 'largest', 'too_big'}.
    """
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    direct = set()
    for a, b in edges:
        a, b = int(a), int(b)
        direct.add((min(a, b), max(a, b)))
        if skip is not None and skip(a, b):
            continue
        ra, rb = root(a), root(b)
        if ra != rb:
            parent[ra] = rb
    groups = {}
    for x in list(parent):
        groups.setdefault(root(x), []).append(x)
    pairs = []
    n3 = largest = too_big = 0
    for g in groups.values():
        if len(g) < 3:
            continue
        n3 += 1
        largest = max(largest, len(g))
        if len(g) > max_group:
            too_big += 1
            continue
        g = sorted(g)
        for i in range(len(g)):
            for j in range(i + 1, len(g)):
                if (g[i], g[j]) not in direct:
                    pairs.append((g[i], g[j]))
    pairs.sort()
    return pairs, {'groups_3plus': n3, 'pairs_added': len(pairs), 'largest': largest, 'too_big': too_big}
