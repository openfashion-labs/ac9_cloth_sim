# SPDX-License-Identifier: GPL-3.0-or-later
"""Crossbar subset shared by drawing and picking; sewing pairs and rails stay complete."""
import numpy as np


def rung_mask(points, ids, crossbars, matrix, viewport, selected, spacing=15.0):
    """Keep both ends of each ladder and all picked seams. Walk the longer projected
    edge at each step. A crossed near plane or missing flags leaves that ladder intact."""
    keep = np.ones(len(ids), dtype=bool)
    if crossbars is None or len(crossbars) != len(ids) or not len(ids):
        return keep
    idx = np.flatnonzero(crossbars)
    if not len(idx):
        return keep
    ends = np.asarray(points).reshape(-1, 2, 3)[idx]
    m = np.asarray(matrix)
    h = ends @ m[:, :3].T + m[:, 3]
    front = (h[:, :, 3] > 1e-6).all(axis=1)
    xy = h[:, :, :2] / np.where(front[:, None, None], h[:, :, 3:], 1.) * (np.asarray(viewport) * .5)
    groups = {}
    for i, k in enumerate(idx):
        if ids[k] not in selected:
            groups.setdefault(ids[k], []).append(i)
    for group in groups.values():
        if len(group) <= 2 or not front[group].all():
            continue
        dist = np.linalg.norm(np.diff(xy[group], axis=0), axis=2).max(axis=1)
        if not np.isfinite(dist).all():
            continue
        passed = 0.
        for i, step in zip(group[1:-1], dist):
            passed += step
            if passed >= spacing:
                passed = 0.
            else:
                keep[idx[i]] = False
    return keep
