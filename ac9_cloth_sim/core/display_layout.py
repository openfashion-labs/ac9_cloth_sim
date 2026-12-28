# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only coordinates between an authored pattern and a displayed material mesh.

Edge identity precedes geometric coincidence: a symmetric outline can turn in
place without changing its occupied region. No cloth positions are changed.
"""
import numpy as np
from . import spec as S
from . import material_frame as MF


def side_points(spec, side, outlines, count):
    """Sample the directed boundary itself, without cutting across its corners."""
    if 'line' in side:
        return S.resample(S.side_polyline(spec, side, outlines, step=2.), count)
    ol = outlines[side['piece']]
    return ol.at(ol.s_of(*side['from']) + np.linspace(0., ol.span(side), count))


class LayoutMap:
    def __init__(self, current, saved, tolerance=0.001):
        self.current, self.saved = S.Outline(current), S.Outline(saved)
        self.rings = ([self.current.B] + [ring for _, ring in S.holes(current)],
                      [self.saved.B] + [ring for _, ring in S.holes(saved)])
        self.tolerance = tolerance
        self.rigid = None
        self.material = False
        self._coverage = {}
        # Editor commits persist this reference before changing geometry. It
        # identifies material coordinates independently of edge subdivisions and
        # mesh numbering; the caller must still verify the displayed surface.
        # A conflicting or damaged reference is authoritative: never fall back
        # to a geometric fit that could attach to a different material.
        if MF.KEY in current or MF.KEY in saved:
            self.material = True
            try:
                mapping = MF.correspondence(saved, current)
            except (MF.MaterialReferenceError, KeyError, TypeError, ValueError):
                return
            if mapping is not None:
                r, shift = mapping[0].T, mapping[1]
                # A frame records whole-piece organization, not a local dart
                # rotation or a shape transfer. Until 3D synchronization publishes
                # the edited surface, only an unchanged material domain is proven.
                new_rings = [ring @ r + shift for ring in self.rings[0]]
                old_rings = self.rings[1]
                if _same_domains(new_rings, old_rings, max(tolerance, MF.ATOL_MM)):
                    self.rigid = r, shift
            return
        a, b = self.current, self.saved
        if a.order != b.order or len(set(a.order)) != len(a.order):
            return
        new, old = [], []
        for eid in a.order:
            na, la, pa = a.edges[eid]
            nb, lb, pb = b.edges[eid]
            if min(la, lb) <= 1e-9:
                return
            def fractions(p, length):
                return np.r_[0., np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))] / length
            t = np.unique(np.r_[fractions(pa, la), fractions(pb, lb)])
            new.append(a.at(na + t * la))
            old.append(b.at(nb + t * lb))
        new, old = np.vstack(new), np.vstack(old)
        cn, co = new.mean(0), old.mean(0)
        if np.linalg.matrix_rank(new-cn) < 2 or np.linalg.matrix_rank(old-co) < 2:
            return
        u, _, vt = np.linalg.svd((new-cn).T @ (old-co))
        r = u @ vt
        if np.linalg.det(r) < 0:
            u[:, -1] *= -1
            r = u @ vt
        shift = co-cn @ r
        if np.linalg.norm(new @ r + shift-old, axis=1).max() <= tolerance:
            hn = {it['id']: it for it in current.get('internals', []) if it.get('hole')}
            ho = {it['id']: it for it in saved.get('internals', []) if it.get('hole')}
            if hn.keys() != ho.keys():
                return
            for lid in hn:
                p, q = np.asarray(hn[lid]['pts'], float), np.asarray(ho[lid]['pts'], float)
                count = max(len(p), len(q), 32)
                if np.linalg.norm(S.resample(p, count) @ r + shift-S.resample(q, count), axis=1).max() > tolerance:
                    return
            self.rigid = r, shift

    def points(self, points):
        """Current queries in saved material coordinates; None without evidence.

        A nonrigid edit only has a proven map on the same directed authored
        edges. Interior locations require an explicit map, never a nearest
        triangle in an unrelated coordinate frame.
        """
        q = np.asarray(points, float)
        if q.ndim != 2 or q.shape[1] != 2 or not np.isfinite(q).all():
            return None
        if self.rigid is not None:
            r, shift = self.rigid
            return q @ r + shift
        if self.material:
            return None
        a, b = self.current, self.saved
        if a.order != b.order:
            return None
        result, distance = np.zeros_like(q), np.full(len(q), np.inf)
        for eid in a.order:
            s0, length, p = a.edges[eid]
            if eid not in b.edges or length <= 1e-9:
                return None
            cum = np.r_[0., np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
            for i, (v, w) in enumerate(zip(p[:-1], p[1:])):
                d = w-v
                t = np.clip((q-v) @ d / max(float(d@d), 1e-18), 0., 1.)
                dist = np.linalg.norm(q-(v+t[:, None]*d), axis=1)
                better = dist < distance
                f = (cum[i]+t*np.linalg.norm(d))/length
                bs, bl, _ = b.edges[eid]
                result[better] = b.at(bs+f[better]*bl)
                distance[better] = dist[better]
        return result if (distance <= self.tolerance).all() else None

    def covered(self, current, saved, connected=False):
        """Both material domains must contain the query, including between samples.

        Mesh proximity is not a domain test: it can bridge a small hole or
        silently clamp newly added material onto the old boundary.
        """
        # Untracked documents keep their existing verified mesh-coverage rules.
        # Tight authored-domain checks belong to the recorded-material path;
        # imported legacy polylines may approximate their boundary differently.
        if not self.material:
            return True
        key = (np.asarray(current, float).tobytes(), np.asarray(saved, float).tobytes(), connected)
        if key not in self._coverage:
            if len(self._coverage) >= 64:
                self._coverage.clear()
            self._coverage[key] = all(_covered_domain(q, rings, max(self.tolerance, MF.ATOL_MM), connected)
                                      for q, rings in zip((current, saved), self.rings))
        return self._coverage[key]


def _same_ring(a, b, tolerance):
    """Compare directed closed paths under an already proven material frame."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    aa, bb = np.vstack([a, a[:1]]), np.vstack([b, b[:1]])
    ca = np.r_[0., np.cumsum(np.linalg.norm(np.diff(aa, axis=0), axis=1))]
    cb = np.r_[0., np.cumsum(np.linalg.norm(np.diff(bb, axis=0), axis=1))]
    if min(ca[-1], cb[-1]) <= tolerance or abs(ca[-1] - cb[-1]) > tolerance:
        return False
    d = np.diff(bb, axis=0)
    t = np.clip(((a[0] - b) * d).sum(1) / np.maximum((d * d).sum(1), 1e-18), 0., 1.)
    distances = np.linalg.norm(b + t[:, None] * d - a[0], axis=1)
    j = int(distances.argmin())
    if distances[j] > tolerance:
        return False
    offset = cb[j] + t[j] * (cb[j + 1] - cb[j])
    fractions = np.unique(np.r_[ca / ca[-1], ((cb - offset) % cb[-1]) / cb[-1]])
    fractions = np.unique(np.r_[fractions, (fractions[:-1] + fractions[1:]) * .5])
    p = np.stack([np.interp(fractions * ca[-1], ca, aa[:, k]) for k in (0, 1)], axis=1)
    q = np.stack([np.interp((offset + fractions * cb[-1]) % cb[-1], cb, bb[:, k]) for k in (0, 1)], axis=1)
    return bool((np.linalg.norm(p - q, axis=1) <= tolerance).all())


