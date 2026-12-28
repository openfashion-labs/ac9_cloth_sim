"""Internal-line batches stay exact across document, visibility, drag and layout changes."""
import copy
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import unittest
import bpy
import numpy as np
from mathutils import Matrix
from ac9_cloth_sim import draft_tool as DT


class InternalDrawCache(unittest.TestCase):
    def setUp(self):
        self.spec={'pieces':[
            {'name':'A','internals':[{'pts':[[0,0],[100,0]],'kind':'line'},
                                     {'pts':[[0,0],[0,100]],'kind':'baseline'}]},
            {'name':'B','internals':[{'pts':[[0,100],[100,100]],'kind':'line'}]}]}
        self.visible={'A','B'};self.matrix=Matrix.Identity(4);self.uploads=[]
        self.ctx=NS(region=NS(width=800,height=600))
        self.old_gen=DT.store.GEN[0]
        self.state={'drag':None}
        self.shader=Mock()
        def upload(shader,kind,content):
            self.uploads.append(np.asarray(content['pos'],float));return Mock()
        self.batch=Mock(side_effect=upload)
        self.patches=[patch.object(DT.store,'get',side_effect=lambda ctx:(self.spec,None)),
                      patch.object(DT.VV,'pattern_names',side_effect=lambda *a:self.visible),
                      patch.object(DT.PV,'layout_matrix',side_effect=lambda ctx:self.matrix),
                      patch.object(DT,'_state',self.state),
                      patch.object(DT,'gpu',NS(state=Mock(),shader=NS(from_builtin=lambda *a:self.shader))),
                      patch.object(DT,'batch_for_shader',self.batch)]
        for p in self.patches:p.start()
        DT._clear_internal_points()
    def tearDown(self):
        DT._clear_internal_points();DT.store.GEN[0]=self.old_gen
        for p in reversed(self.patches):p.stop()
    def draw(self):DT._draw_all_internals(self.ctx)
    def test_repeated_view_changes_reuse_exact_world_lines(self):
        self.draw()
        np.testing.assert_allclose(self.uploads[-1],[[0,0,0],[.1,0,0],[0,.1,0],[.1,.1,0]])
        with patch.object(DT,'to_world',side_effect=AssertionError('unchanged lines must not be transformed again')):
            self.ctx.region.width=1600;self.draw();self.draw()
        self.assertEqual(self.batch.call_count,1)
        self.shader.uniform_float.assert_any_call('viewportSize',(1600,600))
    def test_generation_refreshes_in_place_edit_and_new_owner_refreshes_equal_content(self):
        self.draw();self.spec['pieces'][0]['internals'][0]['pts'][1][0]=200
        DT.store.GEN[0]+=1;self.draw();self.assertAlmostEqual(self.uploads[-1][1,0],.2)
        self.spec=copy.deepcopy(self.spec);self.draw();self.assertEqual(self.batch.call_count,3)
    def test_visibility_drag_and_empty_results_never_keep_old_lines(self):
        self.draw();self.visible={'B'};self.draw();self.assertEqual(len(self.uploads[-1]),2)
        previous=DT._internal_pts['batch'];previous.draw.reset_mock()
        self.state['drag']={'names':['B']};self.draw();self.draw()
        self.assertIsNone(DT._internal_pts['batch']);previous.draw.assert_not_called()
        self.state['drag']=None;self.draw();self.assertEqual(self.batch.call_count,3)
        np.testing.assert_allclose(self.uploads[-1],[[0,.1,0],[.1,.1,0]])
    def test_layout_transform_rebuilds_but_source_points_stay_unchanged(self):
        old=copy.deepcopy(self.spec);self.draw();self.matrix=Matrix.Translation((2,3,0));self.draw()
        np.testing.assert_allclose(self.uploads[-1],[[2,3,0],[2.1,3,0],[2,3.1,0],[2.1,3.1,0]])
        self.assertEqual(self.spec,old)
    def test_failed_upload_does_not_mark_a_new_generation_as_ready(self):
        self.draw();old=DT._internal_pts.copy();DT.store.GEN[0]+=1
        upload=self.batch.side_effect;self.batch.side_effect=RuntimeError('injected upload failure')
        with self.assertRaises(RuntimeError):self.draw()
        self.assertEqual(DT._internal_pts,old)
        self.batch.side_effect=upload;self.draw();self.assertEqual(len(self.uploads),2)
    def test_explicit_clear_drops_document_and_gpu_references(self):
        self.draw();DT._clear_internal_points()
        self.assertIsNone(DT._internal_pts['src']);self.assertIsNone(DT._internal_pts['batch'])
        self.draw();self.assertEqual(self.batch.call_count,2)


if __name__=='__main__':unittest.main()
