"""Clone and Unlink Clone (0.8.0): the piece's right-click rows and what the two commands do. Runs in Blender."""
import inspect
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import bpy

from ac9_cloth_sim import draft_tool as T
from ac9_cloth_sim.core import clones as CL, draft as D, spec as S


def fixture():
    sp = S.new_spec('Clone commands')
    D.add_polygon(sp, [[0, 0], [200, 0], [200, 100], [0, 100]], name='A')
    return sp


class CloneCommands(unittest.TestCase):
    def test_the_piece_menu_has_both_rows(self):
        sp = fixture()
        for tool in ('EDIT_PATTERN', 'TRANSFORM_PATTERN'):
            ops = [r[1] for r in T.menu_items(sp, ('piece', 'A'), tool) if r]
            self.assertIn('ac9_cloth_sim.clone_pieces', ops)
            self.assertIn('ac9_cloth_sim.unlink_clone', ops)

    def test_clone_then_unlink(self):
        sp = fixture()
        op = SimpleNamespace(_copy_event=None)
        with patch.object(T.SEL, 'pattern_pieces', return_value=['A']), \
                patch.object(T.SEL, 'lead', return_value=None):
            sp2, made, active = T.AC9_OT_SimClonePieces._copy_build(op, bpy.context, sp)
        self.assertEqual(len(made), 1)
        self.assertEqual(CL.siblings(sp2, 'A'), made)
        out = {}
        un = SimpleNamespace(report=lambda *a: None)
        with patch.object(T.store, 'get', return_value=(sp2, {})), \
                patch.object(T.SEL, 'pattern_pieces', return_value=[made[0]]), \
                patch.object(T, 'commit', side_effect=lambda c, s, names, **k: out.update(spec=s)):
            self.assertTrue(T.AC9_OT_SimUnlinkClone.poll(bpy.context))
            self.assertEqual(inspect.unwrap(T.AC9_OT_SimUnlinkClone.execute)(un, bpy.context), {'FINISHED'})
        self.assertNotIn('clones', out['spec'])
        with patch.object(T.store, 'get', return_value=(out['spec'], {})), \
                patch.object(T.SEL, 'pattern_pieces', return_value=['A']):
            self.assertFalse(T.AC9_OT_SimUnlinkClone.poll(bpy.context))

    def test_a_pair_piece_greys_clone(self):
        sp = fixture()
        D.mirror_copy(sp, 'A')
        with patch.object(T.store, 'get', return_value=(sp, {})), \
                patch.object(T.SEL, 'pattern_pieces', return_value=['A']):
            self.assertFalse(T.AC9_OT_SimClonePieces.poll(bpy.context))


class CloneNotes(unittest.TestCase):
    """What an edit of clones has to say is seen, whatever the operator does with commit's return value."""
    def setUp(self):
        from ac9_cloth_sim import store as ST
        self.ctx = bpy.context
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        sp = fixture()
        CL.clone(sp, ['A'])
        self.b = CL.siblings(sp, 'A')[0]
        ST.new_text(self.ctx, sp['name'])
        T.commit(self.ctx, sp, ['A', self.b])
        ST.take_notes()

    def scale(self):
        from ac9_cloth_sim import store as ST
        return bpy.ops.ac9_cloth_sim.pattern_scale('EXEC_DEFAULT', True, piece='A', factor=1.5,
                                                   owner_scene=str(self.ctx.scene.session_uid),
                                                   owner_text=str(ST.text(self.ctx).session_uid))

    def test_a_refused_edit_warns_and_the_link_and_the_pattern_stay(self):
        from ac9_cloth_sim import messages as MSG, store as ST, undo_guard as UG
        sp = S.loads(S.dumps(ST.get(self.ctx)[0]))
        D.piece(sp, self.b)['edges'][1]['pts'][0][0] += 30.0          # an older version edited one of them
        ST.text(self.ctx).from_string(S.dumps(sp)); ST.invalidate()
        was, warned, tell = ST.text(self.ctx).as_string(), [], UG._tell

        def seen(op):
            warned.extend(ST._notes)
            tell(op)
        with patch.object(UG, '_tell', seen), patch.object(T, 'report_commit', lambda *a: None):
            self.scale()                                              # as an operator that drops commit's line
        self.assertEqual(ST.text(self.ctx).as_string(), was)
        self.assertEqual(len(warned), 1)
        self.assertIn('different shapes', str(warned[0]))
        self.assertEqual(ST._notes, [])
        self.assertEqual(CL.siblings(ST.get(self.ctx)[0], 'A'), [self.b])
        said = []                                                     # said by the operator itself: not twice
        with patch.object(UG, '_tell', lambda op: said.extend(ST._notes)):
            self.scale()
        self.assertEqual(said, [])
        now = ST.get(self.ctx)[0]                                     # made in the pattern read, refused: not kept there
        D.move_corners(now, 'A', {1: (20.0, 0.0)})
        self.assertIn('Not applied', str(T.commit(self.ctx, now, ['A'])))
        self.assertEqual(S.dumps(ST.get(self.ctx)[0]), S.dumps(S.loads(was)))
        self.assertEqual(ST._notes, [])                               # outside operators: the status only

    def test_an_edit_made_in_the_very_pattern_read_reaches_the_clone(self):
        from ac9_cloth_sim import store as ST
        for write in (lambda sp: ST.put(self.ctx, sp), lambda sp: T.commit(self.ctx, sp, ['A'])):
            sp = ST.get(self.ctx)[0]
            D.move_corners(sp, 'A', {1: (20.0, 0.0)})
            write(sp)
            ST.invalidate()
            sp = ST.get(self.ctx)[0]
            self.assertEqual((CL.apart(sp), CL.siblings(sp, 'A')), ([], [self.b]))

    def test_a_plain_edit_says_nothing(self):
        from ac9_cloth_sim import store as ST
        with patch.object(ST, 'tell', side_effect=lambda c, lines: self.assertFalse(lines)):
            self.assertEqual(self.scale(), {'FINISHED'})


