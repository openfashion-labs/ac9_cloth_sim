"""An edit carried to 3D writes its result folder in the fast working place and its copy beside the .blend follows
on the archive's thread (job_archive.written_dir / finish_written; on a slow disk the folder made beside the .blend
on the main thread held the screen for seconds). With a real carried folder: the copy is made and adopted and reads
as a result, Undo / Redo take the garment's folder back and forth and a copy ending after an Undo does not move
the garment, and a .blend saved before the copy reopens with its recovery copy gone."""
import copy
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

import bpy
import numpy as np
from ac9_cloth_sim import store as ST, pattern_view as PAT, dress as DR, draft_tool as DT
from ac9_cloth_sim import result_reference as RR, control_basis as CB, job_archive as JA
from ac9_cloth_sim.core import spec as S, draft as D, job_workspace as W

PROPS = ('ac9_job', 'ac9_job_recovery', 'ac9_job_generation')


class CarriedFolderArchive(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_homefile(use_empty=True)
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        ST.invalidate()
        self.temp = tempfile.TemporaryDirectory(prefix='carried_archive_', ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        # the recovery root (the Simulation Working Directory, else the system temp folder): a folder of this test
        from unittest.mock import patch
        fast = (self.work / 'fast').resolve() / 'AC9_ClothSim_recovery' / 'AC9_ClothSim_jobs'
        patcher = patch.object(JA, '_recovery_root', lambda context: fast)
        patcher.start(); self.addCleanup(patcher.stop)
        self.old_quiet = JA.QUIET_S
        JA.QUIET_S = 0.0
        self.addCleanup(setattr, JA, 'QUIET_S', self.old_quiet)
        self.ctx = bpy.context
        self.ctx.preferences.filepaths.save_version = 0
        self.ctx.preferences.filepaths.file_preview_type = 'NONE'
        self.sp = S.new_spec('CarriedArchive')
        D.add_polygon(self.sp, [(0, 0), (30, 0), (30, 20), (0, 20)], name='A')
        self.sp['placement']['A'] = {'guide': 'flat', 'anchor': [15, 10],
                                     'flat': {'o': [15, 10, 100], 'R': np.eye(3).tolist()}}
        ST.new_text(self.ctx, self.sp['name']); ST.write(self.ctx, self.sp, keep=True)
        PAT.rebuild(self.ctx, *ST.get(self.ctx))
        v = np.array([[0, 0], [30, 0], [30, 20], [0, 20], [15, 10]], float)
        t = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        x = np.c_[v, [100, 100, 100, 100, 105]]
        self.run = str(self.work / 'run')
        RR.write_result(self.run, 'live', ['A'], [0], t, np.zeros(4, int), v, x, S.dumps(self.sp), info={})
        self.g = DR.garment_object(self.ctx, DR.garment_name(self.sp), v, t, np.zeros(4, int), x, ['A'],
                                   editing_basis={'A': CB.RESULT})
        self.g['ac9_job'] = self.run
        self.ctx.scene.ac9_cloth_sim.follow_edits = False
        self.blend = str(self.work / 'saved' / 'scene.blend')
        os.makedirs(os.path.dirname(self.blend))
        bpy.ops.wm.save_as_mainfile(filepath=self.blend)
        self.ctx = bpy.context; self.g = DR.garment(ST.get(self.ctx)[0])

    def edit_and_carry(self, shift=5.):
        old = ST.get(self.ctx)[0]; new = copy.deepcopy(old)
        D.move_piece(new, 'A', shift=(shift, 0))
        DT.commit(self.ctx, new, ['A'], old_spec=old)
        self.assertTrue(self.ctx.scene.ac9_cloth_sim.sync_pending)
        self.assertEqual(set(bpy.ops.ac9_cloth_sim.sync_3d()), {'FINISHED'})
        self.g = DR.garment(ST.get(self.ctx)[0])
        return self.g['ac9_job']

    def wait_copied(self, carried, timeout=30.):
        JA._drain_submissions(force=True)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            JA.collect()
            if not JA._WRITER.pending and not JA._DEFERRED_EXPORTS and JA._WRITER.results.empty():
                target = Path(self.blend).parent / 'AC9_ClothSim_jobs' / Path(carried).name
                if target.exists() and (target / W.RECEIPT).exists():
                    JA.collect()
                    return str(target)
            time.sleep(0.05)
        self.fail('the copy beside the .blend was not made')

    def test_a_carried_folder_is_made_in_the_fast_place_and_its_copy_beside_the_blend_is_adopted(self):
        carried = self.edit_and_carry()
        self.assertIn((self.work / 'fast').resolve(), Path(carried).resolve().parents)
        self.assertNotEqual(Path(carried).parent, Path(self.blend).parent / 'AC9_ClothSim_jobs')
        generation = self.g['ac9_job_generation']
        self.assertTrue(W.saved_generation(carried, generation))
        target = self.wait_copied(carried)
        self.assertEqual(os.path.normcase(self.g['ac9_job']), os.path.normcase(target))
        self.assertTrue(W.saved_generation(target, generation))
        res = RR.open_result(target)
        self.assertEqual(len(res.index['flat']), len(self.g.data.vertices))   # the carried garment, read back
        self.assertEqual(res.info.get('from'), self.run)

    def test_the_next_edit_reads_the_kept_copy_not_the_one_beside_the_blend(self):
        from unittest.mock import patch
        from ac9_cloth_sim import blend_record as BR
        with patch.object(BR, 'keep_old_runs', lambda context=None: True):    # else the kept copy goes once copied
            carried = self.edit_and_carry()
            target = self.wait_copied(carried)
        self.assertEqual(os.path.normcase(self.g['ac9_job']), os.path.normcase(target))
        self.assertEqual(os.path.normcase(JA.local_copy(self.g)), os.path.normcase(carried))
        old = ST.get(self.ctx)[0]; new = copy.deepcopy(old)
        D.move_piece(new, 'A', shift=(3., 0))
        read, real = [], DT._last_result

        def inputs():
            read.clear()
            with patch.object(DT, '_last_result', lambda job, shown=None: (read.append(job), real(job, shown))[1]):
                w = DT._carry_inputs(self.ctx, old, new)
            # what is written names the garment's own folder, or the clean-up takes that one for an old run
            self.assertEqual(os.path.normcase(w['job']), os.path.normcase(target))
            return [os.path.normcase(p) for p in read]
        self.assertEqual(inputs(), [os.path.normcase(carried)])
        with patch.object(JA, 'local_copy', lambda g: str(self.work / 'gone')):      # deleted while it is read
            self.assertEqual(inputs()[-1], os.path.normcase(target))
        # another result's generation, another result's folder, a copy being deleted: the garment's own folder
        for k, v in (('ac9_job_generation', '0' * 32), ('ac9_job', self.run)):
            kept = self.g[k]
            self.g[k] = v
            self.assertIsNone(JA.local_copy(self.g), k)
            self.g[k] = kept
        os.remove(os.path.join(carried, RR.INDEX))
        self.assertIsNone(JA.local_copy(self.g))
        self.assertEqual(inputs(), [os.path.normcase(target)])

    def test_the_simulated_result_beside_the_blend_stays_after_an_edit(self):
        """The .blend saved before the copy names the kept copy, so both stay: the edit's folder names the one beside
        the .blend as the simulated result it came from, and the clean-up keeps it."""
        from ac9_cloth_sim import blend_record as BR
        kept = JA.written_dir(self.ctx, '_live')
        shutil.copytree(self.run, kept, dirs_exist_ok=True)
        JA.finish_written(self.ctx, self.g, kept); BR.note(self.g, kept)
        bpy.ops.wm.save_mainfile()
        self.g = DR.garment(ST.get(self.ctx)[0])
        target = self.wait_copied(kept)
        self.assertEqual(os.path.normcase(JA.local_copy(self.g)), os.path.normcase(kept))
        info = RR.open_result(self.edit_and_carry()).info
        self.assertEqual({os.path.normcase(info[k]) for k in ('from', 'root')}, {os.path.normcase(target)})
        for _ in range(2):
            BR.auto_clean(self.g, self.ctx)
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                JA._drain_submissions(force=True); JA.collect()
                if not (JA._WRITER.pending or JA._DEFERRED_EXPORTS or JA._DEFERRED_TASKS) and JA._WRITER.results.empty():
                    break
                time.sleep(0.05)
            self.assertTrue(os.path.isfile(os.path.join(target, RR.INDEX)))
            bpy.ops.wm.save_mainfile(); self.g = DR.garment(ST.get(self.ctx)[0])

    def test_closing_a_result_file_does_not_hold_the_caller(self):
        """A disk that wakes up while the file is closed: the caller has the arrays and goes on."""
        import builtins
        import threading
        from unittest.mock import patch
        closed, let_go, real = threading.Event(), threading.Event(), builtins.open

        class Slow:
            def __init__(self, f): self.f = f
            def __getattr__(self, name): return getattr(self.f, name)
            def close(self):
                let_go.wait(20); self.f.close(); closed.set()

        def opened(path, mode='r', *a, **k):
            f = real(path, mode, *a, **k)
            return Slow(f) if str(path).startswith(self.run) else f
        with patch.object(builtins, 'open', opened):
            pat = RR.job_pattern(self.run)
            res = RR.open_result(self.run)
            self.assertTrue(res.info and res.index and res.dressed_spec_text())
        self.assertFalse(closed.is_set())
        self.assertEqual([str(n) for n in pat['names']], ['A'])
        self.assertIn('V0', pat.files)
        let_go.set()
        self.assertTrue(closed.wait(20))

    def test_undo_and_redo_take_the_folder_back_and_a_copy_after_undo_does_not_move_the_garment(self):
        bpy.ops.ed.undo_push(message='before the carry')
        before = {k: self.g.get(k) for k in PROPS}
        carried = self.edit_and_carry()
        bpy.ops.ed.undo_push(message='carried')
        after = {k: self.g.get(k) for k in PROPS}
        self.assertNotEqual(before['ac9_job'], after['ac9_job'])
        bpy.ops.ed.undo()
        g = DR.garment(ST.get(bpy.context)[0])
        self.assertEqual({k: g.get(k) for k in PROPS}, before)
        # the carried folder's copy ends now, after the Undo: the garment stays on the folder it was undone to
        JA._drain_submissions(force=True)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and (JA._WRITER.pending or JA._DEFERRED_EXPORTS or not JA._WRITER.results.empty()):
            JA.collect(); time.sleep(0.05)
        JA.collect()
        g = DR.garment(ST.get(bpy.context)[0])
        self.assertEqual(g.get('ac9_job'), before['ac9_job'])
        bpy.ops.ed.redo()
        g = DR.garment(ST.get(bpy.context)[0])
        self.assertEqual({k: g.get(k) for k in PROPS}, after)
        self.assertTrue(RR.open_result(DR.job_of(g)).index is not None)

    def test_saved_before_the_copy_reopens_with_its_recovery_copy_gone(self):
        carried = self.edit_and_carry()
        shape = DR.shown_shape(self.ctx, self.g).copy()
        for with_copy in (True, False):
            with self.subTest(copy_beside_the_blend=with_copy):
                JA._DEFERRED_EXPORTS.clear()            # the copy not started: the .blend names the recovery copy
                bpy.ops.wm.save_mainfile()
                if with_copy:
                    self.wait_copied(carried)
                else:
                    target = Path(self.blend).parent / 'AC9_ClothSim_jobs' / Path(carried).name
                    deadline = time.monotonic() + 30
                    while time.monotonic() < deadline and (JA._WRITER.pending or not JA._WRITER.results.empty()):
                        JA.collect(); time.sleep(0.05)
                    shutil.rmtree(target, ignore_errors=True)
                shutil.rmtree(carried, ignore_errors=True)
                bpy.ops.wm.open_mainfile(filepath=self.blend)
                self.ctx = bpy.context; g = DR.garment(ST.get(self.ctx)[0])
                j = DR.job_or_from_mesh(self.ctx, g)
                self.assertIsNotNone(j)
                self.assertTrue(os.path.isfile(os.path.join(j, RR.INDEX)))
                np.testing.assert_allclose(DR.shown_shape(self.ctx, g), shape, atol=1e-3)
                # the next carry starts again from an edit of this reopened file
                self.g = g
                carried = self.edit_and_carry(shift=3.)
                shape = DR.shown_shape(self.ctx, self.g).copy()


if __name__ == '__main__':
    unittest.main()
