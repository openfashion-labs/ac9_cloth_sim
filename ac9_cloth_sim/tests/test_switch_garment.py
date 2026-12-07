# SPDX-License-Identifier: GPL-3.0-or-later
"""Switch Garment: picking another garment of the file shows its own pattern pieces.

The scene has one pattern display. Setting Setup > Garment alone left the previous garment's piece objects there, so
the pattern view showed them as another document's objects (foreign) and the new garment's pieces as missing.

Run: blender -b --factory-startup --python tests/test_switch_garment.py -- <folder holding ac9_cloth_sim>
"""
import sys
import unittest

import bpy

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import ac9_cloth_sim as A
from ac9_cloth_sim import pattern_view as PV, store as ST
from ac9_cloth_sim.core import draft, spec as S
A.register()

SQUARE = [[0, 0], [100, 0], [100, 100], [0, 100]]


class SwitchGarment(unittest.TestCase):
    def setUp(self):
        self.ctx = bpy.context
        self.docs = []

    def tearDown(self):
        coll = bpy.data.collections.get(PV.COLL_NAME)
        for ob in list(coll.objects) if coll is not None else []:
            bpy.data.objects.remove(ob, do_unlink=True)
        for t in self.docs:
            bpy.data.texts.remove(t)
        ST.invalidate()

    def doc(self, name, pieces):
        # the same piece names in both garments: the previous garment's objects then match by name, not by owner
        sp = S.new_spec(name)
        for i in range(pieces):
            draft.add_polygon(sp, [[x + 150 * i, y] for x, y in SQUARE], name=f"P{i + 1}")
        t = ST.new_text(self.ctx, name)
        self.docs.append(t)
        ST.put(self.ctx, sp)
        PV.rebuild(self.ctx, sp, ST.get(self.ctx)[1], switch_document=True)
        return t

    def shown(self):
        """(piece ids on the pattern, their owners, the integrity check) for the garment in Setup > Garment."""
        spec = ST.get(self.ctx)[0]
        obs = PV.piece_objects()
        owners = {ob.get(PV.OWNER_PROP) for ob in obs.values()}
        return sorted(obs), owners, PV.integrity(self.ctx, spec)

    def test_field_alone_leaves_the_other_garments_pieces(self):
        a, b = self.doc('SwitchA', 2), self.doc('SwitchB', 3)
        self.ctx.scene.ac9_cloth_sim.spec_text = a
        ST.invalidate()
        _names, _owners, check = self.shown()
        self.assertFalse(check['ok'])
        self.assertEqual(len(check['foreign']), 3)

    def test_switch_recovers_a_mismatched_pattern(self):
        # a file saved after the field alone was changed: the pattern shows the other garment's pieces and every
        # edit is refused; picking the garment in the menu (the same one) makes its pieces again
        a, b = self.doc('SwitchA', 2), self.doc('SwitchB', 3)
        self.ctx.scene.ac9_cloth_sim.spec_text = a
        ST.invalidate()
        self.assertFalse(self.shown()[2]['ok'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.switch_garment(garment=a.name), {'FINISHED'})
        names, owners, check = self.shown()
        self.assertTrue(check['ok'], check)
        self.assertEqual((names, owners), (['P1', 'P2'], {a}))

    def test_switch_shows_each_garments_own_pieces(self):
        a, b = self.doc('SwitchA', 2), self.doc('SwitchB', 3)
        for t, want in ((a, ['P1', 'P2']), (b, ['P1', 'P2', 'P3']), (a, ['P1', 'P2'])):
            self.assertEqual(bpy.ops.ac9_cloth_sim.switch_garment(garment=t.name), {'FINISHED'})
            names, owners, check = self.shown()
            self.assertIs(self.ctx.scene.ac9_cloth_sim.spec_text, t)
            self.assertTrue(check['ok'], check)
            self.assertEqual(names, want)
            self.assertEqual(owners, {t})

    def test_switch_lists_every_garment(self):
        a, b = self.doc('SwitchA', 1), self.doc('SwitchB', 1)
        from ac9_cloth_sim import operators as O
        ids = [i[0] for i in O._garment_items(None, self.ctx)]
        self.assertIn(a.name, ids)
        self.assertIn(b.name, ids)

    def test_refused_outside_object_mode(self):
        self.doc('SwitchA', 1)
        me = bpy.data.meshes.new('SwitchEdit')
        me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        ob = bpy.data.objects.new('SwitchEdit', me)
        self.ctx.scene.collection.objects.link(ob)
        self.ctx.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            self.assertFalse(bpy.ops.ac9_cloth_sim.switch_garment.poll())
        finally:
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(ob, do_unlink=True)
            bpy.data.meshes.remove(me)


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SwitchGarment))
if not result.wasSuccessful():
    raise RuntimeError('Switch Garment failed')
