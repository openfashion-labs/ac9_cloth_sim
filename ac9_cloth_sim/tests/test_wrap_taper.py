# SPDX-License-Identifier: GPL-3.0-or-later
"""blender -b --factory-startup --python tests/test_wrap_taper.py -- <package parent> <result.json>

Wrap / Wrap, Bottom on an open placed piece (body_axes.wrap_open): never stretched (every edge as long as on the
pattern), the anchor on the guide, 100 % and the same below exactly as before, 0 % flat, the Place preview the same
points as the start shape, and a long skirt's front and back clear of each other at the hem with less wrap below."""
import json
import sys
import unittest

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import numpy as np
import ac9_cloth_sim  # noqa: F401
from ac9_cloth_sim import dress as D, overlay as OV
from ac9_cloth_sim.core import body_axes as BA

RESULT = {}


def guide(r=150.0):
    return {'R': np.eye(3), 'o': np.zeros(3), 'r': r}


def trapezoid(top, bottom, height, step=5.0):
    """Grid points and edges of a skirt panel: `top` wide at y = height, `bottom` wide at y = 0, centered on x = 0."""
    ny = int(np.ceil(height / step)) + 1
    nx = int(np.ceil(max(top, bottom) / step)) + 1
    V, idx = [], {}
    for j in range(ny):
        y = height * j / (ny - 1)
        w = bottom + (top - bottom) * y / height
        for i in range(nx):
            idx[(i, j)] = len(V)
            V.append((w * (i / (nx - 1) - 0.5), y))
    E = [(idx[(i, j)], idx[(i + 1, j)]) for j in range(ny) for i in range(nx - 1)]
    E += [(idx[(i, j)], idx[(i, j + 1)]) for j in range(ny - 1) for i in range(nx)]
    E += [(idx[(i, j)], idx[(i + 1, j + 1)]) for j in range(ny - 1) for i in range(nx - 1)]
    return np.array(V, float), np.array(E, int)


def ratios(P, X, E):
    return np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1) / np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1)


