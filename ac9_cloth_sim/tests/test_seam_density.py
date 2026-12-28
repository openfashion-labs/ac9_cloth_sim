# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import bpy
import numpy as np
from ac9_cloth_sim.core.seam_density import rung_mask


class SeamDensity(unittest.TestCase):
    def test_label_obstacles_belong_to_one_viewport(self):
        from types import SimpleNamespace as NS
        from ac9_cloth_sim import draft_tool as D
        def context(region):
            return NS(window=NS(as_pointer=lambda:1), area=NS(as_pointer=lambda:2),
                      region=NS(as_pointer=lambda:region))
        a, b = context(3), context(4)
        old = dict(D._frame_label_boxes)
        try:
            D._frame_label_boxes[D._label_view(a)] = [(1, 2, 3, 4)]
            self.assertEqual(D.label_boxes(a), [(1, 2, 3, 4)])
            self.assertEqual(D.label_boxes(b), [])
            self.assertEqual(D.label_boxes(NS(window=None)), [])
        finally:
            D._frame_label_boxes.clear()
            D._frame_label_boxes.update(old)

    def test_side_rails_endpoints_selection_and_zoom(self):
        pts = np.asarray([[[i*.01, 0, 0], [i*.01, .5, 0]] for i in range(11)] * 2)
        original = pts.copy()
        ids = ['a'] * 11 + ['b'] * 11
        flags = ([False] + [True] * 10) * 2
        def run(width, selected=()):
            return rung_mask(pts, ids, flags, np.eye(4), (width, 100), selected)
        far, near = run(200), run(4000)
        self.assertEqual(np.flatnonzero(far).tolist(), [0, 1, 10, 11, 12, 21])
        self.assertTrue(near.all())
        self.assertTrue(run(200, {'a'})[:11].all())
        self.assertTrue(np.array_equal(far[11:], run(200, {'a'})[11:]))
        self.assertTrue(run(200, {'a', 'b'}).all())
        np.testing.assert_array_equal(pts, original)

    def test_missing_data_near_plane_and_no_crossbars(self):
        self.assertEqual(len(rung_mask([], [], [], np.eye(4), (1, 1), ())), 0)
        for flags, matrix in ((None, np.eye(4)), ([True], np.eye(4)),
                              ([False] * 12, np.eye(4)), ([True] * 12, -np.eye(4))):
            self.assertTrue(rung_mask(np.zeros((24, 3)), ['a'] * 12, flags, matrix, (500, 800), ()).all())

    def test_ladder_flags_follow_the_segments_and_leave_arcs_whole(self):
        from ac9_cloth_sim import overlay
        a = np.arange(15).reshape(5, 3) * .015
        b = a + .002
        flat = a[:, :2] * 1000
        spec = {'seams': [{'id': 'a'}, {'id': 'b', 'path': {'side': 'auto'}}]}
        for sid, path in (('a', None), ('b', lambda p, q: np.stack([p, (p+q)/2, q], axis=1))):
            points, colors, n = overlay._ladder_np(a, b, flat, (1., 0., 0., 1.), path)
            flags = []
            overlay._bars(flags, flat, n, sid, spec)
            self.assertEqual(len(flags), len(points)//2)
            self.assertEqual(sum(flags), 5 if sid == 'a' else 0)
            self.assertFalse(any(flags[:8]))
