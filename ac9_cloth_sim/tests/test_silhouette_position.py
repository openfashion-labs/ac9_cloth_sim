# SPDX-License-Identifier: GPL-3.0-or-later
"""Position is scene data, independent of projection cache rebuilds."""
import sys
import tempfile
import unittest
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix
import ac9_cloth_sim
if not hasattr(bpy.types.Scene, 'ac9_cloth_sim'):
    ac9_cloth_sim.register()
from ac9_cloth_sim import silhouette as SI, pattern_view as PV, overlay as OV, dress as D

sys.path.insert(0, str(Path(__file__).parent))
import silhouette_fixture as F
F.PACKAGE = 'ac9_cloth_sim'


class SilhouettePositionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ac9_silhouette_position_')
        self.out = Path(self.temp.name)
        bpy.context.scene.ac9_cloth_sim.silhouette_positioned = False
        self.body, self.collider = F.setup()
        F.preflight((self.body, self.collider, *PV.piece_objects().values()),
                    self.out/'health.json', 'analytic display; no simulation; before each case')
        self.initial = self.position()

    def tearDown(self):
        self.temp.cleanup()

    def position(self):
        data = SI.snapshot(bpy.context)
        return np.array(SI.position(bpy.context, data), dtype=float)

    def assertPosition(self, expected):
        self.assertLess(float(np.max(np.abs(self.position()-expected))), 1e-6)

    def move_pattern(self):
        for ob in PV.piece_objects().values():
            ob.location.x += .4
        bpy.context.view_layer.update()

    def test_cache_rebuilds_do_not_reposition(self):
        self.move_pattern()
        bpy.context.scene.frame_set(bpy.context.scene.frame_current+1)
        self.assertPosition(self.initial)
        self.collider.location.z += .1
        bpy.context.view_layer.update()
        self.assertPosition(self.initial)
        self.body.data.vertices[0].co.z -= .1
        self.body.data.update()
        bpy.context.view_layer.update()
        self.assertPosition(self.initial)
        extra = F.box('PositionCollider', (-.8,-.2,0), (.8,.2,1))
        extra[D.COLLIDER_PROP] = True
        bpy.context.view_layer.update()
        self.assertPosition(self.initial)
        bpy.data.objects.remove(extra, do_unlink=True)
        bpy.context.view_layer.update()
        self.assertPosition(self.initial)
        OV._datablocks_swapped()
        self.assertPosition(self.initial)

    def test_pattern_add_delete_and_layout_transform(self):
        self.move_pattern()
        ob = next(iter(PV.piece_objects().values()))
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.context.view_layer.update()
        OV._datablocks_swapped()
        self.assertPosition(self.initial)
        layout = PV.layout_empty(bpy.context)
        layout.matrix_world = Matrix.Translation((2,3,1)) @ Matrix.Rotation(.4,4,'Z')
        bpy.context.view_layer.update()
        OV._datablocks_swapped()
        self.assertPosition(self.initial)  # stored in layout coordinates, follows the whole layout in world space

    def test_native_unrelated_undo_redo(self):
        bpy.context.preferences.edit.use_global_undo = True
        self.move_pattern()
        bpy.context.scene['position_test_marker'] = 0
        bpy.ops.ed.undo_push(message='Moved pattern')
        bpy.context.scene['position_test_marker'] = 1
        bpy.ops.ed.undo_push(message='Unrelated marker')
        bpy.ops.ed.undo()
        self.assertPosition(self.initial)
        self.assertEqual(bpy.context.scene.get('position_test_marker'), 0)
        bpy.ops.ed.redo()
        self.assertPosition(self.initial)

    def test_explicit_position_undo_redo(self):
        bpy.context.preferences.edit.use_global_undo = True
        bpy.ops.ed.undo_push(message='Initial position')
        bpy.context.scene.ac9_cloth_sim.silhouette_position = (1.25,-2.5)
        bpy.ops.ed.undo_push(message='Chosen position')
        self.assertPosition((1.25,-2.5))
        bpy.ops.ed.undo()
        self.assertPosition(self.initial)
        bpy.ops.ed.redo()
        self.assertPosition((1.25,-2.5))

    def test_save_load_and_unregister(self):
        self.move_pattern()
        path = self.out/'position.blend'
        bpy.ops.wm.save_as_mainfile(filepath=str(path))
        bpy.ops.wm.open_mainfile(filepath=str(path))
        self.assertPosition(self.initial)
        SI.unregister()
        SI.register()
        self.assertPosition(self.initial)

    def test_manual_position_is_never_initialized_again(self):
        p = bpy.context.scene.ac9_cloth_sim
        p.silhouette_position = (3,4)
        p.silhouette_positioned = True
        SI.initialize_position(bpy.context)
        self.assertPosition((3,4))

    def test_legacy_initialization_and_read_only_queries(self):
        p = bpy.context.scene.ac9_cloth_sim
        p.silhouette_positioned = False  # legacy file; simulate a read before migration
        OV._datablocks_swapped()
        expected = self.position()
        before = p.silhouette_positioned, tuple(p.silhouette_position)
        for _ in range(4):
            self.position()
            SI.layout_bounds(bpy.context)
        self.assertEqual(before, (p.silhouette_positioned, tuple(p.silhouette_position)))
        self.assertTrue(SI.initialize_position(bpy.context))
        self.assertTrue(p.silhouette_positioned)
        self.move_pattern()
        OV._datablocks_swapped()
        self.assertPosition(expected)

    def test_no_sources_does_not_initialize(self):
        p = bpy.context.scene.ac9_cloth_sim
        p.body = None
        self.collider[D.COLLIDER_PROP] = False
        p.silhouette_positioned = False
        bpy.context.view_layer.update()
        self.assertFalse(SI.initialize_position(bpy.context))
        self.assertFalse(p.silhouette_positioned)

    def test_body_swap_preserves_position(self):
        other = F.box('OtherPositionBody',(-.2,-.2,0),(.2,.2,2.1))
        F.preflight((other,),self.out/'other_health.json','before body assignment')
        bpy.context.scene.ac9_cloth_sim.body = other
        bpy.context.view_layer.update()
        self.assertPosition(self.initial)

    def test_collider_operator_initializes_first_source(self):
        p = bpy.context.scene.ac9_cloth_sim
        p.body = None
        self.collider[D.COLLIDER_PROP] = False
        p.silhouette_positioned = False
        for ob in bpy.context.selected_objects:
            ob.select_set(False)
        self.collider.select_set(True)
        bpy.context.view_layer.objects.active = self.collider
        self.assertEqual(bpy.ops.ac9_cloth_sim.collider(use=True), {'FINISHED'})
        self.assertTrue(p.silhouette_positioned)
        initial = self.position()
        self.move_pattern()
        OV._datablocks_swapped()
        self.assertPosition(initial)

    def test_legacy_undo_history_does_not_reposition(self):
        # F3 can enable the fix in an existing session with unpositioned legacy undo steps.
        p = bpy.context.scene.ac9_cloth_sim
        p.silhouette_positioned = False
        bpy.ops.ed.undo_push(message='Legacy document')
        self.move_pattern()
        bpy.ops.ed.undo_push(message='Legacy moved document')
        SI._initialize_positions()  # enable/F3 migration while older uninitialized steps remain
        initial = self.position()
        bpy.context.scene['position_test_marker'] = 1
        bpy.ops.ed.undo_push(message='Moved document')
        bpy.ops.ed.undo()
        self.assertPosition(initial)
        bpy.ops.ed.undo()
        self.assertPosition(initial)
        collider = bpy.data.objects['DisplayAccessory']
        for ob in bpy.context.selected_objects:
            ob.select_set(False)
        collider.select_set(True)
        bpy.context.view_layer.objects.active = collider
        self.assertEqual(bpy.ops.ac9_cloth_sim.collider(use=False), {'FINISHED'})
        self.assertPosition(initial)
        path = self.out/'old_after_remove.blend'
        bpy.ops.wm.save_as_mainfile(filepath=str(path))
        bpy.ops.wm.open_mainfile(filepath=str(path))
        self.assertPosition(initial)

    def test_multiple_scenes_initialize_independently(self):
        scene = bpy.data.scenes.new('PositionOtherScene')
        try:
            with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
                body = F.box('OtherSceneBody',(-.3,-.2,0),(.3,.2,1.5))
                F.preflight((body,),self.out/'scene_health.json','other scene before source assignment')
                scene.ac9_cloth_sim.body = body
                self.assertTrue(scene.ac9_cloth_sim.silhouette_positioned)
                self.assertAlmostEqual(scene.ac9_cloth_sim.silhouette_position[0],0)
                self.assertAlmostEqual(scene.ac9_cloth_sim.silhouette_position[1],-.825,places=5)
            self.assertPosition(self.initial)
        finally:
            bpy.data.scenes.remove(scene)


if __name__ == '__main__':
    unittest.main(argv=[__file__])