class WrapTaper(unittest.TestCase):
    def test_plain_is_as_before(self):
        rng = np.random.default_rng(3)
        worst = 0.0
        for _ in range(50):
            q, _r = np.linalg.qr(rng.normal(size=(3, 3)))
            g = {'R': q, 'o': rng.normal(size=3) * 100, 'r': 80.0}
            P = np.c_[rng.uniform(0, 400, 200), rng.uniform(0, 300, 200)]
            a = np.array([200.0, 250.0])
            th, h, r, tl = rng.uniform(-180, 180), rng.uniform(-200, 200), rng.uniform(60, 200), rng.uniform(-90, 90)
            for w in (None, (1.0, None), (1.0, 1.0)):
                worst = max(worst, float(np.abs(D._wrap(g, P, a, th, h, r, tl, w, (0., 1.))
                                                - D._lay_round(g, P, a, th, h, max(r, D._min_radius(P)),
                                                               max(r, D._min_radius(P)), tl)).max()))
        RESULT['plain_worst_mm'] = worst
        self.assertEqual(worst, 0.0)

    def test_never_stretched_and_anchor_on_guide(self):
        g = guide()
        P, E = trapezoid(360, 700, 900)
        a = np.array([0.0, 880.0])
        worst_hi, worst_lo = 0.0, 1.0
        for wt, wb in ((1.0, 0.3), (1.0, 0.0), (0.6, 0.6), (0.6, 0.2), (0.2, 0.8), (0.0, 0.0), (0.5, None)):
            X = D._wrap(g, P, a, 90.0, 300.0, 150.0, 0.0, (wt, wb), BA.rows_of(P - a))
            k = ratios(P, X, E)
            worst_hi, worst_lo = max(worst_hi, float(k.max())), min(worst_lo, float(k.min()))
            rows = BA.rows_of(P - a)
            top = np.array([[a[0], a[1] + rows[1]]])
            T = D._wrap(g, top, a, 90.0, 300.0, 150.0, 0.0, (wt, wb), rows)[0]
            # the top row's center on the guide at theta (a cylinder: the anchor too, at its height)
            self.assertLess(abs(float(np.hypot(T[0], T[1])) - 150.0), 1e-6)
            self.assertAlmostEqual(float(np.degrees(np.arctan2(T[1], T[0]))), 90.0, places=6)
            A = D._wrap(g, a[None], a, 90.0, 300.0, 150.0, 0.0, (wt, wb), rows)[0]
            self.assertAlmostEqual(float(A[2]), 300.0 if (wb is None or wb == wt) else float(A[2]), places=6)
            if wt == 1.0:
                # top at 100 %: nothing nearer the guide's axis than the guide (a skirt's waist kept out of the body)
                self.assertGreater(float(np.hypot(X[:, 0], X[:, 1]).min()), 150.0 - 1e-6)
        RESULT['edge_ratio_max'] = worst_hi
        RESULT['edge_ratio_min'] = worst_lo
        self.assertLess(worst_hi, 1.0 + 1e-9)          # a chord on a bent surface is never longer than on the flat
        self.assertGreater(worst_lo, 0.998)             # nor shorter than the bend over one 5 mm grid step

    def test_flat_and_cylinder(self):
        g = guide()
        P, _E = trapezoid(300, 500, 600)
        a = np.array([0.0, 600.0])
        X = D._wrap(g, P, a, 0.0, 0.0, 150.0, 0.0, (0.0, 0.0), BA.rows_of(P - a))
        self.assertLess(float(np.abs(X[:, 0] - 150.0).max()), 1e-9)       # on the plane touching the guide
        X = D._wrap(g, P, a, 0.0, 0.0, 150.0, 0.0, (0.5, None), BA.rows_of(P - a))
        d = np.hypot(X[:, 0] - (150.0 - 300.0), X[:, 1])                  # round an axis 300 mm in from the anchor
        self.assertLess(float(np.abs(d - 300.0).max()), 1e-6)

    def test_bottom_clamped(self):
        Rt, Rb, s, clamped = BA.wrap_radii_at(150.0, 1.0, 0.0, (-900.0, 0.0))
        RESULT['clamp_bottom_pct'] = 150.0 / Rb * 100
        self.assertTrue(clamped)
        self.assertAlmostEqual(s, BA.WRAP_MAX_SLOPE)

    def test_preview_is_start(self):
        g = guide()
        P, _E = trapezoid(360, 700, 900, step=20.0)
        a = [0.0, 880.0]
        pl = {'guide': 'torso', 'anchor': a, 'theta': 90.0, 'h': 300.0, 'wrap': 0.9, 'wrap_b': 0.35}
        spec = {'guides': {'torso': g}, 'placement': {'p': pl}}
        r = max(150.0, D._min_radius(P))
        X1 = D._wrap(g, P, a, 90.0, 300.0, r, 0.0, BA.wrap_of(pl), BA.rows_of(P - np.asarray(a)))
        X2 = OV.laid_mm(spec, pl, P[::7], r, P)
        self.assertLess(float(np.abs(X1[::7] - X2).max()), 1e-9)

    def test_fit_to_pattern(self):
        # a flared skirt's panel: arcs of radius 1000 (waist) and 1600 (hem) round one point, +-0.3 rad
        Ya = 2000.0
        t = np.linspace(-0.3, 0.3, 61)
        waist = np.c_[1000 * np.sin(t), Ya - 1000 * np.cos(t)]
        hem = np.c_[1600 * np.sin(t), Ya - 1600 * np.cos(t)][::-1]
        B = np.vstack([waist, hem])
        a = np.array([0.0, Ya - 1300.0])
        Q = B - a
        wb = BA.fit_bottom(Q, 1.0)
        lo, hi = BA.rows_of(Q)
        want = (Ya - a[1] - hi) / (Ya - a[1] - lo)
        RESULT['fit_fan'] = [round(wb, 4), round(want, 4)]
        self.assertAlmostEqual(wb, want, delta=0.005)
        X = BA.wrap_open(guide(), waist - a, 90.0, 0.0, 150.0, 1.0, wb, (lo, hi))
        RESULT['fit_waist_spread_mm'] = round(float(np.ptp(X[:, 2])), 3)
        self.assertLess(float(np.ptp(X[:, 2])), 1.0)              # the waist level (100 %: 41 mm)
        # straight tops stay a cylinder (the same as Wrap)
        P, _E = trapezoid(360, 700, 900, step=20.0)
        Bt = np.array([[-350, 0], [350, 0], [180, 900], [-180, 900]], float)
        self.assertEqual(BA.fit_bottom(Bt - [0, 450], 0.8), 0.8)
        self.assertEqual(BA.fit_bottom(np.array([[0, 0], [400, 0], [400, 50], [0, 50]], float), 1.0), 1.0)

    def test_skirt_hem_clear(self):
        # front and back panels (360 at the waist, 700 at the hem, 900 long) facing each other round a 150 mm guide
        g = guide()
        P, _E = trapezoid(360, 700, 900, step=10.0)
        a = np.array([0.0, 880.0])
        rows = BA.rows_of(P - a)
        res = {}
        for wb in (1.0, 0.6, 0.35):
            F = D._wrap(g, P, a, -90.0, 300.0, 150.0, 0.0, (1.0, wb), rows)
            B = D._wrap(g, P, a, 90.0, 300.0, 150.0, 0.0, (1.0, wb), rows)
            res[wb] = D._layers_met(g, F, B)
        RESULT['hem'] = {str(k): v for k, v in res.items()}
        self.assertEqual(res[1.0], 'through')
        self.assertIsNone(res[0.35])


if __name__ == '__main__':
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(WrapTaper))
    RESULT['ok'] = r.wasSuccessful()
    with open(args[1], 'w', encoding='utf-8') as f:
        json.dump(RESULT, f)
