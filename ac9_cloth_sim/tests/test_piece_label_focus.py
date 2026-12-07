# SPDX-License-Identifier: GPL-3.0-or-later
"""Name Piece (F2): the name field is active as the dialog opens, so typing goes into it without a click first.

Run: blender -b --factory-startup --python tests/test_piece_label_focus.py -- <folder holding ac9_cloth_sim>
"""
import sys
import unittest
from types import SimpleNamespace as NS

import bpy

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import ac9_cloth_sim as A
from ac9_cloth_sim import seam_edit_tool as SET
A.register()


class Layout:
    def __init__(self):
        self.activate_init = False
        self.drawn = []

    def prop(self, data, name, **kw):
        self.drawn.append((name, self.activate_init))


class PieceLabelFocus(unittest.TestCase):
    def test_name_field_is_active_on_open(self):
        layout = Layout()
        SET.AC9_OT_SimPieceLabel.draw(NS(layout=layout), bpy.context)
        self.assertEqual(layout.drawn, [('label', True)])

    def test_the_drawn_field_is_the_name(self):
        props = bpy.ops.ac9_cloth_sim.piece_label.get_rna_type().properties
        self.assertIn('label', props.keys())
        self.assertFalse(props['label'].is_hidden)


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PieceLabelFocus))
if not result.wasSuccessful():
    raise RuntimeError('Name Piece focus failed')
