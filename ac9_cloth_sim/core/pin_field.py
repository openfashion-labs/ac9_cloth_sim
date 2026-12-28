# SPDX-License-Identifier: GPL-3.0-or-later
"""Painted pins held on the pattern (no bpy; a test feature).

A pin painted on the dressed garment (a vertex group, weights 0..1) is kept as a field on the 2D layout: for each
piece with paint, the painted vertices and one ring round them as layout points (mm), their triangles and weights.
The garment's mesh is made again by every run and its vertex numbers change (a piece turned Off and on renumbers
almost all of them), so a weight kept on a vertex number would land on the wrong place; a field on the layout lands
on the same place of the pattern on any mesh of it (a finer mesh, renumbered vertices).

  capture(flat, piece, F, w, names) -> {piece name: {'pts', 'tris', 'w'}}
  resolve(fields, flat, piece, names) -> w (n,)
  springs(w, mass, sink_mm, g) -> ke (n,) N/m per vertex

Softness is how far the garment would sink if all its weight hung on the pin (mm): the same "medium" means the same
on a light and a heavy garment. Three steps measured on a waistband pinned to the skin through a leg swing: firm
0.2 mm, medium 0.4 mm, soft 0.8 mm left the band 0.45, 0.9 and 1.55 mm from its dressed place (user 2026-12-09:
medium by default).
"""
import numpy as np

SINK_MM = {'FIRM': 0.2, 'MEDIUM': 0.4, 'SOFT': 0.8}
DEFAULT_SINK = 'MEDIUM'
KE_MAX = 2000.0          # N/m on one vertex: a small painted spot holding a heavy garment is capped (and said)


FLOOR = 1e-3                              # the least weight a resolved vertex keeps

def capture(flat, piece, F, w, names):
    """Per piece with any weight: the painted vertices and one ring round them, their triangles, their weights."""
    flat, piece, F, w = np.asarray(flat, float), np.asarray(piece), np.asarray(F), np.asarray(w, float)
    out = {}
    for p in np.unique(piece[w > 0]):
        on = (w > 0) & (piece == p)
        fp = F[(piece[F] == p).all(1)]
        ring = on.copy()
        ring[fp[on[fp].any(1)].ravel()] = True            # the weight falls to 0 on the ring
        keep = fp[ring[fp].all(1)]
        idx = np.unique(keep)
        re = -np.ones(len(flat), np.int64)
        re[idx] = np.arange(len(idx))
        out[str(names[int(p)])] = {'pts': flat[idx].round(4).tolist(), 'tris': re[keep].tolist(),
                                   'w': w[idx].round(4).tolist()}
    return out


