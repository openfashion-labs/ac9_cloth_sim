# SPDX-License-Identifier: GPL-3.0-or-later
"""Painted pins kept on the pattern (core/pin_field.py, a test feature; no bpy): the paint read off one mesh lands on
the same place of the pattern on another mesh of it -- the same mesh, renumbered vertices, every triangle split in
four, the piece moved on the layout with its field -- and the springs share the garment's weight as asked.

  python tests/test_pin_field.py   (from the folder holding ac9_cloth_sim, or with it on the path)
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from ac9_cloth_sim.core import pin_field as PF  # noqa: E402


def grid(nx, ny, size, x0=0.0):
    """A square piece on the layout as triangles: (flat mm, triangles)."""
    xs, ys = np.meshgrid(np.linspace(0, size, nx), np.linspace(0, size, ny))
    P = np.stack([xs.ravel() + x0, ys.ravel()], 1)
    T = []
    for j in range(ny - 1):
        for i in range(nx - 1):
            a = j * nx + i
            T += [[a, a + 1, a + nx + 1], [a, a + nx + 1, a + nx]]
    return P, np.array(T)


def garment():
    """Two pieces side by side; paint on the first falls off from a point over 40 mm, a patch on the second."""
    P0, T0 = grid(11, 11, 100.0)
    P1, T1 = grid(6, 6, 50.0, x0=200.0)
    flat = np.concatenate([P0, P1])
    F = np.concatenate([T0, T1 + len(P0)])
    piece = np.r_[np.zeros(len(P0), int), np.ones(len(P1), int)]
    w = np.clip(1 - np.linalg.norm(flat - [30.0, 40.0], axis=1) / 40.0, 0, 1) * (piece == 0)
    w[(piece == 1) & (flat[:, 0] < 225) & (flat[:, 1] < 25)] = 0.5
    return flat, F, piece, w, ['front', 'pocket']


def split4(flat, F, piece, w):
    E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
    Eu, inv = np.unique(E, axis=0, return_inverse=True)
    mid = len(flat) + inv.reshape(3, -1).T
    a, b, c = F.T
    ab, bc, ca = mid.T
    F2 = np.concatenate([np.stack(x, 1) for x in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
    return (np.concatenate([flat, flat[Eu].mean(1)]), F2, np.concatenate([piece, piece[Eu[:, 0]]]),
            np.concatenate([w, w[Eu].mean(1)]))


class PinField(unittest.TestCase):
    def setUp(self):
        self.flat, self.F, self.piece, self.w, self.names = garment()
        self.fields = PF.capture(self.flat, self.piece, self.F, self.w, self.names)

    def test_only_painted_pieces_are_kept(self):
        self.assertEqual(sorted(self.fields), ['front', 'pocket'])
        self.assertLess(len(self.fields['front']['pts']), (self.piece == 0).sum())

    def test_same_mesh(self):
        got = PF.resolve(self.fields, self.flat, self.piece, self.names)
        self.assertLess(np.abs(got - self.w).max(), 1e-4)

    def test_renumbered_vertices(self):
        perm = np.random.default_rng(1).permutation(len(self.flat))
        got = PF.resolve(self.fields, self.flat[perm], self.piece[perm], self.names)
        self.assertLess(np.abs(got - self.w[perm]).max(), 1e-4)

    def test_finer_mesh(self):
        f2, F2, p2, w2 = split4(self.flat, self.F, self.piece, self.w)
        got = PF.resolve(self.fields, f2, p2, self.names)
        self.assertLess(np.abs(got - w2).max(), 1e-4)

    def test_piece_order_changed(self):
        # the run lists the pieces the other way round: fields are found by name, not by number
        got = PF.resolve(self.fields, self.flat, 1 - self.piece, self.names[::-1])
        self.assertLess(np.abs(got - self.w).max(), 1e-4)

    def test_gone_piece_is_named(self):
        self.assertEqual(PF.missing(self.fields, ['front']), ['pocket'])
        got = PF.resolve(self.fields, self.flat[self.piece == 0], self.piece[self.piece == 0], ['front'])
        self.assertLess(np.abs(got - self.w[self.piece == 0]).max(), 1e-4)

    def test_springs_share_the_weight(self):
        mass = np.full(len(self.flat), 0.001)
        ke, capped = PF.springs(self.w, mass, PF.sink_mm('MEDIUM'))
        self.assertEqual(capped, 0)
        # all the garment's weight on the pin sinks it 0.4 mm
        self.assertAlmostEqual(mass.sum() * 9.81 / ke.sum() * 1000, 0.4, places=6)
        self.assertEqual(int((ke > 0).sum()), int((self.w > 0).sum()))

    def test_small_spot_is_capped(self):
        w = np.zeros(len(self.flat)); w[0] = 1
        ke, capped = PF.springs(w, np.full(len(self.flat), 0.1), 0.2)
        self.assertEqual(capped, 1)
        self.assertEqual(ke.max(), PF.KE_MAX)

    def test_steps(self):
        self.assertEqual([PF.sink_mm(s) for s in ('FIRM', 'MEDIUM', 'SOFT')], [0.2, 0.4, 0.8])
        self.assertEqual(PF.DEFAULT_SINK, 'MEDIUM')



def _slow(Q, P, T, W, tol):
    """The weights at Q, every triangle tried for every point (what resolve did before 2026-12-25)."""
    out = np.zeros(len(Q))
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    v0, v1 = b - a, c - a
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    for i, q in enumerate(Q):
        v2 = q - a
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        bv, bw = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
        m = np.minimum(np.minimum(1 - bv - bw, bv), bw)
        j = int(m.argmax())
        if m[j] >= -1e-6:
            out[i] = (np.clip([1 - bv[j] - bw[j], bv[j], bw[j]], 0, 1) * W[T[j]]).sum()
            continue
        best = np.inf
        for s0, s1, i0, i1 in ((a, b, 0, 1), (b, c, 1, 2), (c, a, 2, 0)):
            e = s1 - s0
            t = np.clip(((q - s0) * e).sum(1) / (e * e).sum(1), 0, 1)
            d = ((s0 + t[:, None] * e - q) ** 2).sum(1)
            j = int(d.argmin())
            if d[j] < best:
                best, w = d[j], (1 - t[j]) * W[T[j, i0]] + t[j] * W[T[j, i1]]
        out[i] = w if best <= tol ** 2 else 0.0
    return out


class Search(unittest.TestCase):
    """The search in a grid's cells finds what trying every triangle finds."""

    @staticmethod
    def field(n, dy, jitter, rng):
        g = np.stack(np.meshgrid(np.arange(float(n)), np.arange(float(n))), -1).reshape(-1, 2) * [15.0, dy]
        P = (g + rng.normal(0, jitter, g.shape)).round(4)
        v = np.array([j * n + k for j in range(n - 1) for k in range(n - 1)])
        T = np.r_[np.c_[v, v + 1, v + n + 1], np.c_[v, v + n + 1, v + n]]
        return P, T[rng.random(len(T)) < 0.7], rng.random(len(P)).round(4)

    def test_same_as_every_triangle(self):
        rng = np.random.default_rng(1)
        for dy, jitter in ((15.0, 0.0), (15.0, 2.0), (1.5, 0.1)):
            P, T, W = self.field(12, dy, jitter, rng)
            mid = (P[T[:, 0]] + P[T[:, 1]]) / 2
            Q = np.concatenate([P, mid, mid + rng.normal(0, 5e-4, mid.shape), rng.uniform(-20, 190, (300, 2))])
            got = PF.resolve({'a': {'pts': P.tolist(), 'tris': T.tolist(), 'w': W.tolist()}}, Q, np.zeros(len(Q), int), ['a'])
            want = _slow(Q, P, T, W, 1e-3)
            want[want < PF.FLOOR] = 0.0
            self.assertGreater((want > 0).sum(), 100)
            np.testing.assert_allclose(got, want, atol=1e-9)

    def test_no_wait_on_a_fine_mesh(self):
        """20,000 vertices took 4 s at each press of Paint (user 2026-12-25)."""
        import time
        rng = np.random.default_rng(2)
        P, T, W = self.field(100, 15.0, 1.0, rng)
        Q = rng.uniform(0, 1500, (20000, 2))
        t = time.perf_counter()
        PF.resolve({'a': {'pts': P.tolist(), 'tris': T.tolist(), 'w': W.tolist()}}, Q, np.zeros(len(Q), int), ['a'])
        self.assertLess(time.perf_counter() - t, 1.0)


if __name__ == '__main__':
    unittest.main()
