"""The final edge-edge filter is symmetric (2026-12-02): Newton's n-ring rows leave out an edge whose opposite vertex is
the row edge's endpoint, one side only; symmetrize_edge_filter puts the mirror entry in, so no contact is listed from one
edge only (the force goes to the listing edge alone)."""
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'solver'))
import nring_filter as N
from native_mesh_prepare import cloth_edges
from test_nring_edge_rows import adjacency


class _Det:
    device = 'cpu'


def _rows(vals, offs):
    return {(r, int(g)) for r in range(len(offs) - 1) for g in vals[offs[r]:offs[r + 1]]}


class EdgeFilterSymmetricTests(unittest.TestCase):
    def setUp(self):
        import warp as wp
        wp.init()
        self.wp = wp
        faces = []
        for y in range(4):
            for x in range(4):
                a = y * 5 + x
                faces.extend(((a, a + 1, a + 5), (a + 1, a + 6, a + 5)))
        self.edges = cloth_edges(faces).astype(np.int64)
        self.v, self.o = adjacency(25, self.edges)

    def _det(self, extra=None):
        flat, offs = N.edge_edge(25, self.edges, self.v, self.o, extra)
        d = _Det()
        d.edge_filtering_list = self.wp.array(flat, dtype=self.wp.int32, device='cpu')
        d.edge_filtering_list_offsets = self.wp.array(offs, dtype=self.wp.int32, device='cpu')
        return d, _rows(flat, offs)

    def test_newton_rows_are_one_sided_and_become_symmetric(self):
        d, before = self._det()
        one_sided = {(a, b) for a, b in before if (b, a) not in before}
        self.assertTrue(one_sided)                       # the defect this guards against is in the input
        for a, b in one_sided:                           # every one: a's opposite vertex is an endpoint of b
            self.assertTrue(set(self.edges[b, 2:]) & set(self.edges[a, :2]))
        info = N.symmetrize_edge_filter(d)
        after = _rows(d.edge_filtering_list.numpy(), d.edge_filtering_list_offsets.numpy())
        self.assertEqual(after, before | {(b, a) for a, b in before})
        self.assertEqual(info['added'], len(one_sided))
        self.assertEqual(info['entries'], len(after))
        offs = d.edge_filtering_list_offsets.numpy(); vals = d.edge_filtering_list.numpy()
        for r in range(len(offs) - 1):                   # rows stay sorted (the detector scans them in order)
            self.assertTrue(np.all(np.diff(vals[offs[r]:offs[r + 1]]) > 0))

    def test_after_fold_restore_stays_symmetric(self):
        """restore_fold_contacts (one-layer fold) runs first; symmetrize after it must not put back a pair the fold
        took out: the fold's pairs collide from both sides (design review 2026-12-02)."""
        d, _ = self._det()
        model = type('M', (), {})()
        model.particle_count = 25
        tri = []
        for y in range(4):
            for x in range(4):
                a = y * 5 + x
                tri.extend(((a, a + 1, a + 5), (a + 1, a + 6, a + 5)))
        model.tri_indices = self.wp.array(np.asarray(tri, np.int32), dtype=self.wp.int32, device='cpu')
        model.edge_indices = self.wp.array(self.edges.astype(np.int32), dtype=self.wp.int32, device='cpu')
        d.model = model
        d.vertex_triangle_filtering_list = None; d.vertex_triangle_filtering_list_offsets = None
        bound = np.array([v % 5 >= 2 for v in range(25)])            # the folded side: columns 2-4
        pieces = np.zeros(25, int)
        report = N.restore_fold_contacts(d, bound, pieces)
        self.assertGreater(report['edge_edge_restored'], 0)
        N.symmetrize_edge_filter(d)
        after = _rows(d.edge_filtering_list.numpy(), d.edge_filtering_list_offsets.numpy())
        self.assertEqual(after, {(b, a) for a, b in after})
        e = self.edges[:, 2:]
        for a, b in after:                                            # no pair across the fold, either way
            self.assertEqual(bound[e[a]].any(), bound[e[b]].any())

    def test_again_adds_nothing(self):
        d, _ = self._det({0: {len(self.edges) - 1}})
        N.symmetrize_edge_filter(d)
        self.assertEqual(N.symmetrize_edge_filter(d)['added'], 0)

    def test_no_filter(self):
        d = _Det(); d.edge_filtering_list = None; d.edge_filtering_list_offsets = None
        self.assertEqual(N.symmetrize_edge_filter(d)['added'], 0)


if __name__ == '__main__':
    unittest.main()
