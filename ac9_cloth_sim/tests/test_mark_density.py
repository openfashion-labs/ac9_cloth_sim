"""Screen-space density changes glyph size, never their positions, count or picking radius."""
import unittest
import bpy
import copy
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from mathutils import Matrix
from ac9_cloth_sim import draft_tool as D


class MarkDensity(unittest.TestCase):
    def test_sparse_unchanged(self):
        self.assertEqual(D._nearby_mark_scales([(0, 0), (100, 100)], [4, 7]), [1, 1])

    def test_dense_cross_cell_and_negative(self):
        self.assertEqual(D._nearby_mark_scales([(-.1, 0), (.1, 0)], [4, 4]), [.6, .6])

    def test_coincident_layers_are_one_symbol(self):
        self.assertEqual(D._nearby_mark_scales([(0, 0), (0, 0), (100, 0)], [4, 7, 4]), [1, 1, 1])

    def test_continuous_and_translation_invariant(self):
        sizes = [D._nearby_mark_scales([(0, 0), (x, 0)], [4, 4])[0] for x in (4.8, 5.6, 6.4, 7.2, 8)]
        for got, expected in zip(sizes, (.6, .7, .8, .9, 1)):
            self.assertAlmostEqual(got, expected)
        a = D._nearby_mark_scales([(100, -20), (106.4, -20)], [4, 4])
        b = D._nearby_mark_scales([(0, 0), (6.4, 0)], [4, 4])
        for x, y in zip(a, b): self.assertAlmostEqual(x, y)

    def test_empty(self):
        self.assertEqual(D._nearby_mark_scales([], []), [])


class BaseGlyphCache(unittest.TestCase):
    def setUp(self):
        self.spec={'pieces':[{'name':'A','internals':[]}]};self.visible={'A'};self.focus=frozenset()
        self.ctx=NS(region=NS(width=800,height=600),region_data=NS(view_perspective='ORTHO',perspective_matrix=Matrix.Identity(4)))
        self.matrix=Matrix.Identity(4);self.old_gen=D.store.GEN[0];self.state={'drag':None}
        self.drawn=Mock();self.shader=Mock()
        def marks(ctx, points, color, *args, batches=None, **kwargs):
            if points and batches is not None:batches.append((self.shader,self.drawn,False,color))
        self.marks=Mock(side_effect=marks)
        self.patches=[patch.object(D.store,'get',side_effect=lambda ctx:(self.spec,None)),
                      patch.object(D.VV,'pattern_names',side_effect=lambda *a:self.visible),
                      patch.object(D.PV,'layout_matrix',side_effect=lambda ctx:self.matrix),
                      patch.object(D.D,'corners',return_value=[[0,0],[10,0],[10,10]]),
                      patch.object(D,'drawing_vertex_groups',return_value=[]),
                      patch.object(D,'_mark_focus',side_effect=lambda *a:self.focus),
                      patch.object(D,'_state',self.state),patch.object(D,'_marks',self.marks),
                      patch.object(D,'gpu',NS(state=Mock()))]
        for p in self.patches:p.start()
        D._clear_mark_density()
    def tearDown(self):
        D._clear_mark_density();D.store.GEN[0]=self.old_gen
        for p in reversed(self.patches):p.stop()
    def test_pan_reuses_while_zoom_focus_generation_and_owner_refresh(self):
        D._draw_all_corners(self.ctx)
        self.ctx.region_data.perspective_matrix=Matrix.Translation((.1,.2,0))
        with patch.object(D,'to_world',side_effect=AssertionError('a pan must reuse glyph geometry')):
            D._draw_all_corners(self.ctx)
        self.assertEqual(self.marks.call_count,4);self.drawn.draw.assert_called_once_with(self.shader)
        self.ctx.region_data.perspective_matrix=Matrix.Diagonal((2,2,1,1));D._draw_all_corners(self.ctx)
        self.focus=frozenset(('A',));D._draw_all_corners(self.ctx)
        D.store.GEN[0]+=1;D._draw_all_corners(self.ctx)
        self.spec=copy.deepcopy(self.spec);D._draw_all_corners(self.ctx)
        self.assertEqual(self.marks.call_count,20)
    def test_empty_visibility_never_draws_previous_glyphs(self):
        D._draw_all_corners(self.ctx);self.visible=set();D._draw_all_corners(self.ctx)
        self.drawn.draw.reset_mock();D._draw_all_corners(self.ctx)
        self.drawn.draw.assert_not_called();self.assertEqual(D._base_mark_cache['batches'],[])
    def test_four_groups_are_published_only_after_success(self):
        D._draw_all_corners(self.ctx);old=D._base_mark_cache.copy();D.store.GEN[0]+=1
        build=self.marks.side_effect;self.marks.side_effect=RuntimeError('injected glyph upload failure')
        with self.assertRaises(RuntimeError):D._draw_all_corners(self.ctx)
        self.assertEqual(D._base_mark_cache,old)
        self.marks.side_effect=build;D._draw_all_corners(self.ctx)
        self.assertNotEqual(D._base_mark_cache['key'],old['key'])
    def test_clear_releases_document_and_batches(self):
        D._draw_all_corners(self.ctx);D._clear_mark_density()
        self.assertIsNone(D._base_mark_cache['src']);self.assertIsNone(D._base_mark_cache['batches'])
