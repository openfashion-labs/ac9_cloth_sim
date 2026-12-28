# SPDX-License-Identifier: GPL-3.0-or-later
"""dress._layers_met with numpy gives what the loops over every point gave (no Blender: the function is read out of
dress.py and run against the old loops on random garments round a guide)."""
import ast, unittest
from pathlib import Path
import numpy as np

SRC = Path(__file__).resolve().parent.parent / 'dress.py'


def _load():
    tree = ast.parse(SRC.read_text(encoding='utf8'))
    names = {'_layers_met', 'LAYER', 'LAYER_BIN_DEG', 'LAYER_BIN_MM', 'LAYER_MIN_HITS'}
    body = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names)
            or (isinstance(n, ast.Assign) and any(getattr(t, 'id', None) in names for t in n.targets))]
    g = {'np': np}
    exec(compile(ast.Module(body=body, type_ignores=[]), str(SRC), 'exec'), g)
    return g


def _old(g, Xa, Xb, k):
    o, Rm = np.asarray(g['o'], float), np.asarray(g['R'], float)

    def polar(X):
        rel = (np.asarray(X, float) - o) @ Rm.T
        return (np.floor(np.degrees(np.arctan2(rel[:, 1], rel[:, 0])) / k['LAYER_BIN_DEG']).astype(int),
                np.floor(rel[:, 2] / k['LAYER_BIN_MM']).astype(int), np.hypot(rel[:, 0], rel[:, 1]))
    ab, zb, rb = polar(Xb)
    near = {}
    for a_, z_, r_ in zip(ab, zb, rb):
        lo, hi = near.get((a_, z_), (r_, r_))
        near[(a_, z_)] = (min(lo, r_), max(hi, r_))
    aa, za, ra = polar(Xa)
    hits, deeper = 0, []
    for a_, z_, r_ in zip(aa, za, ra):
        m = near.get((a_, z_))
        if m is None:
            continue
        if m[0] - k['LAYER'] < r_ < m[1] + k['LAYER']:
            hits += 1
        else:
            deeper.append(m[0] - r_)
    if hits >= k['LAYER_MIN_HITS']:
        return 'through'
    if deeper and float(np.median(deeper)) >= k['LAYER']:
        return 'inside'
    return None


class LayersMet(unittest.TestCase):
    def test_the_same_answer_as_the_loops(self):
        k = _load(); rng = np.random.default_rng(7)
        guide = {'o': [10.0, -5.0, 900.0], 'R': np.eye(3).tolist()}
        seen = set()
        for trial in range(300):
            def band(n, r, th0, th1, z0, z1):
                th = np.radians(rng.uniform(th0, th1, n)); rr = r + rng.normal(0, 3, n)
                return np.c_[10 + rr * np.cos(th), -5 + rr * np.sin(th), 900 + rng.uniform(z0, z1, n)]
            r_b = rng.uniform(100, 200)
            Xb = band(int(rng.integers(0, 300)), r_b, 0, rng.uniform(10, 200), -100, 100)
            Xa = band(int(rng.integers(0, 300)), r_b + rng.choice([0.0, -20.0, -4.0, 30.0]),
                      rng.uniform(-50, 150), rng.uniform(150, 360), rng.uniform(-150, 0), rng.uniform(0, 150))
            want, got = _old(guide, Xa, Xb, k), k['_layers_met'](guide, Xa, Xb)
            self.assertEqual(want, got, trial); seen.add(want)
        self.assertEqual(seen, {'through', 'inside', None})


if __name__ == '__main__':
    unittest.main()
