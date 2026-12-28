"""Native Screen/Space values: restore Extras without tying a lease to an Area index."""
import bpy
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from ac9_cloth_sim import studio_view as S, studio_surface as V, work_screen as WS


class StudioSurface(unittest.TestCase):
    def setUp(self):
        self.window = bpy.context.window
        self.original_scene = self.window.scene
        self.scene = bpy.data.scenes.new('Studio display test')
        self.window.scene = self.scene
        self.screen = self.window.screen
        self.name = self.window.workspace.name
        self.window.workspace.name = WS.NAME
        self.mark = self.screen.get(WS.LOOK_MARK)
        self.screen[WS.LOOK_MARK] = True
        views = [a for a in self.screen.areas if a.type == 'VIEW_3D']
        self.extra = None
        if len(views) == 1:
            self.extra = next(a for a in self.screen.areas if a.type == 'PROPERTIES')
            self.extra.type = 'VIEW_3D'
            views.append(self.extra)
        self.assertEqual(len(views), 2)
        self.world, self.pattern = [a.spaces.active for a in views]
        self.old_locks = [self.world.region_3d.lock_rotation,self.pattern.region_3d.lock_rotation]
        self.world.region_3d.lock_rotation = False
        self.pattern.region_3d.lock_rotation = True
        self.extras = self.world.overlay.show_extras
        self.world.overlay.show_extras = True
        self.main = self.world.overlay.show_overlays
        self.old_shading={key:getattr(self.world.shading,key) for key in V.SHADING}
        self.old_pattern={key:getattr(self.pattern.shading,key) for key in V.SHADING}
        self.world.shading.type='SOLID'
        self.world.shading.use_scene_lights_render=False
        self.world.shading.use_scene_world_render=False
        st = S.state(self.scene);st.owner = self.scene;st.active = True
        st.display_session='surface-session';st.display_previous='previous-surface'

    def tearDown(self):
        if V.SHADING_MARK in self.screen:del self.screen[V.SHADING_MARK]
        for key,value in self.old_shading.items():setattr(self.world.shading,key,value)
        for key,value in self.old_pattern.items():setattr(self.pattern.shading,key,value)
        if V.MARK in self.screen:
            del self.screen[V.MARK]
        self.world.overlay.show_extras = self.extras
        self.world.region_3d.lock_rotation, self.pattern.region_3d.lock_rotation = self.old_locks
        if self.extra is not None:self.extra.type = 'PROPERTIES'
        if self.mark is None:del self.screen[WS.LOOK_MARK]
        else:self.screen[WS.LOOK_MARK] = self.mark
        self.window.workspace.name = self.name
        self.window.scene = self.original_scene
        bpy.data.scenes.remove(self.scene)

    def test_restore_and_undo_redo_edges_preserve_main_overlay(self):
        V.prepare(bpy.context)
        self.assertFalse(self.world.overlay.show_extras)
        self.assertEqual(self.world.overlay.show_overlays,self.main)
        self.assertEqual(self.screen[V.MARK]['owner'],self.scene)
        S.state(self.scene).active = False;V.sync(self.window)
        self.assertTrue(self.world.overlay.show_extras)
        S.state(self.scene).active = True;V.sync(self.window)
        self.assertFalse(self.world.overlay.show_extras)

    def test_manual_override_is_kept(self):
        V.prepare(bpy.context)
        self.world.overlay.show_extras = True
        V.sync(self.window)
        self.assertTrue(self.screen[V.MARK]['manual'])
        S.state(self.scene).active = False;V.sync(self.window)
        self.assertTrue(self.world.overlay.show_extras)

    def test_original_false_and_another_scene(self):
        self.world.overlay.show_extras = False
        V.prepare(bpy.context)
        S.state(self.scene).active = False;V.sync(self.window)
        self.assertFalse(self.world.overlay.show_extras)
        self.world.overlay.show_extras = True
        V.prepare(bpy.context)
        V._sync(self.screen,self.original_scene)
        self.assertFalse(self.world.overlay.show_extras)

    def test_ambiguous_roles_are_not_changed(self):
        V.prepare(bpy.context)
        self.pattern.region_3d.lock_rotation = False
        S.state(self.scene).active = False;V.sync(self.window)
        self.assertFalse(self.world.overlay.show_extras)
        self.pattern.region_3d.lock_rotation = True;V.sync(self.window)
        self.assertTrue(self.world.overlay.show_extras)

    def test_restore_does_not_write_a_window_showing_another_scene(self):
        V.prepare(bpy.context)
        S.state(self.scene).active=False
        self.window.scene=self.original_scene
        V.restore(self.scene)
        self.assertFalse(self.world.overlay.show_extras)
        self.window.scene=self.scene;V.sync(self.window)
        self.assertTrue(self.world.overlay.show_extras)

    def test_prepare_renders_only_the_originating_world_view(self):
        self.pattern.shading.type='MATERIAL'
        other={}
        original=V._world
        other_window=SimpleNamespace(scene=self.scene,workspace=SimpleNamespace(name=WS.NAME),screen=other)
        context=SimpleNamespace(window=self.window,scene=self.scene,
            window_manager=SimpleNamespace(windows=[self.window,other_window]))
        with patch.object(V,'_world',lambda screen:self.pattern if screen is other else original(screen)):
            self.assertTrue(V.prepare(context))
        self.assertEqual(self.world.shading.type,'RENDERED')
        self.assertTrue(self.world.shading.use_scene_lights_render)
        self.assertTrue(self.world.shading.use_scene_world_render)
        self.assertEqual(self.pattern.shading.type,'MATERIAL')
        self.assertNotIn(V.SHADING_MARK,other)

    def test_shading_restore_and_state_edges(self):
        self.assertTrue(V.prepare(bpy.context))
        self.assertFalse(V.preview_reason(bpy.context))
        S.state(self.scene).active=False;V.sync(self.window)
        self.assertEqual(self.world.shading.type,'SOLID')
        self.assertFalse(self.world.shading.use_scene_lights_render)
        self.assertFalse(self.world.shading.use_scene_world_render)
        S.state(self.scene).active=True;V.sync(self.window)
        self.assertEqual(self.world.shading.type,'RENDERED')
        self.assertTrue(self.world.shading.use_scene_lights_render)

    def test_manual_solid_is_not_forced_back_and_is_kept_on_restore(self):
        self.world.shading.type='MATERIAL'
        V.prepare(bpy.context)
        self.world.shading.type='SOLID';V.sync(self.window)
        self.assertEqual(self.world.shading.type,'SOLID')
        self.assertTrue(V.preview_reason(bpy.context))
        S.state(self.scene).active=False;V.sync(self.window)
        self.assertEqual(self.world.shading.type,'SOLID')
        self.assertFalse(self.world.shading.use_scene_lights_render)

    def test_manual_world_switch_is_preserved_independently(self):
        self.world.shading.use_scene_world_render=True
        V.prepare(bpy.context)
        self.world.shading.use_scene_world_render=False
        S.state(self.scene).active=False;V.sync(self.window)
        self.assertFalse(self.world.shading.use_scene_world_render)
        self.assertFalse(self.world.shading.use_scene_lights_render)
        self.assertEqual(self.world.shading.type,'SOLID')

    def test_failed_prepare_restores_shading(self):
        S.state(self.scene).active=False
        original=V._prepare_shading
        def fail(context):
            original(context)
            raise RuntimeError('injected after shading')
        with patch.object(V,'_prepare_shading',side_effect=fail):
            with self.assertRaises(RuntimeError):S.prepare(self.scene,context=bpy.context)
        self.assertFalse(S.state(self.scene).active)
        self.assertEqual(self.world.shading.type,'SOLID')
        self.assertFalse(self.world.shading.use_scene_lights_render)

    def test_new_preparation_elsewhere_does_not_reactivate_old_screen(self):
        V.prepare(bpy.context)
        st=S.state(self.scene);st.active=False;V.sync(self.window)
        self.assertEqual(self.world.shading.type,'SOLID')
        st.display_previous=st.display_session;st.display_session='other-window-session';st.active=True
        V.sync(self.window)
        self.assertEqual(self.world.shading.type,'SOLID')
        st.active=False;V.sync(self.window)
        self.assertEqual(self.world.shading.type,'SOLID')

    def test_prepare_without_context_does_not_reactivate_old_screen(self):
        V.prepare(bpy.context)
        S.state(self.scene).active=False;V.sync(self.window)
        S.prepare(self.scene)
        V.sync(self.window)
        self.assertEqual(self.world.shading.type,'SOLID')

    def test_undo_token_and_redo_are_distinct_from_a_new_preparation(self):
        V.prepare(bpy.context)
        st=S.state(self.scene);session=st.display_session
        st.active=False;st.display_session=st.display_previous;V.sync(self.window)
        self.assertEqual(self.world.shading.type,'SOLID')
        st.active=True;st.display_session=session;V.sync(self.window)
        self.assertEqual(self.world.shading.type,'RENDERED')
