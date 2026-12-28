# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild as Curves in Blender (0.8.0, core/trace.py): the row is on a piece's and an internal line's right-click
menu and in the Tool tab's Actions (one table); it rebuilds the selected pieces, or the picked line; grayed with its
reason when there is nothing to rebuild; a piece read from a BOM is rebuilt too; one undo step brings the points
back.

Run: blender -b --factory-startup --python tests/test_trace_curves_blender.py -- <folder holding ac9_cloth_sim>
"""
import sys
import unittest

import bpy
import numpy as np

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import ac9_cloth_sim as A
from ac9_cloth_sim import draft_tool as DT, pattern_view as PV, store as ST, selection as SEL
from ac9_cloth_sim.core import draft as D, spec as S, iline as IL
A.register()

OP = "ac9_cloth_sim.trace_curves"


def dense_spec():
    sp = S.new_spec('Trace')
    top = S.resample(D.bezier([200, 300], [140, 340], [60, 340], [0, 300], 800), 600)
    sp['pieces'] = [{'name': 'P', 'enabled': True, 'edges': [
        {'id': 'E1', 'pts': [[0, 0], [200, 0]]}, {'id': 'E2', 'pts': [[200, 0], [200, 300]]},
        {'id': 'E3', 'pts': D._r(top)}, {'id': 'E4', 'pts': [[0, 300], [0, 0]]}]},
        {'name': 'Q', 'enabled': True, 'edges': [
            {'id': 'E1', 'pts': [[300, 0], [400, 0]]}, {'id': 'E2', 'pts': [[400, 0], [400, 100]]},
            {'id': 'E3', 'pts': [[400, 100], [300, 100]]}, {'id': 'E4', 'pts': [[300, 100], [300, 0]]}]}]
    line = D.add_internal(sp, 'P', D._r(D.bezier([30, 60], [70, 140], [120, 20], [170, 100], 300)), mirror=False)
    sp['seams'] = [{'id': 'S1', 'a': {'piece': 'P', 'from': ['E3', 0.2], 'to': ['E3', 0.9], 'dir': 1},
                    'b': {'piece': 'Q', 'from': ['E3', 0.0], 'to': ['E3', 1.0], 'dir': -1},
                    'source': 'user', 'enabled': True}]
    return sp, line


class TraceCurves(unittest.TestCase):
    def setUp(self):
        self.ctx = bpy.context
        self.sp, self.line = dense_spec()
        ST.new_text(self.ctx, 'Trace')
        ST.put(self.ctx, self.sp)
        PV.rebuild(self.ctx, self.sp, ST.get(self.ctx)[1], switch_document=True)
        DT.select_internal(self.ctx)

    def tearDown(self):
        DT.select_internal(self.ctx)
        coll = bpy.data.collections.get(PV.COLL_NAME)
        for ob in list(coll.objects) if coll is not None else []:
            bpy.data.objects.remove(ob, do_unlink=True)
        for t in list(bpy.data.texts):
            bpy.data.texts.remove(t)
        self.ctx.scene.ac9_cloth_sim.spec_text = None
        ST.invalidate()

    def spec(self):
        ST.invalidate()
        return ST.get(self.ctx)[0]

    def select(self, names):
        SEL.apply(self.ctx, names, 'SET', active=names[0], interaction=True)

    def test_piece_row_rebuilds_the_selected_pieces(self):
        for tool in ('EDIT_PATTERN', 'TRANSFORM_PATTERN'):
            rows = [r for r in DT.menu_items(self.sp, ('piece', 'P'), tool) if r is not None]
            self.assertIn(OP, [r[1] for r in rows])
        # Setup > Import has it, not the Tool tab (user 2026-12-25)
        self.assertNotIn(OP, [r[1] for r in DT.panel_rows(self.sp, [('piece', 'P')], can_run=lambda op: False) if r])
        self.select(['Q'])                               # nothing to rebuild: grayed, with its reason
        self.assertFalse(bpy.ops.ac9_cloth_sim.trace_curves.poll())
        self.select(['P'])
        self.assertTrue(bpy.ops.ac9_cloth_sim.trace_curves.poll())
        self.assertEqual(bpy.ops.ac9_cloth_sim.trace_curves('EXEC_DEFAULT'), {'FINISHED'})
        sp = self.spec()
        pc = D.piece(sp, 'P')
        self.assertLess(sum(len(e['pts']) for e in pc['edges']), 200)
        self.assertTrue(any(e.get('ctrl') for e in pc['edges']))
        self.assertTrue(IL.shape(D.internal(pc, self.line))[3])
        self.assertEqual(S.check(sp), [])
        self.assertTrue(PV.integrity(self.ctx, sp)['ok'])
        self.assertFalse(bpy.ops.ac9_cloth_sim.trace_curves.poll())        # pressed again: nothing left

    def test_nothing_selected_is_every_piece_after_a_question(self):
        sp = self.spec()
        D.piece(sp, 'Q')['edges'][0]['pts'] = D._r(np.c_[np.linspace(300, 400, 400),
                                                         3 * np.sin(np.linspace(0, np.pi, 400))])
        ST.put(self.ctx, sp)
        ask = lambda: DT.AC9_OT_SimTraceCurves._question(self.ctx, 'PIECES')
        self.select(['P'])
        self.assertIsNone(ask())
        SEL.apply(self.ctx, [], 'SET', active=None, interaction=True)
        self.assertIn('2', ask()[0])
        self.assertTrue(bpy.ops.ac9_cloth_sim.trace_curves.poll())
        self.assertEqual(bpy.ops.ac9_cloth_sim.trace_curves('EXEC_DEFAULT', target='PIECES'), {'FINISHED'})
        self.assertEqual(DT.traceable(self.spec()), frozenset())
        self.assertFalse(bpy.ops.ac9_cloth_sim.trace_curves.poll())

    def test_bom_piece_is_rebuilt(self):
        sp = self.spec()
        D.piece(sp, 'P')['bom'] = {'idx': 0}
        ST.put(self.ctx, sp)
        self.select(['P'])
        self.assertTrue(bpy.ops.ac9_cloth_sim.trace_curves.poll())
        self.assertEqual(bpy.ops.ac9_cloth_sim.trace_curves('EXEC_DEFAULT'), {'FINISHED'})
        self.assertTrue(D.piece(self.spec(), 'P')['bom'].get('ends'))

    def test_line_row_rebuilds_the_line(self):
        for tool in ('EDIT_PATTERN', None):
            hit = ('iline', 'P', self.line, 0) if tool else ('iline', 'P', self.line)
            rows = [r for r in DT.menu_items(self.sp, hit, tool) if r is not None]
            self.assertIn(OP, [r[1] for r in rows], tool)
        DT.select_internal(self.ctx, 'P', self.line)
        self.assertTrue(bpy.ops.ac9_cloth_sim.trace_curves.poll())
        self.assertEqual(bpy.ops.ac9_cloth_sim.trace_curves('EXEC_DEFAULT'), {'FINISHED'})
        sp = self.spec()
        pc = D.piece(sp, 'P')
        self.assertTrue(IL.shape(D.internal(pc, self.line))[3])
        self.assertGreater(len(D.piece(sp, 'P')['edges'][2]['pts']), 100)  # the outline is not the line's
        rows = DT.shown_rows(DT.menu_items(sp, ('iline', 'P', self.line, 0), 'EDIT_PATTERN'))
        self.assertNotIn(OP, [r[1] for r in rows if r])                    # nothing left on this line: no row
        self.assertEqual(bpy.ops.ac9_cloth_sim.trace_curves('EXEC_DEFAULT', target='LINES'), {'CANCELLED'})

    def test_a_line_picked_before_does_not_take_over_the_piece_row(self):
        sp = self.spec()
        q = D.piece(sp, 'Q')
        q['edges'][0]['pts'] = D._r(np.c_[np.linspace(300, 400, 400), 3 * np.sin(np.linspace(0, np.pi, 400))])
        ST.put(self.ctx, sp)
        short = D.add_internal(sp, 'P', [[20, 20], [40, 30], [60, 20]], mirror=False)   # 3 points: nothing to do
        ST.put(self.ctx, sp)
        DT.select_internal(self.ctx, 'P', short)
        self.select(['Q'])                                # Q right-clicked: its row
        self.assertTrue(bpy.ops.ac9_cloth_sim.trace_curves.poll())
        self.assertEqual(bpy.ops.ac9_cloth_sim.trace_curves('EXEC_DEFAULT', target='PIECES'), {'FINISHED'})
        sp = self.spec()
        self.assertLess(len(D.piece(sp, 'Q')['edges'][0]['pts']), 100)
        self.assertFalse(IL.shape(D.internal(D.piece(sp, 'P'), self.line))[3])   # P untouched
        DT.select_internal(self.ctx, 'P', self.line)      # P's line picked, Q selected: the Tool tab's row acts on Q
        self.select(['Q'])
        bpy.ops.ac9_cloth_sim.trace_curves('EXEC_DEFAULT')
        self.assertFalse(IL.shape(D.internal(D.piece(self.spec(), 'P'), self.line))[3])

    def test_one_undo_brings_the_points_back(self):
        before = S.dumps(self.spec())
        self.select(['P'])
        bpy.ops.ed.undo_push(message='before')
        self.assertEqual(bpy.ops.ac9_cloth_sim.trace_curves('EXEC_DEFAULT', True), {'FINISHED'})
        self.assertNotEqual(S.dumps(self.spec()), before)
        bpy.ops.ed.undo()
        self.assertEqual(S.dumps(self.spec()), before)


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TraceCurves))
if not result.wasSuccessful():
    raise RuntimeError('Rebuild as Curves in Blender failed')