class CloneUndo(unittest.TestCase):
    def test_a_clone_edit_undoes_and_redoes_as_one_step(self):
        from ac9_cloth_sim import store as ST
        ctx = bpy.context
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        sp = fixture()
        CL.clone(sp, ['A'])
        b = CL.siblings(sp, 'A')[0]
        ST.new_text(ctx, sp['name'])
        T.commit(ctx, sp, ['A', b])
        bpy.ops.ed.undo_push(message='made')
        width = lambda: float(np.ptp(np.asarray(D.corners(D.piece(ST.get(ctx)[0], b)), float)[:, 0]))
        self.assertAlmostEqual(width(), 200.0, 3)
        end = bpy.ops.ac9_cloth_sim.pattern_scale('EXEC_DEFAULT', True, piece='A', factor=1.5,
                                                  owner_scene=str(ctx.scene.session_uid),
                                                  owner_text=str(ST.text(ctx).session_uid))
        self.assertEqual(end, {'FINISHED'})
        self.assertAlmostEqual(width(), 300.0, 3)
        bpy.ops.ed.undo()
        ST.invalidate()
        self.assertAlmostEqual(width(), 200.0, 3)
        bpy.ops.ed.redo()
        ST.invalidate()
        self.assertAlmostEqual(width(), 300.0, 3)


