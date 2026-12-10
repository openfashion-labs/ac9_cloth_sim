# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare flat-pattern XPBD constraints, conflict-free batches and avatar contacts."""

import numpy as np


def lengths(x):
    return np.linalg.norm(x, axis=-1)


def color(rows, n):
    # Every bit marks a batch that already writes this vertex.
    used = [0] * n
    batches = []
    for i, ids in enumerate(rows.view(np.int32)[:, 0, :]):
        a, b, c, d = ids
        free = ~(used[a] | used[b] | used[c] | used[d])
        bit = free & -free
        k = bit.bit_length() - 1
        if k == len(batches):
            batches.append([])
        batches[k].append(i)
        for j in ids:
            used[j] |= bit
    return np.asarray([j for batch in batches for j in batch], np.intp), [
        len(b) for b in batches
    ]


def make_constraints(x, uv, faces, fp, edges, enabled, names, cfg):
    n = len(x)
    fabric = cfg.get("fabric_pieces", {})
    default = [
        cfg["density"],
        cfg["tri_ke"],
        cfg["tri_ka"],
        cfg.get("tri_ks", cfg["tri_ke"]),
        cfg.get("mi", {}).get("D", 1e-6),
    ]
    materials = np.array(
        [
            [
                fabric.get(name, {}).get(key, value)
                for key, value in zip(("rho", "ku", "kv", "ks", "D"), default)
            ]
            for name in names
        ]
    )
    delta = uv[faces[:, 1:]] - uv[faces[:, :1]]
    u1, v1 = delta[:, 0].T
    u2, v2 = delta[:, 1].T
    det = u1 * v2 - u2 * v1
    if np.any(abs(det) < 1e-14):
        raise ValueError(
            "Pattern contains a degenerate rest triangle. Remesh the affected piece."
        )
    area = abs(det) / 2
    mass = np.zeros(n)
    np.add.at(mass, faces.ravel(), np.repeat(area * materials[fp, 0] / 3, 3))

    tri = np.zeros((len(faces), 5, 4), np.float32)
    tri.view(np.int32)[:, 0] = faces[:, [0, 1, 2, 0]]
    tri[:, 1, :3] = np.column_stack((v1 - v2, v2, -v1)) / det[:, None]
    tri[:, 2, :3] = np.column_stack((u2 - u1, -u2, u1)) / det[:, None]
    tri[:, 3, :3] = 1 / np.maximum(area[:, None] * materials[fp, 1:4], 1e-20)

    # Opposite vertices of an interior edge define a four-point curvature stencil.
    half = np.concatenate(
        [faces[:, perm] for perm in ((0, 1, 2), (1, 2, 0), (2, 0, 1))]
    )
    half[:, :2].sort(axis=1)
    order = np.lexsort((half[:, 1], half[:, 0]))
    half = half[order]
    match = np.flatnonzero((half[1:, :2] == half[:-1, :2]).all(axis=1))
    a, b, c = half[match].T
    d = half[match + 1, 2]
    edge = uv[b] - uv[a]
    le = lengths(edge)
    unit = edge / le[:, None]

    def coordinate(index):
        offset = uv[index] - uv[a]
        return (offset * unit).sum(1) / le, abs(
            offset[:, 0] * unit[:, 1] - offset[:, 1] * unit[:, 0]
        )

    tc, hc = coordinate(c)
    td, hd = coordinate(d)
    wc = hd / (hc + hd)
    wd = 1 - wc
    bend = np.zeros((len(match), 5, 4), np.float32)
    bend.view(np.int32)[:, 0, :] = np.column_stack((a, b, c, d))
    bend[:, 1] = np.column_stack(
        (-wc * (1 - tc) - wd * (1 - td), -wc * tc - wd * td, wc, wd)
    )
    rigidity = materials[fp[order[match] % len(faces)], 4]
    bend[:, 3, 0] = 1 / np.maximum(
        rigidity * le / (hc + hd) * (1 / hc + 1 / hd) ** 2, 1e-20
    )
    bend[:, 3, 3] = 1

    stitch = np.zeros((len(edges), 5, 4), np.float32)
    stitch.view(np.int32)[:, 0] = edges[:, [0, 1, 0, 0]]
    stitch[:, 1, 0] = lengths(x[edges[:, 0]] - x[edges[:, 1]])
    stitch[:, 1, 1] = cfg.get("stitch_rest_mm", 0) / 1000
    stitch[:, 1, 2] = enabled
    stitch[:, 3, 0] = 1 / max(cfg["stitch_ke"], 1e-10)
    stitch[:, 3, 3] = 2
    shell = np.concatenate((tri, bend))
    order, shell_spans = color(shell, n)
    stitch_order, seam_spans = color(stitch, n)
    rows = np.concatenate((shell[order], stitch[stitch_order]))
    stitch_idx = len(shell) + np.argsort(stitch_order)
    inverse_mass = np.divide(1, mass, out=np.zeros(n), where=mass > 0)
    return rows, shell_spans, seam_spans, stitch_idx, inverse_mass


def representatives(edges, n):
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in edges:
        parent[root(a)] = root(b)
    return [root(i) for i in range(n)]


def obstacles(points, faces):
    tri = points[faces]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    valid = lengths(cross) > 1e-15
    faces, tri, cross = faces[valid], tri[valid], cross[valid]
    normals = np.zeros_like(points)
    for j in range(3):
        np.add.at(normals, faces[:, j], cross)
    normals /= np.maximum(lengths(normals)[:, None], 1e-15)
    centers = tri.mean(axis=1)
    nodes, order = [], []

    def build(indices):
        index = len(nodes)
        box = tri[indices]
        node = np.zeros((3, 4), np.float32)
        node[:2, :3] = [box.min(axis=(0, 1)), box.max(axis=(0, 1))]
        nodes.append(node)
        if len(indices) <= 8:
            node.view(np.int32)[2, :2] = [len(order), len(indices)]
            order.extend(indices)
        else:
            axis = np.argmax(np.ptp(centers[indices], axis=0))
            middle = len(indices) // 2
            parts = indices[np.argpartition(centers[indices, axis], middle)]
            build(parts[:middle])
            build(parts[middle:])
        node.view(np.int32)[2, 2] = len(nodes)

    if len(tri):
        build(np.arange(len(tri)))
    obs = np.zeros((len(tri), 6, 4), np.float32)
    obs[:, :3, :3] = tri[order]
    obs[:, 3:, :3] = normals[faces[order]]
    return obs, np.asarray(nodes, np.float32).reshape(-1, 3, 4)
