# SPDX-License-Identifier: GPL-3.0-or-later
"""AC9 Piece > Elastic: a value set in the Tool tab field is kept.

The field's setter passes properties._different's tuple to operators.set_piece_elastic, which joined it with a set;
the TypeError left the spec unchanged and the field read 100 % again.

Run: blender -b --factory-startup --python tests/test_piece_elastic_field.py -- <folder holding ac9_cloth_sim>
"""
import sys
import unittest

import bpy

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import ac9_cloth_sim as A
from ac9_cloth_sim import operators as O, pattern_view as PV, selection as SEL, store as ST
from ac9_cloth_sim.core import draft, elastic as EL, spec as S
A.register()


class PieceElasticField(unittest.TestCase):
    def setUp(self):
        self.ctx = bpy.context
        sp = S.new_spec('ElasticField')
        draft.add_polygon(sp, [[0, 0], [300, 0], [300, 60], [0, 60]], name='Band')
        self.text = ST.new_text(self.ctx, 'ElasticField')
        ST.put(self.ctx, sp)
        PV.rebuild(self.ctx, sp, ST.get(self.ctx)[1], switch_document=True)
        SEL.apply(self.ctx, ['Band'], 'SET', active='Band')

    def tearDown(self):
        coll = bpy.data.collections.get(PV.COLL_NAME)
        for ob in list(coll.objects) if coll is not None else []:
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.texts.remove(self.text)
        ST.invalidate()

    def ratio(self):
        return EL.piece_ratio(ST.get(self.ctx)[0], 'Band')

    def test_field_keeps_a_lowered_value(self):
        props = self.ctx.scene.ac9_cloth_sim
        props.piece_elastic = 80.0
        self.assertAlmostEqual(self.ratio(), 0.8)
        self.assertAlmostEqual(props.piece_elastic, 80.0)
        props.piece_elastic = 100.0
        self.assertIsNone(self.ratio())
        self.assertAlmostEqual(props.piece_elastic, 100.0)

    def test_setter_takes_a_tuple(self):
        O.set_piece_elastic(self.ctx, ('Band',), 75.0)
        self.assertAlmostEqual(self.ratio(), 0.75)


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PieceElasticField))
if not result.wasSuccessful():
    raise RuntimeError('Piece Elastic field failed')
