"""solver/cloth_mesh_arrays.py: add_cloth_mesh into an empty builder from arrays leaves every list the builder keeps
with the same values of the same Python types as Newton's add_cloth_mesh (a grid, a degenerate triangle, a turned and
scaled mesh); a builder with particles already in it, or a call with options it does not cover, is Newton's own."""
from pathlib import Path
import os
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'solver'))


class ClothRows(unittest.TestCase):
    def setUp(self):
        try:
            import warp as wp
            import newton
        except Exception:                                     # noqa: BLE001
            self.skipTest('Newton is not installed here')
        wp.config.quiet = True
        import native_mesh_prepare, cloth_mesh_arrays
        self.wp, self.newton, self.HM, self.CM = wp, newton, native_mesh_prepare, cloth_mesh_arrays
        n = 30
        rng = np.random.default_rng(3)
        xs, ys = np.meshgrid(np.linspace(0, 0.2, n), np.linspace(0, 0.2, n))
        self.X = np.stack([xs.ravel(), 0.5 + 0.01 * rng.standard_normal(n * n), ys.ravel()], 1).astype(np.float32)
        idx = []
        for i in range(n - 1):
            for j in range(n - 1):
                a, b, c, d = i * n + j, i * n + j + 1, (i + 1) * n + j, (i + 1) * n + j + 1
                idx += [a, b, d, a, d, c]
        self.F = idx

    def kw(self, **over):
        wp = self.wp
        kw = dict(pos=wp.vec3(0.0, 0.0, 0.0), rot=wp.quat_identity(), scale=1.0, vel=wp.vec3(0.0, 0.0, 0.0),
                  density=0.14, tri_ke=1e4, tri_ka=1e4, tri_kd=1e-3, edge_ke=1.0, edge_kd=0.0, particle_radius=0.002)
        kw.update(over)
        return kw

    def build(self, fast, X, F, kw, before=None):
        b = self.newton.ModelBuilder()
        if before:
            before(b)
        if fast:
            with self.HM.bulk_cloth_edges(b), self.CM.bulk_cloth_mesh(b):
                b.add_cloth_mesh(vertices=X, indices=list(F), **kw)
        else:
            with self.HM.bulk_cloth_edges(b):
                b.add_cloth_mesh(vertices=X, indices=list(F), **kw)
        return b

    def same(self, X, F, kw, before=None):
        a = self.build(False, X, F, kw, before); b = self.build(True, X, F, kw, before)
        diff = []
        for n in self.CM.LISTS:
            self.CM._same(getattr(b, n), getattr(a, n), n, diff)
        self.assertEqual(diff, [])
        return b

    def test_grid(self):
        b = self.same(self.X, self.F, self.kw())
        self.assertEqual(len(b.tri_indices), len(self.F) // 3)

    def test_degenerate_triangle(self):
        X = self.X.copy(); X[self.F[7]] = X[self.F[6]]
        self.same(X, self.F, self.kw())

    def test_turned_scaled_moved(self):
        wp = self.wp
        self.same(self.X, self.F, self.kw(scale=1.7, pos=wp.vec3(0.1, -0.2, 0.3),
                                          rot=wp.quat_from_axis_angle(wp.vec3(0.3, 1.0, 0.2), 0.7)))

    def test_builder_not_empty_is_newton(self):
        self.same(self.X, self.F, self.kw(), before=lambda b: b.add_particle((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 1.0))

    def test_verify_flag(self):
        os.environ['AC9_VERIFY_CLOTH_MESH'] = '1'
        try:
            self.build(True, self.X, self.F, self.kw())
        finally:
            del os.environ['AC9_VERIFY_CLOTH_MESH']


if __name__ == '__main__':
    unittest.main()