class ArrayCommands(unittest.TestCase):
    def test_the_piece_menu_has_the_array_rows(self):
        sp = fixture()
        ops = [r[1] for r in T.menu_items(sp, ('piece', 'A'), 'EDIT_PATTERN') if r]
        self.assertIn('ac9_cloth_sim.array_pieces', ops)
        self.assertIn('ac9_cloth_sim.array_settings', ops)
        panel = {r[1] for r in T.panel_rows(sp, [('piece', 'A')]) if r}
        self.assertTrue({'ac9_cloth_sim.clone_pieces', 'ac9_cloth_sim.unlink_clone',
                         'ac9_cloth_sim.array_pieces', 'ac9_cloth_sim.array_settings'} <= panel)

    def test_settings_follow_the_active_array_among_selected_pieces(self):
        from ac9_cloth_sim.core import arrays as AR
        sp = fixture()
        D.add_polygon(sp, [[0, 300], [200, 300], [200, 400], [0, 400]], name='B')
        AR.make(sp, 'A')
        AR.make(sp, 'B')
        with patch.object(T.SEL, 'pattern_pieces', return_value=['A', 'B']), patch.object(T.SEL, 'lead', return_value='B'):
            self.assertEqual(T.AC9_OT_SimArraySettings._target(bpy.context, sp), 'B')

    def _put(self, sp):
        from ac9_cloth_sim import store as ST
        ctx = bpy.context
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        ST.new_text(ctx, sp['name'])
        T.commit(ctx, sp, [p['name'] for p in sp['pieces']])
        sel = patch.object(T.SEL, 'pattern_pieces', return_value=['A'])
        sel.start()
        self.addCleanup(sel.stop)

    def _settings(self, **kw):
        a = dict(piece='A', count=2, rows=1, step=(250.0, 0.0), row_step=(0.0, 0.0))
        a.update(kw)
        return bpy.ops.ac9_cloth_sim.array_settings('EXEC_DEFAULT', True, **a)

    def test_a_count_change_keeps_a_piece_moved_by_hand(self):
        from ac9_cloth_sim import store as ST
        from ac9_cloth_sim.core import arrays as AR
        sp = fixture()
        made, _ = AR.make(sp, 'A', (3, 1), ((250.0, 0.0), (0.0, 0.0)))
        D.transform_piece(sp, made[0], shift=(0.0, 30.0))
        self._put(sp)
        c = D.piece_center(D.piece(ST.get(bpy.context)[0], made[0])).copy()
        self.assertEqual(self._settings(count=4), {'FINISHED'})
        np.testing.assert_allclose(D.piece_center(D.piece(ST.get(bpy.context)[0], made[0])), c, atol=1e-6)

    def test_count_only_preserves_manual_positions_after_rna_rounding(self):
        from ac9_cloth_sim import store as ST
        from ac9_cloth_sim.core import arrays as AR
        sp = fixture()
        step = 1024.0003
        made, _ = AR.make(sp, 'A', (2, 1), ((step, 0), (0, 0)))
        D.transform_piece(sp, made[0], shift=(0, 30))
        self._put(sp)
        self.assertEqual(self._settings(count=3, step=(step, 0)), {'FINISHED'})
        after = ST.get(bpy.context)[0]
        self.assertEqual(D.piece(after, made[0]), D.piece(sp, made[0]))
        self.assertEqual(AR.group(after, 'A')['array']['step'][0][0], step)

    def test_a_refused_setting_changes_nothing(self):
        from ac9_cloth_sim import store as ST
        from ac9_cloth_sim.core import arrays as AR
        sp = fixture()
        D.add_polygon(sp, [[0, 300], [600, 300], [600, 700], [0, 700]], name='B')
        lid = D.add_internal(sp, 'B', [[50, 600], [150, 600]], mirror=False)
        e = D.piece(sp, 'A')['edges'][0]['id']
        sp['seams'].append({'id': 'U9', 'a': {'piece': 'A', 'from': [e, 0.0], 'to': [e, 0.5], 'dir': 1},
                            'b': {'piece': 'B', 'line': lid, 'from': 0.0, 'to': 1.0, 'dir': 1}, 'source': 'user'})
        AR.make(sp, 'A', (2, 1), ((120.0, 0.0), (0.0, 0.0)))
        self._put(sp)
        before = S.dumps(ST.get(bpy.context)[0])
        self.assertEqual(self._settings(count=9, step=(120.0, 0.0)), {'CANCELLED'})
        self.assertEqual(S.dumps(ST.get(bpy.context)[0]), before)

    def test_settings_add_delete_and_undo(self):
        from ac9_cloth_sim import store as ST, pattern_view as PV
        from ac9_cloth_sim.core import arrays as AR
        ctx = bpy.context
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        sp = fixture()
        made, _ = AR.make(sp, 'A', (2, 1), ((250.0, 0.0), (0.0, 0.0)))
        ST.new_text(ctx, sp['name'])
        T.commit(ctx, sp, ['A'] + made)
        bpy.ops.ed.undo_push(message='made')
        sel = patch.object(T.SEL, 'pattern_pieces', return_value=['A'])
        sel.start()
        self.addCleanup(sel.stop)
        count = lambda: len(ST.get(ctx)[0]['pieces'])
        objs = lambda: set(PV.piece_objects())
        end = bpy.ops.ac9_cloth_sim.array_settings('EXEC_DEFAULT', True, piece='A', count=4, rows=1,
                                                   step=(250.0, 0.0), row_step=(0.0, 0.0))
        self.assertEqual(end, {'FINISHED'})
        self.assertEqual(count(), 4)
        self.assertEqual(len(objs()), 4)
        bpy.ops.ac9_cloth_sim.array_settings('EXEC_DEFAULT', True, piece='A', count=1, rows=1,
                                             step=(250.0, 0.0), row_step=(0.0, 0.0))
        self.assertEqual(count(), 1)
        self.assertEqual(objs(), {'A'})
        bpy.ops.ed.undo()
        ST.invalidate()
        self.assertEqual(count(), 4)


if __name__ == '__main__':
    unittest.main()
