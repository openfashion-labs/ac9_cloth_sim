"""Studio rig ownership, migration and rotation without garment changes."""
import math
import unittest
from unittest.mock import patch
from ac9_cloth_sim.tests import test_studio_view as fixture
from ac9_cloth_sim import studio_view as S
import bpy
from mathutils import Matrix,Vector


class StudioRotation(unittest.TestCase):
    setUp = fixture.StudioView.setUp
    tearDown = fixture.StudioView.tearDown
    def update(self):
        layer = self.scene.view_layers[0]
        with bpy.context.temp_override(scene=self.scene,view_layer=layer):
            layer.update()

    def test_rotation_moves_only_the_three_lights(self):
        self.scene.ac9_cloth_sim.body=self.ob
        self.ob.location=(2.,-3.,.2)
        self.update()
        S.prepare(self.scene)
        self.update()
        st = S.state(self.scene);rig=S._rig(st)
        lights=[i.object for i in st.objects if i.object.type=='LIGHT']
        before=[ob.matrix_world.copy() for ob in lights]
        fixed={ob:ob.matrix_world.copy() for ob in self.scene.objects if ob not in lights and ob!=rig}
        world=self.scene.world
        st.light_rotation=math.pi/2
        self.update()
        center=Vector((2.5,-2.5,.2))
        transform=Matrix.Translation(center) @ Matrix.Rotation(math.pi/2,4,'Z') @ Matrix.Translation(-center)
        for ob,old in zip(lights,before):
            self.assertLess(max(abs(v) for row in (ob.matrix_world-transform@old) for v in row),1e-5)
        self.assertEqual(self.scene.world,world)
        for ob,old in fixed.items():self.assertEqual(ob.matrix_world,old)
        S.restore(self.scene);S.prepare(self.scene);self.update()
        self.assertAlmostEqual(st.light_rotation,math.pi/2)
        self.assertEqual(len(st.objects),5)

    def test_old_four_object_set_is_migrated_at_zero_degrees(self):
        self.scene.ac9_cloth_sim.body=self.ob
        self.ob.location=(2.,-3.,.2)
        self.update()
        with patch.object(S,'_add_rig',lambda *_:None):S.prepare(self.scene)
        self.update();st=S.state(self.scene)
        before=[i.object.matrix_world.copy() for i in st.objects if i.object.type=='LIGHT']
        self.assertEqual(len(st.objects),4)
        self.assertTrue(S.rotation_reason(self.scene))
        S.restore(self.scene);S.prepare(self.scene);self.update()
        for old,ob in zip(before,[i.object for i in st.objects if i.object.type=='LIGHT']):
            self.assertLess(max(abs(v) for row in ob.matrix_world-old for v in row),1e-5)
        self.assertEqual(len(st.objects),5)
        self.assertEqual(st.light_rotation,0.)

    def test_missing_rig_is_not_treated_as_an_old_set(self):
        S.prepare(self.scene);st=S.state(self.scene)
        bpy.data.objects.remove(S._rig(st),do_unlink=True)
        self.assertEqual(len(st.objects),5)
        self.assertTrue(S.rotation_reason(self.scene))
        S.restore(self.scene)
        with self.assertRaises(ValueError):S.prepare(self.scene)
        self.assertFalse(self.light.hide_render)

    def test_external_child_blocks_rotation_but_keeps_restore(self):
        S.prepare(self.scene);st=S.state(self.scene)
        self.ob.parent=S._rig(st)
        self.assertTrue(S.rotation_reason(self.scene))
        before=S._rig(st).rotation_euler.z
        with self.assertRaises(ValueError):S._angle_set(st,1.)
        self.assertEqual(S._rig(st).rotation_euler.z,before)
        S.restore(self.scene)
        self.assertFalse(self.light.hide_render)

    def test_old_custom_parent_is_not_replaced(self):
        with patch.object(S,'_add_rig',lambda *_:None):S.prepare(self.scene)
        st=S.state(self.scene);light=st.objects[0].object
        S.restore(self.scene);light.parent=self.ob
        with self.assertRaises(ValueError):S.prepare(self.scene)
        self.assertEqual(light.parent,self.ob)

    def test_changed_rotation_mode_lock_and_driver_keep_restoration(self):
        S.prepare(self.scene);st=S.state(self.scene);rig=S._rig(st)
        rig.rotation_mode='QUATERNION'
        self.assertTrue(S.rotation_reason(self.scene))
        rig.rotation_mode='XYZ';rig.lock_rotation[2]=True
        self.assertTrue(S.rotation_reason(self.scene))
        rig.lock_rotation[2]=False
        rig.driver_add('rotation_euler',2)
        self.assertTrue(S.rotation_reason(self.scene))
        S.restore(self.scene)
        self.assertFalse(self.light.hide_render)
