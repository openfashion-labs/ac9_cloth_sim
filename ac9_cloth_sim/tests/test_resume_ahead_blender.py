# SPDX-License-Identifier: GPL-3.0-or-later
"""resume_ahead in Blender: a folder made ahead from a timer changes nothing in the scene (no datablock, no Text, no
log line on the panel), is taken only for the very same inputs, is dropped on Undo and when another file opens, and
leaves nothing behind when it is dropped (no folder, no entry where it would be saved)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bpy
import numpy as np
from ac9_cloth_sim import store as ST, pattern_view as PAT, dress as DR, undo_guard as UG
from ac9_cloth_sim import result_reference as RR, control_basis as CB, job_archive as JA
from ac9_cloth_sim import resume_ahead as RA
from ac9_cloth_sim.core import spec as S, draft as D


class ResumeAhead(unittest.TestCase):
    def setUp(self):
        os.environ['AC9_RESUME_AHEAD'] = '1'
        self.addCleanup(os.environ.pop, 'AC9_RESUME_AHEAD', None)
        bpy.ops.wm.read_homefile(use_empty=True)
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        ST.invalidate()
        RA._A.update(ahead=None, armed=False, made_for=None, lite=None)
        self.temp = tempfile.TemporaryDirectory(prefix='resume_ahead_', ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        work = Path(self.temp.name)
        fast = (work / 'fast').resolve() / 'AC9_ClothSim_recovery' / 'AC9_ClothSim_jobs'
        p = patch.object(JA, '_recovery_root', lambda context: fast)
        p.start(); self.addCleanup(p.stop)
        self.ctx = bpy.context
        self.sp = S.new_spec('ResumeAhead')
        D.add_polygon(self.sp, [(0, 0), (30, 0), (30, 20), (0, 20)], name='A')
        self.sp['placement']['A'] = {'guide': 'flat', 'anchor': [15, 10],
                                     'flat': {'o': [15, 10, 100], 'R': np.eye(3).tolist()}}
        ST.new_text(self.ctx, self.sp['name']); ST.write(self.ctx, self.sp, keep=True)
        PAT.rebuild(self.ctx, *ST.get(self.ctx))
        v = np.array([[0, 0], [30, 0], [30, 20], [0, 20], [15, 10]], float)
        t = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        x = np.c_[v, [100, 100, 100, 100, 105]]
        self.run = str(work / 'run')
        RR.write_result(self.run, 'live', ['A'], [0], t, np.zeros(4, int), v, x, S.dumps(self.sp), info={})
        self.g = DR.garment_object(self.ctx, DR.garment_name(self.sp), v, t, np.zeros(4, int), x, ['A'],
                                   editing_basis={'A': CB.RESULT})
        self.g['ac9_job'] = self.run
        props = self.ctx.scene.ac9_cloth_sim
        props.native_three = True
        self.marks = []
        p3 = patch.object(RA, '_mark', lambda name, **kw: self.marks.append((name, kw)))
        p3.start(); self.addCleanup(p3.stop)

    def _make(self):
        why = RA.why_not(self.ctx, *RA._garment(self.ctx))
        if why:
            self.skipTest('this scene cannot be made ahead: ' + why)
        a = RA.make(self.ctx)
        self.assertIsNotNone(a, self.marks)
        return a

    def test_make_writes_nothing_into_the_scene(self):          # T5
        fp = UG.fingerprint()
        texts = {t.name: t.as_string() for t in bpy.data.texts}
        tail = self.ctx.scene.ac9_cloth_sim.log_tail
        a = self._make()
        self.assertEqual(UG.fingerprint(), fp)
        self.assertEqual({t.name: t.as_string() for t in bpy.data.texts}, texts)
        self.assertEqual(self.ctx.scene.ac9_cloth_sim.log_tail, tail)
        self.assertTrue(a['lines'], 'the start line kept for the press')

    def test_taken_for_the_same_inputs_only(self):               # T3
        self._make()
        self.assertIsNotNone(RA.take(self.ctx))
        changes = [
            lambda: setattr(self.ctx.scene, 'frame_current', self.ctx.scene.frame_current + 1),
            lambda: self.g.location.__setitem__(0, self.g.location[0] + 0.001),
            lambda: setattr(self.ctx.scene.ac9_cloth_sim, 'mesh_size', self.ctx.scene.ac9_cloth_sim.mesh_size + 1),
            lambda: self.g.modifiers.new('m', 'SUBSURF'),
        ]
        for change in changes:
            self._make()
            change()
            self.ctx.view_layer.update()
            self.assertIsNone(RA.take(self.ctx), change)
            self.assertIsNone(RA._A['ahead'])

    def test_every_setting_is_compared(self):                    # T3, the net
        props = self.ctx.scene.ac9_cloth_sim
        base = RA._props(props)
        missed = []
        for p in props.bl_rna.properties:
            k = p.identifier
            if k in RA.SHOWN_ONLY or k == 'rna_type' or p.is_readonly or p.type not in ('BOOLEAN', 'INT', 'FLOAT', 'STRING', 'ENUM'):
                continue
            if getattr(p, 'is_array', False) or getattr(p, 'array_length', 0):
                continue
            old = getattr(props, k)
            base = RA._props(props)                # anew: another setting's update may have set this one
            try:
                if p.type == 'BOOLEAN':
                    new = not old
                elif p.type == 'INT':
                    new = old + 1 if old < p.hard_max else old - 1
                elif p.type == 'FLOAT':
                    new = old + (1e-3 if old + 1e-3 <= p.hard_max else -1e-3)
                elif p.type == 'STRING':
                    new = old + 'x'
                else:
                    items = [i.identifier for i in p.enum_items if i.identifier != old]
                    if not items or p.is_enum_flag:
                        continue
                    new = items[0]
                setattr(props, k, new)
            except Exception:
                continue
            if getattr(props, k) != old and RA._props(props) == base:
                missed.append(k)
            try:
                setattr(props, k, old)
            except Exception:
                pass
        self.assertEqual(missed, [])

    def test_undo_drops_it(self):                                # T6
        self._make()
        RA._on_undo()
        self.assertIsNone(RA._A['ahead'])
        self.assertIsNone(RA.take(self.ctx))

    def test_dropped_leaves_nothing(self):                       # T9
        a = self._make()
        d = a['info']['dir']
        self.assertTrue(os.path.isdir(d))
        RA._A['armed'] = True
        RA._on_load()
        self.assertFalse(RA._A['armed'])
        self.assertIsNone(RA._A['ahead'])
        self.assertFalse(os.path.exists(os.path.join(d, 'job.json')))
        self.assertNotIn(str(Path(d).resolve()), JA._TARGETS)


class CarriedAhead(unittest.TestCase):
    """A pattern edit the garment has not taken (3D Follows Edits off, the default), carried into a folder of its own
    ahead and prepared: nothing written into the scene, the same bytes as the press's own carry, taken for the same
    inputs only, never for an edit that adds a piece, and no folder left when it is not taken (Fable
    REVIEW_fable_carried_ahead must 1-5)."""
    def setUp(self):
        for k, v in (('AC9_RESUME_AHEAD', '1'), ('AC9_EDIT_AHEAD_TRY', '1')):
            os.environ[k] = v
            self.addCleanup(os.environ.pop, k, None)
        from ac9_cloth_sim import draft_tool as DT
        self.DT = DT
        bpy.ops.wm.read_homefile(use_empty=True)
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        ST.invalidate()
        DT._carry_ahead_drop()
        RA._A.update(ahead=None, armed=False, made_for=None, lite=None)
        RA._A.pop('carried_kept', None)
        self.temp = tempfile.TemporaryDirectory(prefix='carried_ahead_', ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        work = Path(self.temp.name)
        fast = (work / 'fast').resolve() / 'AC9_ClothSim_recovery' / 'AC9_ClothSim_jobs'
        p = patch.object(JA, '_recovery_root', lambda context: fast)
        p.start(); self.addCleanup(p.stop)
        self.ctx = bpy.context
        self.sp = S.new_spec('CarriedAhead')
        D.add_polygon(self.sp, [(0, 0), (30, 0), (30, 20), (0, 20)], name='A')
        self.sp['placement']['A'] = {'guide': 'flat', 'anchor': [15, 10],
                                     'flat': {'o': [15, 10, 100], 'R': np.eye(3).tolist()}}
        ST.new_text(self.ctx, self.sp['name']); ST.write(self.ctx, self.sp, keep=True)
        PAT.rebuild(self.ctx, *ST.get(self.ctx))
        v = np.array([[0, 0], [30, 0], [30, 20], [0, 20], [15, 10]], float)
        t = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        x = np.c_[v, [100, 100, 100, 100, 105]]
        self.run = str(work / 'run')
        RR.write_result(self.run, 'live', ['A'], [0], t, np.zeros(4, int), v, x, S.dumps(self.sp), info={})
        self.g = DR.garment_object(self.ctx, DR.garment_name(self.sp), v, t, np.zeros(4, int), x, ['A'],
                                   editing_basis={'A': CB.RESULT})
        self.g['ac9_job'] = self.run
        props = self.ctx.scene.ac9_cloth_sim
        props.native_three = True
        props.follow_edits = False
        self.marks = []
        p3 = patch.object(RA, '_mark', lambda name, **kw: self.marks.append((name, kw)))
        p3.start(); self.addCleanup(p3.stop)

    def edit(self, add_piece=False):
        import copy
        DT = self.DT
        old = ST.get(self.ctx)[0]; new = copy.deepcopy(old)
        pc = next(p for p in new['pieces'] if p['name'] == 'A')
        low = min(pc['edges'], key=lambda e: float(np.mean(np.array(e['pts'], float)[:, 1])))
        changed = set(DT.move_lines(new, [('edge', 'A', low['id'])], (0.0, -3.0)))
        if add_piece:                              # a piece the last result does not have
            D.add_polygon(new, [(50, 0), (70, 0), (70, 20), (50, 20)], name='B')
            new['placement']['B'] = {'guide': 'flat', 'anchor': [60, 10],
                                     'flat': {'o': [60, 10, 100], 'R': np.eye(3).tolist()}}
            changed.add('B')
        DT.commit(self.ctx, new, changed, old_spec=old)
        self.assertTrue(self.ctx.scene.ac9_cloth_sim.sync_pending)

    def ahead(self):
        DT = self.DT
        spec = ST.get(self.ctx)[0]
        DR._build_cached(spec, self.ctx.scene.ac9_cloth_sim.sim_mm)
        DT._PREWARM_TIMER['due'] = 0.0
        DT._carry_ahead_tick()
        t = DT._CARRY_AHEAD.get('thread')
        self.assertIsNotNone(t)
        t.join(30)
        self.assertIsNotNone(DT._CARRY_AHEAD['out'])

    def make(self):
        a = RA.make(self.ctx)
        self.assertIsInstance(a, dict, self.marks)
        self.assertTrue(a.get('carried'), self.marks)
        return a

    def test_made_writes_nothing_and_gives_the_press_carry_bytes(self):
        DT = self.DT
        self.edit(); self.ahead()
        base = S.loads(RR.open_result(self.run).dressed_spec_text())
        usual = DT.carry_written(self.ctx, base, ST.get(self.ctx)[0], DT._pending_hints(base))   # uses it up
        self.ahead()
        fp, co = UG.fingerprint(), DR.garment_co(self.ctx, self.g).copy()
        a = self.make()
        self.assertEqual(UG.fingerprint(), fp)
        np.testing.assert_array_equal(DR.garment_co(self.ctx, self.g), co)
        for name in os.listdir(usual['d']):
            if name.endswith('.npz'):
                with np.load(os.path.join(usual['d'], name)) as x, np.load(os.path.join(a['carried']['d'], name)) as y:
                    self.assertEqual(sorted(x.files), sorted(y.files), name)
                    for k in x.files:
                        np.testing.assert_array_equal(x[k], y[k], err_msg=name + ' ' + k)
        taken = RA.take(self.ctx)
        self.assertIsNotNone(taken, self.marks)
        DT.carry_object(self.ctx, taken['carried'])
        self.assertIsNone(DT._CARRY_AHEAD['out'])          # used by this press: the next carries anew
        g = DR.garment(ST.get(self.ctx)[0])
        self.assertEqual(len(g.data.vertices), len(usual['X']))

    def test_not_taken_for_other_inputs_and_nothing_left(self):
        DT = self.DT
        props = self.ctx.scene.ac9_cloth_sim
        changes = [('frame', lambda: setattr(self.ctx.scene, 'frame_current', self.ctx.scene.frame_current + 1)),
                   ('setting', lambda: setattr(props, 'mesh_size', props.mesh_size + 1)),
                   ('taken', lambda: setattr(props, 'sync_pending', False))]
        for change, do in changes:
            self.edit(); self.ahead()
            a = self.make()
            d = a['carried']['d']
            do()
            self.assertIsNone(RA.take(self.ctx), change)
            self.assertFalse(os.path.exists(os.path.join(d, 'job.json')), change)
            # the carry worked out ahead kept for the press: it does not carry again (must 3)
            # (a mesh setting drops it itself: the edited mesh is another one)
            if change != 'setting':
                self.assertIsNotNone(DT._CARRY_AHEAD['out'], change)
            DT._carry_ahead_drop()
            props.sync_pending = True

    def test_a_piece_moved_whole_made_ahead(self):
        # Move Dart / a moved piece: commit with rigid hints started nothing ahead before 2026-12-22
        import copy
        DT = self.DT
        old = ST.get(self.ctx)[0]; new = copy.deepcopy(old)
        rigid = D.move_piece(new, 'A', shift=(5.0, 0.0))
        self.assertTrue(rigid)
        DT.commit(self.ctx, new, list(rigid), old_spec=old, rigid=rigid)
        self.assertTrue(self.ctx.scene.ac9_cloth_sim.sync_pending)
        self.assertTrue(bpy.app.timers.is_registered(DT._carry_ahead_tick))
        self.ahead()
        a = self.make()
        base = S.loads(RR.open_result(self.run).dressed_spec_text())
        usual = DT.carry_written(self.ctx, base, ST.get(self.ctx)[0], DT._pending_hints(base))
        for name in os.listdir(usual['d']):
            if name.endswith('.npz'):
                with np.load(os.path.join(usual['d'], name)) as x, np.load(os.path.join(a['carried']['d'], name)) as y:
                    for k in x.files:
                        np.testing.assert_array_equal(x[k], y[k], err_msg=name + ' ' + k)
        self.assertIsNotNone(RA.take(self.ctx), self.marks)

    def test_the_press_taking_it_says_what_followed(self):
        # the carry's note of pieces carried along with the edge sewn to them (follow_note) comes from the carry
        # worked out ahead too, not only from the press's own (Fable recheck 2026-12-22)
        from ac9_cloth_sim.core import transfer as TR
        real = TR.carry
        def carry(*a, **k):
            Xs, rep = real(*a, **k)
            return Xs, dict(rep, followed={'A': 2.0}, not_followed={'Z': 1})
        p = patch.object(TR, 'carry', carry)
        p.start(); self.addCleanup(p.stop)
        self.edit(); self.ahead()
        self.make()
        taken = RA.take(self.ctx)
        self.assertIsNotNone(taken, self.marks)
        msg = str(self.DT.carry_object(self.ctx, taken["carried"]))
        self.assertIn('A moved with the edge sewn to them', msg)
        self.assertIn('Z could not move with the edge sewn to them', msg)

    def test_an_edit_that_adds_a_piece_not_made_ahead(self):
        self.edit(add_piece=True); self.ahead()
        self.assertIsNone(RA.make(self.ctx))
        self.assertIn(('resume_ahead_skip', {'why': 'pieces the last result did not have'}), self.marks)
        self.assertFalse(any(n == 'resume_ahead_carried' for n, _ in self.marks))

    def test_carry_for_other_inputs_not_waited_for(self):
        self.edit(); self.ahead()
        self.DT._CARRY_AHEAD['key'] = ('another edit',)
        self.assertIsNone(self.DT.pending_written(self.ctx, self.g, ST.get(self.ctx)[0]))

    def test_discard_and_a_failed_prepare_leave_no_folder(self):
        self.edit(); self.ahead()
        a = self.make()
        dirs = (a['carried']['d'], a['info']['dir'])
        RA.discard('test')
        for d in dirs:
            self.assertFalse(os.path.exists(os.path.join(d, 'job.json')), d)
        self.ahead()
        with patch.object(DR, 'prepare', side_effect=RuntimeError('test')):
            with self.assertRaises(RuntimeError):
                RA.make(self.ctx)
        d = [kw['job'] for n, kw in self.marks if n == 'resume_ahead_carried'][-1]
        self.assertFalse(os.path.exists(os.path.join(d, 'job.json')), d)

    def test_carry_and_prepare_on_turns_of_their_own(self):
        # three turns: the carried folder, the start shapes, the rest of prepare (each under 0.35 s on a 49k-point
        # garment at 6 mm: the start shapes were 0.26 of a 0.47 s prepare)
        self.edit(); self.ahead()
        self.assertEqual(RA._warm(self.ctx), 'again')
        k = RA._A.get('carried_kept')
        self.assertIsNotNone(k, self.marks)
        real, calls = DR.initial_shape, []
        def counted(*a, **kw):
            calls.append(1)
            return real(*a, **kw)
        p = patch.object(DR, 'initial_shape', counted)
        p.start(); self.addCleanup(p.stop)
        fp = UG.fingerprint()
        self.assertIsNone(RA._warm(self.ctx))
        self.assertEqual(UG.fingerprint(), fp)
        self.assertIs(RA._A.get('carried_kept'), k)        # the folder is not written again
        n = len(calls)
        self.assertGreater(n, 0)
        a = self.make()
        self.assertEqual(len(calls), n)                     # make took the start shapes the turn before made
        self.assertIs(a['carried'], k[1])
        self.assertNotIn('carried_kept', RA._A)


if __name__ == '__main__':
    import sys
    unittest.main(argv=[sys.argv[0]])
