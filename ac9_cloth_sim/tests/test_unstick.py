# SPDX-License-Identifier: GPL-3.0-or-later
"""solver/unstick.py: cloth pushed through itself is let go, cloth that is not is left exactly as it is (no Blender)."""
from pathlib import Path
import sys
import unittest

import numpy as np
import warp as wp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'solver'))
from crossings import crossing_edges            # noqa: E402
from unstick import SLIDE, Unstick, settings, topology            # noqa: E402

N, H = 15, .01


def sheet():
    x = np.array([(i * H, j * H, 0.) for j in range(N) for i in range(N)], np.float32)
    f = []
    for j in range(N - 1):
        for i in range(N - 1):
            a = j * N + i
            f += [(a, a + 1, a + N), (a + 1, a + N + 1, a + N)]
    return x, np.array(f)


def tucked():
    """The sheet with a small tuck across it whose lower layer has come out above the upper one."""
    x, f = sheet()
    col = np.arange(len(x)) % N
    for i, (dx, dz) in {6: (.004, .002), 7: (-.009, -.003), 8: (-.016, .003)}.items():
        x[col == i] += (dx, 0., dz)
    x[col > 8, 0] -= .016
    return x, f


def crossings(x, f):
    edges, _ = topology(f)
    e, t = crossing_edges(x.astype(np.float64), edges, f)
    return int((~(edges[e][:, :, None] == f[t][:, None, :]).any((1, 2))).sum())


def make(x, f, **over):
    args = dict(piece=np.zeros(len(x), int), leave=np.zeros(len(x), bool),
                inv_mass=wp.array(np.ones(len(x), np.float32), dtype=float), value=True)
    args.update(over)
    return Unstick(f, **args)


class UnstickTest(unittest.TestCase):
    def test_settings(self):
        self.assertIsNone(settings(False))
        self.assertEqual(settings({'slip': 3})['slip'], 3)
        with self.assertRaises(ValueError):
            settings({'slop': 3})

    def test_a_clean_sheet_is_not_touched(self):
        x, f = sheet()
        hit = wp.array(np.ones(len(x), np.int32), dtype=int)
        q = wp.array(x, dtype=wp.vec3)
        u = make(x, f, fric_hit=hit)
        for k in range(10):
            u.frame(k, q)
        self.assertTrue((q.numpy() == x).all())
        self.assertTrue((hit.numpy() == 1).all())
        self.assertEqual(u.rows, [])

    def test_the_tuck_comes_out(self):
        x, f = tucked()
        self.assertGreater(crossings(x, f), 10)
        q = wp.array(x, dtype=wp.vec3)
        u = make(x, f)
        for k in range(30):
            u.frame(k, q)
        self.assertEqual(crossings(q.numpy(), f), 0)
        self.assertLess(np.abs(q.numpy() - x).max(), .02)

    def test_friction_and_hinges_are_given_back(self):
        x, f = tucked()
        hinges = wp.array(np.array([[0, 1, 2, 3], [6, 7, 7 + N, 8]], np.int32), dtype=wp.vec4i)
        held, hit = wp.zeros(2, dtype=int), wp.array(np.ones(len(x), np.int32), dtype=int)
        q = wp.array(x, dtype=wp.vec3)
        u = make(x, f, fric_hit=hit, hinges=hinges, held=held)
        u.frame(0, q, grabbed=True)
        self.assertEqual(held.numpy().tolist(), [0, 1])
        self.assertFalse((hit.numpy() == SLIDE).any())          # dragged: the friction stays
        u.frame(1, q)
        slides = hit.numpy() == SLIDE
        self.assertTrue(slides[7 + N * 7] and not slides[0])    # only around the tuck
        u.stop()
        self.assertFalse((hit.numpy() == SLIDE).any() or held.numpy().any())

    def test_it_gives_up_until_the_next_grab(self):
        x, f = tucked()
        hit = wp.zeros(len(x), dtype=int)
        u = make(x, f, fric_hit=hit, value={'tries': 5})
        for k in range(20):                                     # put back every frame: it can never open
            u.frame(k, wp.array(x, dtype=wp.vec3))
        self.assertEqual(len(u.rows), 5)
        self.assertFalse((hit.numpy() == SLIDE).any())
        u.frame(21, wp.array(x, dtype=wp.vec3), grabbed=True)
        self.assertEqual(len(u.rows), 6)

    def test_fold_lines_and_stitched_points_are_left_alone(self):
        x, f = tucked()
        q = wp.array(x, dtype=wp.vec3)
        make(x, f, leave=np.ones(len(x), bool)).frame(0, q)
        self.assertTrue((q.numpy() == x).all())

    def test_no_point_goes_through_another_piece(self):
        x, f = tucked()
        y, g = sheet()
        for z in (-.0035, .0055):                               # a lining close by, under or over the tuck
            both, tri = np.concatenate([x, y + (0., 0., z)]).astype(np.float32), np.concatenate([f, g + len(x)])
            before = crossings(both, tri) - crossings(x, f)
            q = wp.array(both, dtype=wp.vec3)
            u = make(both, tri, piece=np.repeat([0, 1], len(x)))
            for k in range(20):
                u.frame(k, q)
            now = q.numpy()
            other = crossings(now, tri) - crossings(now[:len(x)], f)
            self.assertLessEqual(other, before)

    def test_friction_stays_beside_a_seam(self):
        x, f = tucked()
        hit = wp.zeros(len(x), dtype=int)
        col = np.arange(len(x)) % N
        seam = np.nonzero(col == N - 1)[0]
        u = make(x, f, fric_hit=hit, links=np.stack([seam[:-1], seam[1:]], 1), value={'seam': 3, 'slip': 6})
        q = wp.array(x, dtype=wp.vec3)
        u.frame(0, q)
        first = u.keep.numpy().copy()
        self.assertTrue((hit.numpy()[first == 1] != SLIDE).all())


if __name__ == '__main__':
    unittest.main()
