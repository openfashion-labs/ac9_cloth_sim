# SPDX-License-Identifier: GPL-3.0-or-later
"""The mesher's faster points_in_polygon, _lay and the force sum in _relax give the very same bits as the ones they
replaced (kept here as the reference): a piece's mesh, and so the cache and the results made before, do not move."""
import importlib.util
import os
import sys
import types
import unittest

import numpy as np

_ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_pkg = types.ModuleType('_pb_pkg'); _pkg.__path__ = [_ADDON]; sys.modules['_pb_pkg'] = _pkg
_core = types.ModuleType('_pb_pkg.core'); _core.__path__ = [os.path.join(_ADDON, 'core')]; sys.modules['_pb_pkg.core'] = _core
_spec = importlib.util.spec_from_file_location('_pb_pkg.core.pattern_build', os.path.join(_ADDON, 'core', 'pattern_build.py'))
PB = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(PB)


def pip_ref(Q, P):
    Q = np.asarray(Q, float)
    A, B = P, np.roll(P, -1, 0)
    inside = np.zeros(len(Q), bool)
    for k in range(0, len(Q), 4096):
        q = Q[k:k + 4096]
        ya, yb = A[None, :, 1], B[None, :, 1]
        cond = (ya > q[:, None, 1]) != (yb > q[:, None, 1])
        with np.errstate(divide='ignore', invalid='ignore'):
            xint = A[None, :, 0] + (q[:, None, 1] - ya) * (B[None, :, 0] - A[None, :, 0]) / (yb - ya)
        inside[k:k + 4096] = (cond & (q[:, None, 0] < xint)).sum(1) % 2 == 1
    return inside


def lay_ref(cand, fixed, gap, gap_fixed=None):
    gf = gap if gap_fixed is None else gap_fixed
    out = []
    cell = {}
    for q in fixed:
        cell.setdefault((int(np.floor(q[0] / gap)), int(np.floor(q[1] / gap))), []).append((q, gf * gf))
    g2 = gap * gap
    for q in cand:
        cx, cy = int(np.floor(q[0] / gap)), int(np.floor(q[1] / gap))
        ok = True
        for ax in (cx - 1, cx, cx + 1):
            for ay in (cy - 1, cy, cy + 1):
                for r, lim in cell.get((ax, ay), ()):
                    if (r[0] - q[0]) ** 2 + (r[1] - q[1]) ** 2 < lim:
                        ok = False
                        break
                if not ok:
                    break
            if not ok:
                break
        if ok:
            out.append(q)
            cell.setdefault((cx, cy), []).append((q, g2))
    return np.asarray(out).reshape(-1, 2)


def blob(rng, n, r=100.0):
    t = np.sort(rng.uniform(0, 2 * np.pi, n))
    rad = r * (1 + 0.3 * np.sin(5 * t) + 0.05 * rng.standard_normal(n))
    return np.c_[rad * np.cos(t), rad * np.sin(t)]


class SameBits(unittest.TestCase):
    def test_points_in_polygon(self):
        rng = np.random.default_rng(3)
        for n in (3, 4, 40, 700):
            P = blob(rng, n)
            P = np.r_[P, P[:1] + 0.0]                 # a repeated vertex: an edge of no height
            Q = rng.uniform(-150, 150, (20000, 2))
            Q[:50] = P[:50 % len(P)].repeat(1, 0)[:50] if len(P) >= 50 else Q[:50]
            Q[50:60, 1] = P[0, 1]                     # on a vertex's row
            np.testing.assert_array_equal(PB.points_in_polygon(Q, P), pip_ref(Q, P))
        sq = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)
        grid = np.stack(np.meshgrid(np.arange(-1, 11.5, 0.5), np.arange(-1, 11.5, 0.5)), -1).reshape(-1, 2)
        np.testing.assert_array_equal(PB.points_in_polygon(grid, sq), pip_ref(grid, sq))
        self.assertEqual(len(PB.points_in_polygon(np.zeros((0, 2)), sq)), 0)

    def test_lay(self):
        rng = np.random.default_rng(5)
        for gap, gf in ((3.0, None), (2.7, 1.5), (np.float64(6.0) * 0.85, np.float64(3.0))):
            cand = rng.uniform(-50, 50, (4000, 2))
            fixed = rng.uniform(-50, 50, (300, 2))
            a, b = PB._lay(cand, fixed, gap, gf), lay_ref(cand, fixed, gap, gf)
            self.assertEqual(a.shape, b.shape)
            self.assertEqual(a.tobytes(), b.tobytes())
        self.assertEqual(PB._lay(np.zeros((0, 2)), np.zeros((0, 2)), 1.0).shape, (0, 2))

    def test_force_sum(self):
        rng = np.random.default_rng(7)
        P = rng.uniform(0, 30, (500, 2))
        I, J = PB._pairs(P, 4.0)
        u = rng.standard_normal((len(I), 2))
        F = np.zeros_like(P); np.add.at(F, I, u); np.add.at(F, J, -u)
        IJ = np.concatenate([I, J])
        G = np.stack([np.bincount(IJ, np.concatenate([u[:, c], -u[:, c]]), len(P)) for c in (0, 1)], 1)
        self.assertEqual(F.tobytes(), G.tobytes())


if __name__ == '__main__':
    unittest.main()