def _same_domains(current, saved, tolerance):
    if len(current) != len(saved) or not _same_ring(current[0], saved[0], tolerance):
        return False
    unused = list(saved[1:])
    for ring in current[1:]:
        matches = [i for i, other in enumerate(unused) if _same_ring(ring, other, tolerance)]
        if len(matches) != 1:
            return False
        unused.pop(matches[0])
    return not unused


def _covered_domain(points, rings, tolerance, connected):
    from .pattern_build import points_in_polygon, dist_to_ring
    q = np.asarray(points, float)
    def inside(p):
        valid = points_in_polygon(p, rings[0]) | (dist_to_ring(p, rings[0]) <= tolerance)
        for ring in rings[1:]:
            valid &= ~points_in_polygon(p, ring) | (dist_to_ring(p, ring) <= tolerance)
        return bool(valid.all())
    if not inside(q):
        return False
    if not connected or len(q) < 2:
        return True
    a = np.vstack(rings)
    e = np.vstack([np.roll(ring, -1, axis=0) - ring for ring in rings])
    def cross(u, v):
        return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    for start, end in zip(q[:-1], q[1:]):
        d = end - start
        den = cross(d, e)
        mask = np.abs(den) > 1e-12
        t = cross(a[mask] - start, e[mask]) / den[mask]
        u = cross(a[mask] - start, d) / den[mask]
        hits = t[(t > 0) & (t < 1) & (u >= 0) & (u <= 1)]
        cuts = np.unique(np.r_[0., hits, 1.])
        mid = start + ((cuts[:-1] + cuts[1:]) * .5)[:, None] * d
        if not inside(mid):
            return False
    return True


def rim_edges(T):
    """The edges of triangles T used by one triangle only (k x 2, each row low-high, rows in order): what
    np.unique(sorted edges, axis=0) with a count of 1 gives, by one int64 key per edge (5x faster: the row-wise unique
    was 0.2 s of a press's first draw on a 49k-point garment, 2026-12-20)."""
    T = np.asarray(T, np.int64)
    if not len(T):
        return np.zeros((0, 2), np.int64)
    E = np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    m = int(E.max()) + 1
    key, counts = np.unique(E[:, 0] * m + E[:, 1], return_counts=True)
    key = key[counts == 1]
    return np.stack([key // m, key % m], 1)
