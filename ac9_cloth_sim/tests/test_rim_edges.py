# SPDX-License-Identifier: GPL-3.0-or-later
"""core/display_layout.rim_edges (Blender not needed): the same rows, in the same order, as the row-wise np.unique it
replaced in overlay._display_layouts."""
import os, sys, unittest
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import display_layout as DL


def _old(T):
    E = np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    E, counts = np.unique(E, axis=0, return_counts=True)
    return E[counts == 1]


class RimEdges(unittest.TestCase):
    def test_a_grid_and_random_meshes_match_the_row_wise_unique(self):
        n = 40; ii, jj = np.meshgrid(np.arange(n - 1), np.arange(n - 1)); v = (ii * n + jj).ravel()
        grid = np.concatenate([np.stack([v, v + 1, v + n], 1), np.stack([v + 1, v + n + 1, v + n], 1)])
        rng = np.random.default_rng(3)
        for T in (grid, grid[rng.permutation(len(grid))][: len(grid) // 2], rng.integers(0, 500, (900, 3)),
                  np.array([[0, 1, 2]]), np.array([[5, 3, 4], [3, 4, 6]])):
            got = DL.rim_edges(T)
            self.assertTrue(np.array_equal(got, _old(T)), T[:3])

    def test_no_triangles(self):
        self.assertEqual(DL.rim_edges(np.zeros((0, 3), int)).shape, (0, 2))


if __name__ == '__main__':
    unittest.main()
