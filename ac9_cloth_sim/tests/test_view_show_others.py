# SPDX-License-Identifier: GPL-3.0-or-later
"""The 3D header's Other Objects switch (view_show): what it hides, that the body's and garments' switches keep
theirs, that a hidden Collision object still collides, and that reading it stays cheap."""
import time
import unittest
import bpy
from ac9_cloth_sim import view_show as VS, dress as D
from ac9_cloth_sim import pattern_view as PV, view_setup as VSET


def _cube(name, coll, size=0.1, location=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    s = size / 2
    co = [(x, y, z) for x in (-s, s) for y in (-s, s) for z in (-s, s)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me.from_pydata(co, [], faces)
    ob = bpy.data.objects.new(name, me)
    ob.location = location
    coll.objects.link(ob)
    return ob


class OtherObjects(unittest.TestCase):
    def setUp(self):
        sc = bpy.context.scene
        self.props = sc.ac9_cloth_sim
        self.made = []
        root = sc.collection

        def mk(name, coll=root, **k):
            ob = _cube(name, coll, **k)
            self.made.append(ob)
            return ob
        # a registered body with a child (eyes), an avatar not set as the Body, a collider, a reference object
        self.body = mk('T_Body')
        self.eyes = mk('T_Eyes')
        self.eyes.parent = self.body
        self.props.body = self.body
        self.loose_avatar = mk('T_OtherAvatar')
        self.loose_avatar['ac9_measure'] = '{}'          # measured once: still the user's object
        self.collider = mk('T_Collider', location=(0, 0, -0.5))
        self.collider[D.COLLIDER_PROP] = True
        self.ref = mk('T_Reference', location=(1, 0, 0))
        # AC9's own: a guide-like object, an object in the pattern collection and in a garment collection
        self.guide = mk('T_Guide')
        self.guide['ac9_sz'] = 1.0
        pat = bpy.data.collections.get(PV.COLL_NAME) or bpy.data.collections.new(PV.COLL_NAME)
        if pat.name not in root.children:
            root.children.link(pat)
        self.pat_coll = pat
        self.piece = mk('T_Piece', pat)
        res = bpy.data.collections.new('T_Results')
        res[VSET.OWNED] = True
        root.children.link(res)
        self.res_coll = res
        self.garment = mk('T_Garment', res)
        cam = bpy.data.objects.new('T_Camera', bpy.data.cameras.new('T_Camera'))
        root.objects.link(cam)
        light = bpy.data.objects.new('T_Light', bpy.data.lights.new('T_Light', 'POINT'))
        root.objects.link(light)
        self.cam, self.light = cam, light
        self.made += [cam, light]
        bpy.context.view_layer.update()

    def tearDown(self):
        self.props.body = None
        for ob in self.made:
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(self.res_coll)

    def test_what_counts_as_other(self):
        got = {ob.name for ob in VS.others_objects(bpy.context) if ob.name.startswith('T_')}
        self.assertEqual(got, {'T_OtherAvatar', 'T_Collider', 'T_Reference'})

    def test_toggle_hides_only_others_and_reads_back(self):
        C = bpy.context
        self.assertTrue(VS.others_shown(C))
        VS.set_others(C, False)
        self.assertFalse(VS.others_shown(C))
        for ob in (self.loose_avatar, self.collider, self.ref):
            self.assertTrue(ob.hide_get(), ob.name)
        for ob in (self.body, self.eyes, self.guide, self.piece, self.garment, self.cam, self.light):
            self.assertFalse(ob.hide_get(), ob.name)
        self.assertTrue(VS.body_shown(C))
        VS.set_others(C, True)
        self.assertTrue(VS.others_shown(C))
        self.assertFalse(any(ob.hide_get() for ob in (self.loose_avatar, self.collider, self.ref)))
        # one shown again by hand (Alt+H on it): the switch reads pressed
        VS.set_others(C, False)
        self.ref.hide_set(False)
        self.assertTrue(VS.others_shown(C))

    def test_body_switch_leaves_others(self):
        C = bpy.context
        VS.set_body(C, False)
        self.assertTrue(self.body.hide_get() and self.eyes.hide_get())
        self.assertTrue(VS.others_shown(C))
        VS.set_body(C, True)

    def test_without_a_body_the_avatar_is_other(self):
        self.props.body = None
        got = {ob.name for ob in VS.others_objects(bpy.context) if ob.name.startswith('T_')}
        self.assertTrue({'T_Body', 'T_Eyes', 'T_OtherAvatar'} <= got)

    def test_a_body_once_used_is_other_after_the_field_is_emptied(self):
        # guides found on it stay on the object: it used to be taken for AC9's own and never hidden
        self.body['ac9_guides'] = '{}'
        self.props.body = None
        C = bpy.context
        self.assertIn('T_Body', {ob.name for ob in VS.others_objects(C)})
        VS.set_others(C, False)
        self.assertTrue(self.body.hide_get() and self.eyes.hide_get())
        VS.set_others(C, True)
        del self.body['ac9_guides']

    def test_hidden_collider_still_collides(self):
        C = bpy.context
        before = D.collider_arrays(C)
        VS.set_others(C, False)
        C.view_layer.update()
        after = D.collider_arrays(C)
        names = [ob.name for ob in after[0]]
        self.assertIn('T_Collider', names)
        i = names.index('T_Collider')
        self.assertEqual(len(after[1][i][1]), len(before[1][i][1]))
        self.assertGreater(len(after[1][i][1]), 0)
        VS.set_others(C, True)

    def test_reading_is_cheap(self):
        C = bpy.context
        t = []
        for _ in range(50):
            s = time.perf_counter()
            VS.others_shown(C)
            t.append((time.perf_counter() - s) * 1000)
        t.sort()
        self.assertLess(t[len(t) // 2], 2.0)


if __name__ == '__main__':
    unittest.main()
