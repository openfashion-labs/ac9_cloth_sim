"""Read-only gates keep membership/hover/selection semantics while avoiding unused lookups."""
import unittest
from contextlib import ExitStack
from types import SimpleNamespace as NS
from unittest.mock import patch
import bpy,numpy as np
from ac9_cloth_sim import view_visibility as V,draft_tool as T,shape_tool as SH,walk_ui as W,seam_edit_tool as E

class PatternGate(unittest.TestCase):
    def test_visible_layout_needs_no_piece_enumeration(self):
        layout=object();ctx=object()
        with patch.object(V,'_space',return_value=object()),patch.object(V.PV,'layout_empty',return_value=layout),patch.object(V,'_in_scene',return_value=True),patch.object(V,'object_decoration_allowed',return_value=True),patch.object(V.PV,'piece_objects') as lookup:
            self.assertTrue(V.allows_pattern(ctx));lookup.assert_not_called()
    def test_fallback_matches_original_owner_disjunction_in_every_case(self):
        layout,a,b=object(),object(),object()
        # Layout visibility, its scene membership, visible owners and owner membership are independent.
        for has_layout in (False,True):
            for layout_here in (False,True):
                for layout_visible in (False,True):
                    for owners in ({},{'A':a},{'A':a,'B':b}):
                        for a_here,a_visible,b_here,b_visible in ((False,False,False,False),(True,False,True,False),(True,True,False,False),(False,True,True,True)):
                            lay=layout if has_layout else None
                            here={layout:layout_here,a:a_here,b:b_here,None:False};visible={layout:layout_visible,a:a_visible,b:b_visible,None:False}
                            original=[o for o in owners.values() if here[o]]
                            if here[lay]:original.append(lay)
                            expected=not original or any(visible[o] for o in original)
                            with patch.object(V,'_space',return_value=object()),patch.object(V.PV,'layout_empty',return_value=lay),patch.object(V.PV,'piece_objects',return_value=owners),patch.object(V,'_in_scene',side_effect=lambda c,o,members=None:here[o]),patch.object(V,'object_decoration_allowed',side_effect=lambda c,o,**k:visible[o]):
                                self.assertEqual(V.allows_pattern(object()),expected)
    def test_no_viewport_retains_legacy_domain_without_scene_reads(self):
        with patch.object(V,'_space',return_value=None),patch.object(V.PV,'layout_empty') as layout:
            self.assertTrue(V.allows_pattern(object()));layout.assert_not_called()

class ToolGates(unittest.TestCase):
    def setUp(self):self.ctx=NS(area=NS(as_pointer=lambda:17),region_data=object(),scene=NS(ac9_cloth_sim=NS()))
    def test_no_hover_and_foreign_area_do_not_query_visibility(self):
        for drag,hover,hover_area in ((None,None,None),(None,('piece','P'),99),({'area':99},None,None)):
            with patch.dict(T._state,drag=drag,hover=hover,hover_area=hover_area),patch.object(T.VV,'allows_pattern') as visible:
                self.assertIsNone(T._view_state(self.ctx));visible.assert_not_called()
    def test_hover_and_preview_still_require_membership(self):
        spec={'pieces':[]};hover=('piece','P');preview={'pieces':[{'name':'P'}]}
        with patch.dict(T._state,drag=None,hover=hover,hover_area=None),patch.object(T,'tool_active',return_value=True),patch.object(T.store,'get',return_value=(spec,{})),patch.object(T.VV,'allows_pattern',return_value=True),patch.object(T.VV,'pattern_names',return_value={'P'}):
            self.assertEqual(T._view_state(self.ctx),(spec,['P'],hover,False,False))
        drag={'area':17,'spec':spec,'preview':preview,'names':['P','Q'],'grab':hover,'bad':True}
        with patch.dict(T._state,drag=drag,hover=None),patch.object(T.VV,'allows_pattern',return_value=True),patch.object(T.VV,'pattern_names',return_value={'P'}):
            self.assertEqual(T._view_state(self.ctx),(preview,['P'],hover,True,True))
        with patch.dict(T._state,drag=drag,hover=None),patch.object(T.VV,'allows_pattern',return_value=False):self.assertIsNone(T._view_state(self.ctx))
    def test_empty_selection_skips_visibility_but_keeps_frame_memory_check(self):
        with patch.object(T,'picked_pieces',return_value=[]),patch.object(T,'picked_lines',return_value=[]),patch.object(T.VV,'pattern_names') as names:
            self.assertEqual(T.whole_selection(self.ctx,{}),([],[]));names.assert_not_called()
        with patch.object(T,'tool_mode',return_value='TRANSFORM'),patch.object(T.VV,'allows_pattern',return_value=True),patch.object(T,'whole_selection',return_value=([],[])),patch.object(T,'_frame_points',return_value=np.empty((0,2))),patch.object(T,'_frame_key') as memory:
            self.assertIsNone(T.whole_frame(self.ctx,{'pieces':[]}));memory.assert_called_once()
    def test_selected_hidden_pieces_and_lines_keep_filter_order(self):
        with patch.object(T,'picked_pieces',return_value=['Q','P']),patch.object(T,'picked_lines',return_value=[('edge','P',1),('iline','Q',2),('iline','R',3),('iline','S',4)]),patch.object(T.VV,'pattern_names',return_value={'P','R','S'}):
            self.assertEqual(T.whole_selection(self.ctx,{}),(['P'],[('R',3),('S',4)]))
    def test_empty_marks_off_grid_and_unused_seam_tool_skip_lookup(self):
        with patch.object(SH,'bpy',NS(context=self.ctx)),patch.dict(SH._marks,mark=None,gaps=[]),patch.object(SH.VV,'allows_pattern') as visible:
            SH._draw_mark();visible.assert_not_called()
        with patch.object(SH,'bpy',NS(context=self.ctx)),patch.dict(T.fold_marks,points=None,key=None),patch.object(SH.VV,'allows_pattern') as visible:
            SH._draw_fold();visible.assert_not_called()
        with patch.object(SH,'bpy',NS(context=self.ctx)),patch.object(SH,'grid_shown',return_value=False),patch.object(SH.VV,'allows_pattern') as visible:
            SH._draw_grid();visible.assert_not_called()
        with patch.object(E,'bpy',NS(context=self.ctx)),patch.dict(E._state,drag=None),patch.object(E,'tool_active',return_value=False),patch.object(E.VV,'allows_pattern') as visible:
            E._draw_view();visible.assert_not_called()
    def test_notches_off_skip_both_walk_callbacks(self):
        with patch.object(W,'bpy',NS(context=self.ctx)),patch.object(W.overlay,'shows',return_value=False),patch.object(W.VV,'allows_pattern') as visible:
            W._draw_view();W._draw_px();visible.assert_not_called()

if __name__=='__main__':unittest.main()
