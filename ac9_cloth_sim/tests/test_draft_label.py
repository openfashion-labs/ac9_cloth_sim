"""The 3D view's line (overlay.draft_text): "Draft N mm" while Draft is on, "Draft shape. ..." after it. Its reading of the result (overlay._draft_hs) follows the shown garment's result: on for a Draft's result (job.json
mesh.draft_of_mm), off for any other one (6 mm then Particle Distance 8 mm is not a draft), and still on after a
pattern edit carried in Draft (the carry writes the mark too), off after one carried with Draft off (Fable
REVIEW_fable_draft_impl must 2, recheck A-1 / B)."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bpy
import numpy as np
from ac9_cloth_sim import store as ST, pattern_view as PAT, dress as DR, draft_tool as DT, overlay as OV
from ac9_cloth_sim import result_reference as RR, control_basis as CB, job_archive as JA
from ac9_cloth_sim.core import spec as S, draft as D, draft_mesh as DM


class DraftLabel(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        ST.invalidate()
        OV._JOB_H.clear()
        self.temp = tempfile.TemporaryDirectory(prefix='draft_label_', ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        fast = (self.work / 'fast').resolve() / 'AC9_ClothSim_recovery' / 'AC9_ClothSim_jobs'
        patcher = patch.object(JA, '_recovery_root', lambda context: fast)
        patcher.start(); self.addCleanup(patcher.stop)
        self.addCleanup(lambda: DM.FINE.__setitem__(0, None))
        self.ctx = bpy.context
        self.props = self.ctx.scene.ac9_cloth_sim
        self.props.mesh_size = 6.0
        self.props.follow_edits = False

    def garment(self, mesh_info, draft):
        self.props.draft_mode = draft
        _ = self.props.sim_mm
        sp = S.new_spec('Label')
        D.add_polygon(sp, [(0, 0), (300, 0), (300, 200), (0, 200)], name='A')
        sp['placement']['A'] = {'guide': 'flat', 'anchor': [150, 100],
                                'flat': {'o': [150, 100, 1000], 'R': np.eye(3).tolist()}}
        ST.new_text(self.ctx, sp['name']); ST.write(self.ctx, sp, keep=True)
        PAT.rebuild(self.ctx, *ST.get(self.ctx))
        v = np.array([[0, 0], [300, 0], [300, 200], [0, 200], [150, 100]], float)
        t = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        x = np.c_[v, [1000, 1000, 1000, 1000, 1050]]
        run = str(self.work / 'run')
        RR.write_result(run, 'live', ['A'], [0], t, np.zeros(4, int), v, x, S.dumps(sp), info={'mesh': mesh_info})
        g = DR.garment_object(self.ctx, DR.garment_name(sp), v, t, np.zeros(4, int), x, ['A'],
                              editing_basis={'A': CB.RESULT})
        g['ac9_job'] = run
        return g

    def label(self):
        OV._JOB_H.clear()
        return sorted(OV._draft_hs(self.ctx, self.props))

    def carry(self):
        old = ST.get(self.ctx)[0]; new = copy.deepcopy(old)
        pc = next(q for q in new['pieces'] if q['name'] == 'A')
        low = min(pc['edges'], key=lambda e: float(np.mean(np.array(e['pts'], float)[:, 1])))
        changed = DT.move_lines(new, [('edge', 'A', low['id'])], (0.0, -10.0))
        DT.commit(self.ctx, new, changed, old_spec=old)
        self.assertEqual(sorted(bpy.ops.ac9_cloth_sim.sync_3d()), ['FINISHED'])

    def test_on_for_a_draft_result(self):
        self.garment({'h_mm': 12.0, 'draft_of_mm': 6.0}, draft=True)
        self.assertEqual(self.label(), [12.0])

    def text(self):
        OV._JOB_H.clear()
        return OV.draft_text(self.ctx, self.props)

    def test_text_while_on(self):
        from ac9_cloth_sim.i18n import tx
        on = tx("Draft {0:g} mm", 12.0)
        self.garment({'h_mm': 6.0}, draft=False)
        self.assertEqual(self.text(), '')
        self.props.draft_mode = True                        # on, the shape still a finished one (user 2026-12-25)
        self.assertEqual(self.text(), on)

    def test_text_after_draft_is_off(self):
        from ac9_cloth_sim.i18n import tx
        on, finish = tx("Draft {0:g} mm", 12.0), tx("Draft shape. Press Simulate to finish")
        self.garment({'h_mm': 12.0, 'draft_of_mm': 6.0}, draft=True)
        self.assertEqual(self.text(), on)
        self.props.draft_mode = False                       # off, the shape still the draft's
        self.assertEqual(self.text(), finish)
        with patch.object(DR.AC9_OT_SimDress, 'running', classmethod(lambda cls: object())):
            self.assertEqual(self.text(), '')
        self.props.draft_mode = True
        self.props.mesh_size = 4.0                          # on where it does not work
        self.assertEqual(self.text(), finish)

    def test_no_text_in_a_view_of_the_pattern_only(self):
        g = self.garment({'h_mm': 6.0}, draft=True)
        self.assertNotEqual(self.text(), '')
        with patch.object(OV.VV, 'pattern_names', lambda *_a, **_k: {'A'}):
            self.assertNotEqual(self.text(), '')            # the garment is in this view too
            g.hide_set(True)
            self.assertEqual(self.text(), '')

    def test_off_for_another_distance(self):
        self.garment({'h_mm': 6.0}, draft=False)
        self.props.mesh_size = 8.0
        self.assertEqual(self.label(), [])

    def test_still_on_after_a_carry_in_draft(self):
        self.garment({'h_mm': 12.0, 'draft_of_mm': 6.0}, draft=True)
        self.carry()
        self.assertEqual(self.label(), [12.0])

    def test_off_after_a_carry_with_draft_off(self):
        self.garment({'h_mm': 6.0}, draft=False)
        self.carry()
        self.assertEqual(self.label(), [])


if __name__ == '__main__':
    unittest.main()
