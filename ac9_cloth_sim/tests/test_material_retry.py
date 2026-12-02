"""A refusal must not replace the currently displayed cloth with an older terminal result."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bpy
import numpy as np
from ac9_cloth_sim import store as ST, pattern_view as PAT, placed_view as PV, dress as DR, draft_tool as DT
from ac9_cloth_sim import result_reference as RR, control_basis as CB
from ac9_cloth_sim.core import spec as S, draft as D, transfer as TR, material_frame as MF


class DisplayedShapeRetry(unittest.TestCase):
    def setUp(self):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        ST.invalidate()
        self.temp = tempfile.TemporaryDirectory(prefix='material_retry_', ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.sp = S.new_spec('MaterialRetry')
        D.add_polygon(self.sp, [(0,0),(30,0),(30,20),(0,20)], name='A')
        self.sp['placement']['A'] = {'guide': 'flat', 'anchor': [15,10],
                                     'flat': {'o': [15,10,100], 'R': np.eye(3).tolist()}}
        ST.new_text(bpy.context, self.sp['name']); ST.write(bpy.context, self.sp, keep=True)
        PAT.rebuild(bpy.context, *ST.get(bpy.context))
        self.v = np.array([[0,0],[30,0],[30,20],[0,20],[15,10]], float)
        self.t = np.array([[0,1,4],[1,2,4],[2,3,4],[3,0,4]])
        self.x = np.c_[self.v, [100,100,100,100,105]]
        self.assertTrue(np.isfinite(self.x).all())
        self.root, self.current = [str(Path(self.temp.name)/n) for n in ('root','carried')]
        for path, kind, info in ((self.root,'live',{}), (self.current,'carried',{'from':self.root,'root':self.root})):
            RR.write_result(path,kind,['A'],[0],self.t,np.zeros(4,int),self.v,self.x,S.dumps(self.sp),info=info)
        self.g = DR.garment_object(bpy.context, DR.garment_name(self.sp), self.v,self.t,np.zeros(4,int),
                                   self.x,['A'],editing_basis={'A':CB.RESULT})
        self.g['ac9_job'] = self.current
        self.new = copy.deepcopy(self.sp)
        D.move_piece(self.new,'A',shift=(100,0))
        ST.write(bpy.context,self.new,keep=True)
        self.ctx = bpy.context
        self.ctx.scene.ac9_cloth_sim.sync_pending = True

    def world(self):
        return DR.shown_shape(self.ctx,self.g).copy()

    def test_hand_edited_display_refusal_does_not_retry_old_root(self):
        hand = self.x + [0,0,7]
        DR.set_positions(self.g,hand*.001)
        before = self.world(); reference = self.g['ac9_job']
        for entry in ('update','before_simulate'):
            with self.subTest(entry=entry), patch.object(TR,'carry',side_effect=[
                    ValueError('current-shape refusal'), ({},{'pieces':{}})]) as carry:
                self.ctx.scene.ac9_cloth_sim.sync_pending = True
                if entry == 'update':
                    self.assertEqual(set(bpy.ops.ac9_cloth_sim.sync_3d()),{'FINISHED'})
                    self.assertTrue(self.ctx.scene.ac9_cloth_sim.sync_pending)
                else:
                    with self.assertRaisesRegex(ValueError,'current-shape refusal'):
                        DT._carry_pending(self.ctx,self.g,self.new)
                self.assertEqual(carry.call_count,1)
                np.testing.assert_array_equal(self.world(),before)
                self.assertEqual(self.g['ac9_job'],reference)

    def test_identical_carried_terminal_retains_legacy_geometry_retry(self):
        with patch.object(TR,'carry',side_effect=[ValueError('legacy folded edit'), ({},{'pieces':{}})]) as carry:
            self.assertEqual(DT._carry_pending(self.ctx,self.g,self.new),'')
        self.assertEqual(carry.call_count,2)

    def test_material_proof_failure_never_retries_even_at_terminal(self):
        refusal = getattr(MF,'MaterialReferenceError',ValueError)('material proof refused')
        with patch.object(TR,'carry',side_effect=[refusal, ({},{'pieces':{}})]) as carry:
            with self.assertRaisesRegex(ValueError,'material proof refused'):
                DT._carry_pending(self.ctx,self.g,self.new)
        self.assertEqual(carry.call_count,1)

    def test_result_hand_rotation_then_2d_rotation_save_reopen_update(self):
        from mathutils import Matrix
        from ac9_cloth_sim import piece_move as PM
        # Start a separate operation from the result's saved generation, with a known nonplanar bump.
        self.ctx.scene.ac9_cloth_sim.sync_pending=False
        self.ctx.scene.ac9_cloth_sim.follow_edits=False
        ST.write(self.ctx,self.sp,keep=True); PAT.rebuild(self.ctx,*ST.get(self.ctx))
        PM._busy[0]=True
        self.addCleanup(lambda: PM._busy.__setitem__(0,False))
        self.addCleanup(PM.clear)
        h=PM.ensure_handle(self.ctx,self.g,['A']); self.assertIsNotNone(h)
        st=PM._state[h.name]
        rotation=Matrix.Rotation(np.radians(37),4,'X')
        h.matrix_world=rotation@h.matrix_world
        PM._apply(self.ctx,h,st)
        hand=np.asarray(rotation)[:3,:3].copy()
        np.testing.assert_allclose(self.world(),self.x@hand.T,atol=.001)
        PM.clear()
        old=copy.deepcopy(self.sp); new=copy.deepcopy(old)
        rigid=D.move_piece(new,'A',deg=90)
        DT.commit(self.ctx,new,['A'],old_spec=old,rigid=rigid)
        path=str(Path(self.temp.name)/'rotation.blend')
        self.ctx.preferences.filepaths.save_version=0
        self.ctx.preferences.filepaths.file_preview_type='NONE'
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)
        self.ctx=bpy.context; new=ST.get(self.ctx)[0]; self.g=DR.garment(new)
        self.assertTrue(self.ctx.scene.ac9_cloth_sim.sync_pending)
        self.assertEqual(set(bpy.ops.ac9_cloth_sim.sync_3d()),{'FINISHED'})
        self.assertFalse(self.ctx.scene.ac9_cloth_sim.sync_pending)
        idx=RR.open_result(DR.job_of(self.g)).index
        v=idx['flat']; r=np.array([[0.,-1.],[1.,0.]])
        q=(v-[15,10])@r+[15,10]
        z=100+5*np.minimum(1-np.abs(q[:,0]-15)/15,1-np.abs(q[:,1]-10)/10)
        original=np.c_[q,z]
        turn=np.eye(3); turn[:2,:2]=r
        center=np.array([15.,10.,105.])
        expected=original@hand.T
        np.testing.assert_allclose(self.world(),expected,atol=.001)
        self.assertFalse(Path(path+'1').exists())


if __name__ == '__main__':
    unittest.main()
