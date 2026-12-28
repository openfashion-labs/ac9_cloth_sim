"""The shape carry worked out ahead (draft_tool._carry_ahead_tick / _carry_kept): the press takes it only for the very
same inputs, gives the same bytes as carrying then, forgets it on Undo, and holds no file of the result open (an open
pattern.npz kept the old runs' sweep from deleting the folder)."""
import copy
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bpy
import numpy as np
from ac9_cloth_sim import store as ST, pattern_view as PAT, dress as DR, draft_tool as DT
from ac9_cloth_sim import result_reference as RR, control_basis as CB, job_archive as JA
from ac9_cloth_sim.core import spec as S, draft as D, transfer as TR


class CarryAhead(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        ST.invalidate()
        DT._carry_ahead_drop()
        self.temp = tempfile.TemporaryDirectory(prefix='carry_ahead_', ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        work = Path(self.temp.name)
        fast = (work / 'fast').resolve() / 'AC9_ClothSim_recovery' / 'AC9_ClothSim_jobs'
        p = patch.object(JA, '_recovery_root', lambda context: fast)
        p.start(); self.addCleanup(p.stop)
        self.ctx = bpy.context
        self.sp = S.new_spec('CarryAhead')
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
        g = DR.garment_object(self.ctx, DR.garment_name(self.sp), v, t, np.zeros(4, int), x, ['A'],
                              editing_basis={'A': CB.RESULT})
        g['ac9_job'] = self.run
        self.ctx.scene.ac9_cloth_sim.follow_edits = False
        self.calls = []
        real = TR.carry

        def counted(*a, **kw):
            self.calls.append(1)
            return real(*a, **kw)
        p2 = patch.object(TR, 'carry', counted)
        p2.start(); self.addCleanup(p2.stop)
        self.marks = []
        p3 = patch.object(DR, '_trace', lambda name, **kw: self.marks.append((name, kw)))
        p3.start(); self.addCleanup(p3.stop)

    def edit(self, mm=-3.0):
        """Lengthen the piece at its bottom edge (an outline edit the 3D does not take now)."""
        old = ST.get(self.ctx)[0]; new = copy.deepcopy(old)
        pc = next(p for p in new['pieces'] if p['name'] == 'A')
        low = min(pc['edges'], key=lambda e: float(np.mean(np.array(e['pts'], float)[:, 1])))
        changed = DT.move_lines(new, [('edge', 'A', low['id'])], (0.0, mm))
        DT.commit(self.ctx, new, changed, old_spec=old)
        self.assertTrue(self.ctx.scene.ac9_cloth_sim.sync_pending)

    def ahead(self):
        """What the timer does once the drafting is still, then wait for its thread."""
        spec = ST.get(self.ctx)[0]
        DR._build_cached(spec, self.ctx.scene.ac9_cloth_sim.mesh_size)
        DT._PREWARM_TIMER['due'] = 0.0
        self.assertIsNone(DT._carry_ahead_tick())
        t = DT._CARRY_AHEAD.get('thread')
        self.assertIsNotNone(t)
        t.join(30)
        self.assertIsNotNone(DT._CARRY_AHEAD['out'])
        del self.calls[:]

    def press(self):
        self.assertEqual(set(bpy.ops.ac9_cloth_sim.sync_3d()), {'FINISHED'})

    def test_same_inputs_used_and_same_bytes(self):
        self.edit(); self.ahead()
        with patch.dict(os.environ, {'AC9_VERIFY_CARRY_AHEAD': '1'}):
            self.press()
        used = [kw for name, kw in self.marks if name == 'carry_ahead_verify']
        self.assertEqual(used, [{'same': True}])
        self.assertEqual(len(self.calls), 1)          # only the check carried again
        self.assertIsNone(DT._CARRY_AHEAD['out'])     # used once, then forgotten

    def test_shape_on_screen_changed_not_used(self):
        self.edit(); self.ahead()
        g = DR.garment(ST.get(self.ctx)[0])
        g.data.vertices[4].co.z += 0.002                  # the shown garment moved after the work ahead
        g.data.update()
        self.press()
        self.assertNotIn('carry_ahead_used', [n for n, _ in self.marks])
        self.assertGreaterEqual(len(self.calls), 1)

    def test_undo_forgets_it(self):
        self.edit(); self.ahead()
        self.assertIn(DT._drop_hints, bpy.app.handlers.undo_post)
        DT._drop_hints()
        self.assertIsNone(DT._CARRY_AHEAD['out'])
        self.press()
        self.assertNotIn('carry_ahead_used', [n for n, _ in self.marks])

    def test_no_file_of_the_result_held(self):
        self.edit(); self.ahead()
        for name in os.listdir(self.run):
            if name.endswith('.npz'):
                p = os.path.join(self.run, name)
                os.replace(p, p + '.moved')               # Windows refuses this for a file still open
                os.replace(p + '.moved', p)


if __name__ == '__main__':
    import sys
    unittest.main(argv=[sys.argv[0]])
