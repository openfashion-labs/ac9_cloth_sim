"""solver/nring_gpu.py gives the same tables, byte for byte, as nring_filter's numpy builders: the vertex-triangle and
edge-edge filters (with and without an external exclusion map, and a vertex of high valence) and the edge filter's
symmetric closure. Skipped where warp has no CUDA device."""
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'solver'))
sys.path.insert(0, str(ROOT / 'tests'))
import nring_filter as N                                       # noqa: E402
from native_mesh_prepare import cloth_edges                    # noqa: E402
from test_nring_edge_rows import adjacency                     # noqa: E402


def grid(n, fan=False):
    faces = []
    for y in range(n - 1):
        for x in range(n - 1):
            a = y * n + x
            faces += [(a, a + 1, a + n), (a + 1, a + n + 1, a + n)]
    count = n * n
    if fan:                                   # a vertex of 30 triangles (past the numpy row-width bound)
        c = count
        for i in range(30):
            faces.append((c, count + 1 + i, count + 1 + (i + 1) % 30))
        count += 31
    return np.asarray(faces, np.int64), count


def tri_adjacency(count, faces):
    rows = [[] for _ in range(count)]
    for t, f in enumerate(faces):
        for slot, v in enumerate(f):
            rows[v].extend((t, slot))
    return (np.asarray([x for r in rows for x in r], np.int32),
            np.r_[0, np.cumsum(list(map(len, rows)))].astype(np.int32))


class GpuTablesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import warp as wp
            wp.config.quiet = True
            wp.init()
            if not wp.is_cuda_available():
                raise unittest.SkipTest('no CUDA device')
        except unittest.SkipTest:
            raise
        except Exception:                                      # noqa: BLE001
            raise unittest.SkipTest('warp is not installed here')
        import nring_gpu
        cls.wp, cls.G = wp, nring_gpu

    def same(self, gpu, cpu):
        self.assertEqual(gpu[0].numpy().tobytes(), np.asarray(cpu[0], np.int32).tobytes())
        self.assertEqual(gpu[1].numpy().tobytes(), np.asarray(cpu[1], np.int32).tobytes())

    def test_tables(self):
        for fan in (False, True):
            faces, count = grid(9, fan)
            edges = cloth_edges(faces).astype(np.int64)
            v, o = adjacency(count, edges)
            tv, to = tri_adjacency(count, faces)
            rng = np.random.default_rng(3)
            ext_e = {int(r): set(rng.integers(0, len(edges), 5).tolist()) for r in rng.integers(0, len(edges), 20)}
            ext_v = {int(r): set(rng.integers(0, len(faces), 4).tolist()) for r in rng.integers(0, count, 20)}
            for ext in (None, ext_e):
                N._RING.clear()
                self.same(self.G.edge_edge(edges, v, o, ext, 'cuda:0'), N.edge_edge(count, edges, v, o, ext))
            for ext in (None, ext_v):
                N._RING.clear()
                self.same(self.G.vertex_triangle(count, edges, v, o, tv, to, faces, ext, 'cuda:0'),
                          N.vertex_triangle(count, edges, v, o, tv, to, faces, ext))

    def test_symmetric_closure(self):
        faces, count = grid(9)
        edges = cloth_edges(faces).astype(np.int64)
        v, o = adjacency(count, edges)
        vals, offs = N.edge_edge(count, edges, v, o)
        n = len(offs) - 1
        rows = np.repeat(np.arange(n), np.diff(offs))
        key = np.unique(np.r_[rows * n + vals, vals.astype(np.int64) * n + rows])
        wv = self.wp.array(vals, dtype=self.wp.int32, device='cuda:0')
        wo = self.wp.array(offs, dtype=self.wp.int32, device='cuda:0')
        v2, o2, added = self.G.symmetric(wv, wo, 'cuda:0')
        self.assertEqual(added, len(key) - len(vals))
        self.assertGreater(added, 0)
        self.same((v2, o2), ((key % n), np.r_[0, np.cumsum(np.bincount(key // n, minlength=n))]))

    def test_a_failure_falls_back_to_numpy(self):
        """A GPU table that raises (no memory, a kernel that did not build) is made by numpy, the reason is kept for
        the run log (Fable REVIEW_fable_edit_press5 must 1); the symmetric closure too."""
        import types
        faces, count = grid(6)
        edges = cloth_edges(faces).astype(np.int64)
        v, o = adjacency(count, edges)
        tv, to = tri_adjacency(count, faces)

        class D:
            def _build_vertex_triangle_filter(self, thr, ext, adj):
                raise AssertionError('Newton builder not expected')

            def _build_edge_edge_filter(self, thr, ext, adj):
                raise AssertionError('Newton builder not expected')
        tmc = types.SimpleNamespace(TriMeshCollisionDetector=D)
        N.install(tmc)
        d = D()
        d.device = 'cuda:0'
        d.model = types.SimpleNamespace(particle_count=count,
                                        tri_indices=self.wp.array(faces.astype(np.int32), dtype=self.wp.int32))

        def boom(*a, **k):
            raise MemoryError('out of device memory (a test)')
        saved = (self.G.edge_edge, self.G.vertex_triangle, self.G.symmetric)
        self.G.edge_edge = self.G.vertex_triangle = self.G.symmetric = boom
        try:
            d._build_edge_edge_filter(2, None, (edges, v, o, tv, to))
            N._RING.clear()
            self.same((d.edge_filtering_list, d.edge_filtering_list_offsets), N.edge_edge(count, edges, v, o))
            d._build_vertex_triangle_filter(2, None, (edges, v, o, tv, to))
            info = N.symmetrize_edge_filter(d)
        finally:
            self.G.edge_edge, self.G.vertex_triangle, self.G.symmetric = saved
        N._RING.clear()
        self.same((d.vertex_triangle_filtering_list, d.vertex_triangle_filtering_list_offsets),
                  N.vertex_triangle(count, edges, v, o, tv, to, faces))
        self.assertIn('MemoryError', d._ac9_nring_fallback)
        self.assertGreater(info['added'], 0)

    def test_int32_totals_are_refused(self):
        self.G._fits(self.G.INT32_MAX)
        with self.assertRaises(OverflowError):
            self.G._fits(self.G.INT32_MAX + 1)


if __name__ == '__main__':
    unittest.main()