def _pairs(Q, lo, hi, pad):
    """(point, triangle) numbers of every point inside a triangle's box (lo, hi) grown by pad, by point then triangle.
    The boxes are put in a grid's cells first: every point tried against every triangle took 4 s for a pin painted on
    20,000 vertices (2026-12-25)."""
    none = np.zeros(0, np.int64)
    low = lo.min(0) - pad
    ext = hi.max(0) + pad - low
    near = np.nonzero(((Q >= low) & (Q <= low + ext)).all(1))[0]
    if not len(near):
        return none, none
    size = max(float((hi - lo).mean()) + 2 * pad, float(ext.max()) / 1024, 1e-9)
    n = np.maximum(np.ceil(ext / size).astype(np.int64), 1)

    def cell(p):
        return np.clip(np.floor((p - low) / size).astype(np.int64), 0, n - 1)

    def runs(count):
        """For counts c0, c1, ...: (the run each item is of, its number in the run)."""
        run = np.repeat(np.arange(len(count)), count)
        return run, np.arange(len(run)) - np.repeat(np.cumsum(count) - count, count)
    c0, c1 = cell(lo - pad), cell(hi + pad)
    wide = c1 - c0 + 1
    tri, k = runs(wide.prod(1))
    at = (c0[tri, 1] + k // wide[tri, 0]) * n[0] + c0[tri, 0] + k % wide[tri, 0]
    order = np.argsort(at, kind='stable')                 # in a cell the triangles stay in their order
    at, tri = at[order], tri[order]
    qc = cell(Q[near])
    qc = qc[:, 1] * n[0] + qc[:, 0]
    first = np.searchsorted(at, qc)
    run, k = runs(np.searchsorted(at, qc, 'right') - first)
    qi, tj = near[run], tri[first[run] + k]
    q = Q[qi]
    ok = (q >= lo[tj] - pad).all(1) & (q <= hi[tj] + pad).all(1)
    return qi[ok], tj[ok]


def _first(qi, *keys):
    """Of the pairs, each point's best: the smallest keys (the first key first, then the pairs' order)."""
    order = np.lexsort(tuple(reversed(keys)) + (qi,))
    q = qi[order]
    return order[np.r_[True, q[1:] != q[:-1]]] if len(q) else order


def _locate(Q, P, T):
    """For each point: (triangle, barycentric (3,)) of the field triangle that holds it, or (-1, zeros)."""
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    v0, v1 = b - a, c - a
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    den = np.where(np.abs(den) < 1e-30, 1e-30, den)
    out_t, out_b = np.full(len(Q), -1), np.zeros((len(Q), 3))
    qi, tj = _pairs(Q, P[T].min(1), P[T].max(1), 1e-6)
    v2 = Q[qi] - a[tj]
    d20, d21 = (v2 * v0[tj]).sum(1), (v2 * v1[tj]).sum(1)
    bv = (d11[tj] * d20 - d01[tj] * d21) / den[tj]
    bw = (d00[tj] * d21 - d01[tj] * d20) / den[tj]
    bu = 1 - bv - bw
    m = np.minimum(np.minimum(bu, bv), bw)
    j = _first(qi, -m)
    j = j[m[j] >= -1e-6]
    out_t[qi[j]], out_b[qi[j]] = tj[j], np.clip(np.c_[bu[j], bv[j], bw[j]], 0, 1)
    return out_t, out_b


def _nearest_on_outline(Q, P, T, W, tol):
    """For each point: the weight at the nearest place on the triangles' sides, 0 when that is over tol away."""
    out = np.zeros(len(Q))
    qi, tj = _pairs(Q, P[T].min(1), P[T].max(1), tol)
    if not len(qi):
        return out
    D, V = [], []
    for i0, i1 in ((0, 1), (1, 2), (2, 0)):
        s0 = P[T[tj, i0]]
        e = P[T[tj, i1]] - s0
        t = np.clip(((Q[qi] - s0) * e).sum(1) / np.maximum((e * e).sum(1), 1e-30), 0, 1)
        D.append(((s0 + t[:, None] * e - Q[qi]) ** 2).sum(1))
        V.append((1 - t) * W[T[tj, i0]] + t * W[T[tj, i1]])
    n = len(qi)
    qi, d, v = np.tile(qi, 3), np.concatenate(D), np.concatenate(V)
    j = _first(qi, d, np.repeat(np.arange(3), n))
    j = j[d[j] <= tol ** 2]
    out[qi[j]] = v[j]
    return out


def resolve(fields, flat, piece, names, snap_mm=1e-3):
    """The weights on a mesh of the same pattern (flat in mm). A vertex outside its piece's field gets 0; one on the
    field's outline by rounding (within snap_mm) takes the outline's weight. A piece of the field that is gone is
    left out (missing() names it)."""
    flat, piece = np.asarray(flat, float), np.asarray(piece)
    w = np.zeros(len(flat))
    idx = {str(n): i for i, n in enumerate(names)}
    for name, f in (fields or {}).items():
        if name not in idx or not f.get('tris'):
            continue
        sel = np.nonzero(piece == idx[name])[0]
        P, T, W = np.asarray(f['pts'], float), np.asarray(f['tris'], np.int64), np.asarray(f['w'], float)
        t, bc = _locate(flat[sel], P, T)
        val = np.zeros(len(sel))
        ok = t >= 0
        val[ok] = (bc[ok] * W[T[t[ok]]]).sum(1)
        val[~ok] = _nearest_on_outline(flat[sel[~ok]], P, T, W, snap_mm)
        w[sel] = np.maximum(w[sel], val)
    # below what a field keeps (4 decimals): the rounding of its points, not paint (it spread the paint a ring each
    # time a painted mesh was read and shown again)
    w[w < FLOOR] = 0.0
    return w


def missing(fields, names):
    return sorted(set(fields or {}) - {str(n) for n in names})


def springs(w, mass, sink_mm, g=9.81, ke_max=KE_MAX):
    """N/m per vertex: all the garment's weight on the pin would sink it sink_mm; each vertex's share by its mass x
    weight (a uniform paint on one fabric = by area). Returns (ke, capped count)."""
    w, mass = np.asarray(w, float), np.asarray(mass, float)
    share = mass * w
    if share.sum() <= 0:
        return np.zeros(len(w)), 0
    K = mass.sum() * g / (float(sink_mm) * 0.001)
    ke = K * share / share.sum()
    capped = int((ke > ke_max).sum())
    return np.minimum(ke, ke_max), capped


def sink_mm(step):
    if isinstance(step, (int, float)):
        return float(step)
    return SINK_MM.get(str(step).upper(), SINK_MM[DEFAULT_SINK])
