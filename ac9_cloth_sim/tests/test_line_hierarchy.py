"""Routine marks may use a thinner batch; warnings, disabled and selected seams keep their original geometry."""
import unittest
from contextlib import ExitStack
from types import SimpleNamespace as NS
from unittest.mock import patch
import bpy
import numpy as np
from mathutils import Matrix
from ac9_cloth_sim import overlay as O, display_state as DS, dress, store
from ac9_cloth_sim.core import draft


class LineHierarchy(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.sm={'id':'S','a':{'piece':'A'},'b':{'piece':'B'}}
        self.spec={'pieces':[{'name':n} for n in ('A','B')],'seams':[self.sm]}
        self.outlines={n:NS(B=np.array([[0.,0.],[100.,0.],[100.,100.]])) for n in ('A','B')}
        self.ctx=NS(scene=NS(ac9_cloth_sim=NS(body=None,seam_index=0,show_guides=False),
                             unit_settings=NS(length_unit='MILLIMETERS')))
        self.active=None;self.visible=frozenset(('A','B'))
        def bind(obj,name,**kw):self.stack.enter_context(patch.object(obj,name,**kw))
        bind(O.VV,'pattern_names',side_effect=lambda *a:self.visible)
        bind(O.VV,'world_names',return_value=frozenset());bind(O.VV,'allows_world',return_value=False)
        bind(DS,'snapshot',return_value={n:dict(source='none',solid=False) for n in self.visible})
        bind(DS,'result_names',return_value=frozenset());bind(dress,'garment',return_value=None)
        bind(O,'light_paper',return_value=False);bind(O.PV,'layout_matrix',return_value=Matrix.Identity(4))
        bind(store,'active_seam',side_effect=lambda *a:self.active);bind(store,'seam_more',new=[])
        bind(store,'_cache',new={'key':'one'});bind(O,'_geo_views',new={});bind(O,'_geo',new={'key':None})
        bind(O,'wrap_radii',return_value={});bind(draft,'symmetric_edit',return_value=None)
        bind(O,'pattern_color',return_value=(.1,.4,.5,1.))
        bind(O.S,'side_polyline',side_effect=lambda spec,side,*a,**kw:np.array([[0.,0.],[100.,0.]])+[0,100 if side['piece']=='B' else 0])
    def build(self):return O._build(self.ctx,self.spec,self.outlines)
    def test_only_direction_marks_move_to_thin_batch_with_positions_and_colors_intact(self):
        g=self.build()
        expected=[]
        for y in (0.,.1):
            p=np.array([[0.,y,0.],[.1,y,0.]])
            expected.extend(O._arrow(p)+O._tick(p))
        np.testing.assert_allclose(g['decor'],expected)
        np.testing.assert_allclose(g['pos'],[[0,0,0],[.1,0,0],[0,.1,0],[.1,.1,0]])
        self.assertEqual(len(g['dcol']),len(expected));self.assertTrue(all(c==(.1,.4,.5,1.) for c in g['dcol']))
        self.assertIs(g,self.build())
    def test_flagged_seam_protects_both_sides_after_one_warning_is_consumed(self):
        self.sm['check']=True;g=self.build()
        self.assertEqual(g['decor'],[]);self.assertEqual(len(g['pos']),16);self.assertEqual(len(g['checks']),1)
    def test_disabled_marks_remain_with_body_and_off_color(self):
        self.sm['enabled']=False;g=self.build()
        self.assertEqual(g['decor'],[]);self.assertEqual(len(g['pos']),16)
        self.assertTrue(all(c==O.OFF for c in g['col']))
    def test_selected_seam_keeps_all_original_marks_and_ab_labels(self):
        self.active=self.sm;g=self.build()
        self.assertEqual(g['decor'],[]);self.assertEqual(g['pos'],[]);self.assertEqual(len(g['apos']),16)
        self.assertEqual(len(g['alab']),3)
    def test_visibility_and_empty_data_do_not_leave_decorations(self):
        self.visible=frozenset();g=self.build()
        self.assertEqual(g['decor'],[]);self.assertEqual(g['pos'],[])
