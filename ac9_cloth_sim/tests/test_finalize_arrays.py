"""solver/finalize_arrays.py: the builder's lists made arrays give what np.asarray gives, a list it cannot take stays
a list, and (with Newton installed) a model finalized from the arrays has the same bytes as one from the lists."""
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'solver'))
import finalize_arrays as FA                                  # noqa: E402


class ToArrayTests(unittest.TestCase):
    def same(self, values, dtype):
        a = FA.to_array(values, dtype)
        b = np.asarray(values)
        self.assertIsNotNone(a)
        self.assertEqual(a.shape, b.shape)
        self.assertTrue(np.array_equal(a, b.astype(dtype)))
        self.assertEqual(a.tobytes(), b.astype(dtype).tobytes())

    def test_rows_of_ints_lists_and_tuples(self):
        self.same([[1, -1, 2, 3], (4, 5, -1, 7)] * 600, np.int64)

    def test_rows_of_rows(self):
        self.same([[[0.1, 2.0], [3.5, -4.25]]] * 1200, np.float64)

    def test_numpy_scalars_and_mixed_floats(self):
        self.same([(np.float64(0.3), np.float64(1e-7), 2.0)] * 1100, np.float64)
        self.same([0.0, np.float64(0.5), 1] * 400, np.float64)

    def test_lists_it_does_not_take(self):
        self.assertIsNone(FA.to_array([[1, 2, 3], [4, 5]] * 600, np.int64))            # ragged
        self.assertIsNone(FA.to_array([[[1, 2], [3]]] * 1100, np.float64))             # ragged inside
        self.assertIsNone(FA.to_array([np.zeros(3)] * 1100, np.float64))               # numpy rows
        self.assertIsNone(FA.to_array([object()] * 1100, np.float64))

    def test_convert_touches_only_long_lists_it_can_take(self):
        class B:
            pass
        b = B()
        b.tri_indices = [[0, 1, 2]] * 2000
        b.edge_indices = [[0, 1, 2]] * 10                     # short: left
        b.tri_poses = [[[1.0, 0.0], [0.0]]] * 2000            # ragged: left
        b.particle_q = [(0.0, 0.0, 0.0)] * 2000               # not named: left
        kept = FA.convert(b)
        self.assertEqual(kept, {'tri_indices': None})            # no list kept unless asked
        self.assertIsInstance(b.tri_indices, np.ndarray)
        self.assertIsInstance(b.edge_indices, list)
        self.assertIsInstance(b.tri_poses, list)
        self.assertIsInstance(b.particle_q, list)


class ModelBytesTests(unittest.TestCase):
    def test_a_cloth_model_is_the_same(self):
        try:
            import warp as wp
            import newton
        except Exception:                                     # noqa: BLE001
            self.skipTest('Newton is not installed here')
        wp.config.quiet = True
        n = 40
        xs, ys = np.meshgrid(np.linspace(0, 0.2, n), np.linspace(0, 0.2, n))
        verts = [wp.vec3(float(x), 0.5, float(y)) for x, y in zip(xs.ravel(), ys.ravel())]
        idx = []
        for i in range(n - 1):
            for j in range(n - 1):
                a, b, c, d = i * n + j, i * n + j + 1, (i + 1) * n + j, (i + 1) * n + j + 1
                idx += [a, b, d, a, d, c]

        def build():
            bld = newton.ModelBuilder()
            bld.add_cloth_mesh(pos=wp.vec3(0.0, 0.0, 0.0), rot=wp.quat_identity(), scale=1.0,
                               vel=wp.vec3(0.0, 0.0, 0.0), vertices=verts, indices=idx, density=0.1,
                               tri_ke=280.0, tri_ka=280.0, tri_kd=0.001, edge_ke=1e-4, edge_kd=1e-8)
            return bld
        with wp.ScopedDevice('cpu'):
            plain = build().finalize()
            plain2 = FA.model_arrays(build().finalize())
            p1 = FA.model_arrays(plain)
            self.assertLessEqual({k for k in p1 if p1[k] != plain2[k]}, FA.UNSTABLE)   # only what finalize leaves unwritten
            bld = build()
            kept = FA.convert(bld, keep=True)
            self.assertIn('tri_indices', kept)
            self.assertIn('edge_indices', kept)
            fast = bld.finalize()
            a, b = FA.model_arrays(plain), FA.model_arrays(fast)
            self.assertEqual(sorted(a), sorted(b))
            self.assertEqual([k for k in a if a[k] != b[k] and k not in FA.UNSTABLE], [])
            self.assertEqual(FA.check(bld, kept, fast), [])


if __name__ == '__main__':
    unittest.main()
