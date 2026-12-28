"""Real scene mutations: restore authored settings and do not touch materials/shared lights."""
import unittest
import bpy
from unittest.mock import patch
from ac9_cloth_sim import studio_view as S


class StudioView(unittest.TestCase):
    def setUp(self):
        self.scene = bpy.data.scenes.new('Studio test scene')
        self.world = bpy.data.worlds.new('Studio test original world')
        self.scene.world = self.world
        self.scene.render.engine = 'CYCLES'
        self.scene.view_settings.exposure = -1.25
        data = bpy.data.lights.new('Studio test original light', 'AREA')
        self.light = bpy.data.objects.new('Studio test original light', data)
        self.scene.collection.objects.link(self.light)
        mesh = bpy.data.meshes.new('Studio test original mesh')
        mesh.from_pydata([(0,0,0),(1,0,0),(0,1,1)], [], [(0,1,2)])
        self.ob = bpy.data.objects.new('Studio test original mesh', mesh)
        self.scene.collection.objects.link(self.ob)
        self.material = bpy.data.materials.new('Studio test original material')
        mesh.materials.append(self.material)

    def tearDown(self):
        if S.state(self.scene).active:
            S.restore(self.scene)
        bpy.data.scenes.remove(self.scene)

    def test_roundtrip_and_reuse(self):
        points = [tuple(v.co) for v in self.ob.data.vertices]
        S.prepare(self.scene)
        st = S.state(self.scene)
        resources = [item.object for item in st.objects]
        self.assertTrue(self.light.hide_viewport and self.light.hide_render)
        self.assertEqual(self.scene.render.engine, 'BLENDER_EEVEE')
        self.assertFalse(self.scene.eevee.use_shadow_jitter_viewport)
        self.assertAlmostEqual(self.scene.view_settings.exposure, .65)
        self.assertEqual(self.ob.data.materials[0], self.material)
        self.assertEqual([tuple(v.co) for v in self.ob.data.vertices], points)
        with self.assertRaises(ValueError):
            S.prepare(self.scene)
        self.assertEqual(len(st.objects), 5)
        S.restore(self.scene)
        self.assertEqual(self.scene.world, self.world)
        self.assertEqual(self.scene.render.engine, 'CYCLES')
        self.assertAlmostEqual(self.scene.view_settings.exposure, -1.25)
        self.assertFalse(self.light.hide_viewport or self.light.hide_render)
        self.assertTrue(all(o.hide_viewport and o.hide_render for o in resources))
        resources[0].data.energy = 77.
        S.prepare(self.scene)
        self.assertEqual([item.object for item in st.objects], resources)
        self.assertEqual(resources[0].data.energy, 77.)

    def test_keep_changes_after_prepare(self):
        S.prepare(self.scene)
        authored = bpy.data.worlds.new('Studio test authored world')
        self.scene.world = authored
        self.scene.view_settings.exposure = 2.
        count = S.restore(self.scene)
        self.assertGreaterEqual(count, 2)
        self.assertEqual(self.scene.world, authored)
        self.assertEqual(self.scene.view_settings.exposure, 2.)
        self.assertFalse(self.light.hide_render)

    def test_floor_trial_keeps_original_and_shadow_setting(self):
        S.prepare(self.scene)
        st = S.state(self.scene)
        floor = next(i.object for i in st.objects if i.object.type == 'MESH')
        original = floor.data.materials[0]
        candidate = self.old_floor(floor).copy()
        before = (len(original.node_tree.nodes), original.use_backface_culling,
                  original.use_backface_culling_shadow, self.scene.world)
        S._soft_floor(candidate)
        self.assertTrue(candidate.use_backface_culling)
        self.assertEqual(candidate.use_backface_culling_shadow, before[2])
        self.assertEqual((len(original.node_tree.nodes), original.use_backface_culling,
                          original.use_backface_culling_shadow, self.scene.world), before)
        output = next(n for n in candidate.node_tree.nodes if n.type == 'OUTPUT_MATERIAL')
        mix = output.inputs['Surface'].links[0].from_node
        self.assertEqual(mix.type, 'MIX_SHADER')
        self.assertEqual(mix.inputs[1].links[0].from_node.type, 'BSDF_PRINCIPLED')
        self.assertEqual(mix.inputs[2].links[0].from_node.type, 'EMISSION')
        fade = next(n for n in candidate.node_tree.nodes if n.type == 'MAP_RANGE')
        self.assertEqual(fade.interpolation_type, 'SMOOTHSTEP')
        self.assertAlmostEqual(fade.inputs['From Min'].default_value, .075)
        self.assertAlmostEqual(fade.inputs['From Max'].default_value, .30)

    def test_floor_is_prepared_once_and_refuses_assigned_material(self):
        S.prepare(self.scene)
        floor = next(i.object for i in S.state(self.scene).objects if i.object.type == 'MESH')
        material = floor.data.materials[0]
        with self.assertRaises(ValueError):
            S._soft_floor(material)
        self.assertTrue(material.use_backface_culling)
        nodes = len(material.node_tree.nodes)
        S.restore(self.scene)
        S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0], material)
        self.assertEqual(len(material.node_tree.nodes), nodes)

    def old_floor(self, floor):
        material = floor.data.materials[0]
        tree = material.node_tree
        for node in list(tree.nodes):
            if node.type not in ('BSDF_PRINCIPLED','OUTPUT_MATERIAL'):
                tree.nodes.remove(node)
        bsdf = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
        output = next(n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL')
        tree.links.new(bsdf.outputs['BSDF'],output.inputs['Surface'])
        material.use_backface_culling = False
        return material

    def test_old_floor_upgrade_preserves_original_and_rolls_back_failure(self):
        S.prepare(self.scene)
        S.restore(self.scene)
        floor = next(i.object for i in S.state(self.scene).objects if i.object.type == 'MESH')
        old = self.old_floor(floor)
        original_set = S._set
        def fail(scene, path, value):
            if path == 'eevee.shadow_step_count':
                raise RuntimeError('Injected apply failure')
            return original_set(scene,path,value)
        with patch.object(S,'_set',fail),self.assertRaises(RuntimeError):
            S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0],old)
        self.assertEqual(len(old.node_tree.nodes),2)
        S.prepare(self.scene)
        self.assertNotEqual(floor.data.materials[0],old)
        self.assertTrue(floor.data.materials[0].use_backface_culling)
        self.assertFalse(old.use_backface_culling)

    def test_edited_shared_animated_floor_and_changed_background_are_kept(self):
        S.prepare(self.scene)
        S.restore(self.scene)
        st = S.state(self.scene)
        floor = next(i.object for i in st.objects if i.object.type == 'MESH')
        old = self.old_floor(floor)
        bsdf = next(n for n in old.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        bsdf.inputs['IOR'].default_value = 1.1
        S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0],old)

        S.restore(self.scene)
        bsdf.inputs['IOR'].default_value = 1.5
        self.ob.data.materials.append(old)
        S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0],old)
        S.restore(self.scene)
        self.ob.data.materials.pop(index=1)
        old.keyframe_insert('diffuse_color',frame=1)
        S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0],old)
        S.restore(self.scene)
        old.animation_data_clear()
        bg = next(n for n in st.studio_world.node_tree.nodes if n.type=='BACKGROUND' and n.inputs['Strength'].default_value==1.)
        bg.inputs['Color'].default_value = (.8,.1,.2,1.)
        S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0],old)

    def test_muted_floor_and_world_are_kept(self):
        S.prepare(self.scene)
        S.restore(self.scene)
        st = S.state(self.scene)
        floor = next(i.object for i in st.objects if i.object.type == 'MESH')
        old = self.old_floor(floor)
        bsdf = next(n for n in old.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        bsdf.mute = True
        S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0],old)
        S.restore(self.scene)
        bsdf.mute = False
        mix = next(n for n in st.studio_world.node_tree.nodes if n.type=='MIX_SHADER')
        mix.mute = True
        S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0],old)

    def test_failed_prepare_preserves_a_foreign_material_replacement(self):
        S.prepare(self.scene)
        S.restore(self.scene)
        floor = next(i.object for i in S.state(self.scene).objects if i.object.type == 'MESH')
        self.old_floor(floor)
        authored = bpy.data.materials.new('Studio test authored floor')
        original_set = S._set
        def fail(scene, path, value):
            if path == 'eevee.shadow_step_count':
                floor.data.materials[0] = authored
                raise RuntimeError('Injected external material replacement')
            return original_set(scene,path,value)
        with patch.object(S,'_set',fail),self.assertRaises(RuntimeError):
            S.prepare(self.scene)
        self.assertEqual(floor.data.materials[0],authored)
        self.assertEqual(bpy.data.materials.get(authored.name),authored)
        self.assertEqual(self.scene.world,self.world)
        self.assertFalse(self.light.hide_render)

    def legacy(self):
        S.prepare(self.scene)
        S.restore(self.scene)
        st = S.state(self.scene)
        world = st.studio_world
        tree = world.node_tree
        bg = next(n for n in tree.nodes if n.type == 'BACKGROUND' and abs(n.inputs['Strength'].default_value-.0625)<1e-6)
        output = next(n for n in tree.nodes if n.type == 'OUTPUT_WORLD')
        for node in list(tree.nodes):
            if node not in (bg, output):
                tree.nodes.remove(node)
        tree.links.new(bg.outputs[0], output.inputs['Surface'])
        floor = next(i.object for i in st.objects if i.object.type == 'MESH')
        material = self.old_floor(floor)
        bsdf = next(n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        bsdf.inputs['Emission Strength'].default_value = 0.
        bsdf.inputs['Emission Color'].default_value = (1.,1.,1.,1.)
        del st.collection[S.BACKDROP_MARK]
        return st, floor, bsdf

    def test_legacy_backdrop_upgraded_on_explicit_prepare_only(self):
        st, floor, bsdf = self.legacy()
        before = [tuple(v.co) for v in floor.data.vertices]
        self.assertEqual(len(st.studio_world.node_tree.nodes), 2)
        S.prepare(self.scene)
        self.assertEqual(len(st.studio_world.node_tree.nodes), 5)
        self.assertEqual(bsdf.inputs['Emission Strength'].default_value, 1.)
        self.assertEqual([tuple(v.co) for v in floor.data.vertices], before)

    def test_edited_legacy_floor_and_shared_world_are_preserved(self):
        st, floor, bsdf = self.legacy()
        bsdf.inputs['Roughness'].default_value = .2
        S.prepare(self.scene)
        self.assertEqual(len(st.studio_world.node_tree.nodes), 2)
        self.assertAlmostEqual(bsdf.inputs['Roughness'].default_value, .2)
        self.assertEqual(bsdf.inputs['Emission Strength'].default_value, 0.)
        S.restore(self.scene)
        bsdf.inputs['Roughness'].default_value = .85
        other = bpy.data.scenes.new('Studio test shared World')
        try:
            other.world = st.studio_world
            S.prepare(self.scene)
            self.assertEqual(len(st.studio_world.node_tree.nodes), 2)
        finally:
            bpy.data.scenes.remove(other)

    def test_legacy_linked_mesh_and_saved_world_reference_are_preserved(self):
        st, floor, bsdf = self.legacy()
        linked = bpy.data.objects.new('Studio linked mesh test',floor.data)
        self.scene.collection.objects.link(linked)
        try:
            S.prepare(self.scene)
            self.assertEqual(bsdf.inputs['Emission Strength'].default_value,0.)
        finally:
            S.restore(self.scene)
            bpy.data.objects.remove(linked,do_unlink=True)
        other = bpy.data.scenes.new('Studio saved World reference test')
        try:
            S.state(other).original_world = st.studio_world
            S.prepare(self.scene)
            self.assertEqual(len(st.studio_world.node_tree.nodes),2)
        finally:
            bpy.data.scenes.remove(other)

    def test_legacy_edited_links_or_emission_are_preserved(self):
        st, floor, bsdf = self.legacy()
        tree = st.studio_world.node_tree
        tree.links.clear()
        S.prepare(self.scene)
        self.assertEqual(len(tree.links),0)
        S.restore(self.scene)
        bg = next(n for n in tree.nodes if n.type=='BACKGROUND')
        wo = next(n for n in tree.nodes if n.type=='OUTPUT_WORLD')
        tree.links.new(bg.outputs[0],wo.inputs['Surface'])
        bsdf.inputs['Emission Color'].default_value=(.7,.1,.2,1.)
        S.prepare(self.scene)
        self.assertEqual(len(tree.nodes),2)
        self.assertEqual(bsdf.inputs['Emission Strength'].default_value,0.)
        self.assertAlmostEqual(bsdf.inputs['Emission Color'].default_value[0],.7)

    def test_shared_light_refused_before_creating_resources(self):
        other = bpy.data.scenes.new('Studio test other scene')
        try:
            other.collection.objects.link(self.light)
            before = (len(bpy.data.objects), len(bpy.data.worlds), len(bpy.data.collections))
            with self.assertRaises(ValueError):
                S.prepare(self.scene)
            self.assertEqual((len(bpy.data.objects), len(bpy.data.worlds), len(bpy.data.collections)), before)
            self.assertFalse(self.light.hide_render)
        finally:
            bpy.data.scenes.remove(other)

    def test_restore_keeps_conflicting_light_and_retries(self):
        S.prepare(self.scene)
        other = bpy.data.scenes.new('Studio test shared after prepare')
        try:
            other.collection.objects.link(self.light)
            self.assertGreater(S.restore(self.scene), 0)
            self.assertTrue(S.state(self.scene).active)
            self.assertTrue(self.light.hide_render)
            self.assertEqual(self.scene.world, self.world)
            other.collection.objects.unlink(self.light)
            S.restore(self.scene)
            self.assertFalse(S.state(self.scene).active)
            self.assertFalse(self.light.hide_render)
        finally:
            bpy.data.scenes.remove(other)

    def test_shared_managed_light_refused_on_reapply(self):
        S.prepare(self.scene)
        managed = S.state(self.scene).objects[0].object
        S.restore(self.scene)
        other = bpy.data.scenes.new('Studio test shared resource')
        try:
            other.collection.objects.link(managed)
            with self.assertRaises(ValueError):
                S.prepare(self.scene)
            self.assertTrue(managed.hide_render)
        finally:
            bpy.data.scenes.remove(other)

    def test_copied_scene_does_not_restore_source(self):
        S.prepare(self.scene)
        other = self.scene.copy()
        try:
            self.assertGreater(S.restore(other), 0)
            self.assertTrue(S.state(self.scene).active)
            self.assertTrue(self.light.hide_render)
        finally:
            bpy.data.scenes.remove(other)

    def test_partial_restore_keeps_retry_data(self):
        S.prepare(self.scene)
        original = S._set
        def fail(scene, path, value):
            if path == 'view_settings.exposure':
                raise RuntimeError('Injected write failure')
            return original(scene, path, value)
        with patch.object(S, '_set', fail):
            self.assertGreater(S.restore(self.scene), 0)
        self.assertTrue(S.state(self.scene).active)
        self.assertIn('view_settings.exposure', S.state(self.scene).settings)
        self.assertFalse(self.light.hide_render)
        self.assertEqual(self.scene.world, self.world)
        S.restore(self.scene)
        self.assertFalse(S.state(self.scene).active)
        self.assertAlmostEqual(self.scene.view_settings.exposure, -1.25)

    def test_failed_apply_restores_original_scene(self):
        original = S._set
        def fail(scene, path, value):
            if path == 'eevee.shadow_step_count' and value == 12:
                raise RuntimeError('Injected apply failure')
            return original(scene, path, value)
        with patch.object(S, '_set', fail), self.assertRaises(RuntimeError):
            S.prepare(self.scene)
        self.assertFalse(self.light.hide_render)
        self.assertEqual(self.scene.world, self.world)
        self.assertAlmostEqual(self.scene.view_settings.exposure, -1.25)
        self.assertFalse(S.state(self.scene).active)
