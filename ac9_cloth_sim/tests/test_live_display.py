# SPDX-License-Identifier: GPL-3.0-or-later
"""A shape of a running Simulate leaves the move handles for later; the points of a piece.

Run: blender -b --factory-startup --python tests/test_live_display.py -- <folder holding ac9_cloth_sim>
"""
import sys
import unittest

import bpy
import numpy as np

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
from ac9_cloth_sim import dress as DR, piece_move as PM


class LiveDisplay(unittest.TestCase):
    def setUp(self):
        if not hasattr(bpy.types.Scene, 'ac9_cloth_sim'):
            import ac9_cloth_sim
            ac9_cloth_sim.register()
        me = bpy.data.meshes.new('LiveDisplay')
        me.from_pydata([(i % 4, i // 4, 0) for i in range(12)], [],
                       [(0, 1, 5), (0, 5, 4), (2, 3, 7), (2, 7, 6), (4, 5, 9), (4, 9, 8)])
        me.attributes.new('ac9_piece', 'INT', 'FACE').data.foreach_set('value', [0, 0, 1, 1, 0, 0])
        me.uv_layers.new(name='UVMap')
        self.ob = bpy.data.objects.new('LiveDisplay', me)
        self.ob['ac9_piece_names'] = '["A", "B"]'
        bpy.context.scene.collection.objects.link(self.ob)
        bpy.context.view_layer.update()

    def tearDown(self):
        me = self.ob.data
        bpy.data.objects.remove(self.ob)
        bpy.data.meshes.remove(me)
        PM._behind[0] = False

    def test_piece_points(self):
        self.assertEqual(PM.piece_verts(self.ob, ['A']).tolist(), [0, 1, 4, 5, 8, 9])
        self.assertEqual(PM.piece_verts(self.ob, ['B']).tolist(), [2, 3, 6, 7])
        self.assertEqual(PM.piece_verts(self.ob, ['A', 'B']).tolist(), [0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
        self.assertEqual(len(PM.piece_verts(self.ob, ['none'])), 0)

    def test_a_running_shape_leaves_the_handles_for_later(self):
        PM._behind[0] = False
        co = np.zeros((12, 3), np.float32)
        DR.set_positions(self.ob, co, running=True)
        self.assertTrue(PM._behind[0])


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]])
