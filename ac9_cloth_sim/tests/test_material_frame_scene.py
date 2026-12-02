"""Healthy finite synthetic geometry: live, archived and retained Local shape coordinates."""
import copy
import json
import unittest

import bpy
import numpy as np

from ac9_cloth_sim import store as ST, placed_view as PV, pattern_view as PAT
from ac9_cloth_sim.core import spec as S, draft as D


class MaterialScene(unittest.TestCase):
    def setUp(self):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        for me in list(bpy.data.meshes):
            bpy.data.meshes.remove(me)
        for t in list(bpy.data.texts):
            bpy.data.texts.remove(t)
        ST.invalidate()
        bpy.context.scene.ac9_cloth_sim.sync_pending=False
        bpy.context.scene.ac9_cloth_sim.follow_edits=False
        self.sp = S.new_spec('MaterialScene')
        D.add_polygon(self.sp, [(0, 0), (30, 0), (30, 20), (0, 20)], name='A')
        self.sp['placement']['A'] = {'guide': 'flat', 'anchor': [15, 10],
                                     'flat': {'o': [0, 0, 100], 'R': np.eye(3).tolist()}}
        ST.new_text(bpy.context, self.sp['name']); ST.write(bpy.context, self.sp, keep=True)
        PAT.rebuild(bpy.context, *ST.get(bpy.context))
        self.v = np.array([[0, 0], [30, 0], [30, 20], [0, 20]], float)
        self.t = np.array([[0, 1, 2], [0, 2, 3]])
        self.x = np.c_[self.v, [100, 100, 100, 100]]
        self.assertTrue(np.isfinite(self.x).all())
        self.assertTrue((np.linalg.norm(np.cross(self.x[self.t[:, 1]] - self.x[self.t[:, 0]],
                                                self.x[self.t[:, 2]] - self.x[self.t[:, 0]]), axis=1) > 0).all())
        PV.build(bpy.context, self.sp, {'names': ['A'], 'V0': self.v}, [self.t], [self.x], [])
        self.ob = PV.objects(self.sp)['A']

    def edit(self, angle=0, shift=(0, 0)):
        old = copy.deepcopy(self.sp)
        rigid = D.move_piece(self.sp, 'A', deg=angle, shift=shift)
        ST.write(bpy.context, self.sp, keep=True)
        return old, rigid

    def expected_turn(self, x):
        result = x.copy()
        result[:, :2] = (x[:, :2] - [15, 10]) @ np.array([[0, 1], [-1, 0]]) + [15, 10]
        return result

    def test_live_layout_g_does_not_move_world_points(self):
        before = PV.hand_shape(self.ob)[2]
        old, rigid = self.edit(shift=(200, -80))
        PV.follow_layout(self.sp, rigid, old_spec=old)
        flat, _, world = PV.hand_shape(self.ob)
        np.testing.assert_allclose(flat, self.v + [200, -80], atol=1e-5)
        np.testing.assert_allclose(world, before, atol=1e-5)

    def test_remesh_preserves_material_frame(self):
        from ac9_cloth_sim.core import material_frame as MF
        old,rigid=self.edit(shift=(40,0))
        PV.follow_layout(self.sp,rigid,old_spec=old)
        before=(self.ob.data['ac9_material_frame'])
        v=np.vstack([self.v,[15,10]])+[40,0]
        t=np.array([[0,1,4],[1,2,4],[2,3,4],[3,0,4]])
        PV.remesh(self.ob,v,t)
        self.assertEqual((self.ob.data['ac9_material_frame']),before)

    def test_local_result_and_retained_input_turn_together(self):
        PV.write_local_result(self.ob, (self.x + [0, 0, 5]) * .001)
        old, rigid = self.edit(angle=90, shift=(200, -80))
        PV.follow_layout(self.sp, rigid, old_spec=old)
        np.testing.assert_allclose(PV.hand_shape(self.ob)[2], self.x + [0, 0, 5], atol=1e-5)
        PV.restore_local_inputs(self.sp, ['A'])
        np.testing.assert_allclose(PV.hand_shape(self.ob)[2], self.x, atol=1e-5)
        self.assertEqual(json.loads(self.ob.data['ac9_material_frame'])['angle'], 90)

    def test_archive_follows_layout_without_modifying_other_mesh_users(self):
        PV.keep(self.ob, self.sp)
        old_mesh = self.ob.data
        other = bpy.data.objects.new('OtherOwner', old_mesh)
        bpy.context.scene.collection.objects.link(other)
        original = np.array([v.co[:] for v in other.data.vertices])
        old, rigid = self.edit(angle=90)
        PV.follow_layout(self.sp, rigid, old_spec=old)
        np.testing.assert_array_equal(np.array([v.co[:] for v in other.data.vertices]), original)
        archive = PV._kept(self.sp)['A']
        self.assertNotEqual(archive.session_uid, old_mesh.session_uid)
        saved = json.loads(archive[PV.KEEP_PROP])
        co = np.array([v.co[:] for v in archive.vertices])
        w = (np.c_[co, np.ones(len(co))] @ np.array(saved['matrix']).reshape(4, 4).T)[:, :3] * 1000
        np.testing.assert_allclose(w, self.x, atol=1e-5)

    def test_pure_cylindrical_placement_is_unchanged_after_r(self):
        body_mesh = bpy.data.meshes.new('MaterialFrameBody')
        body_mesh.from_pydata([(10,0,0),(10.001,0,0),(10,.001,0),(10,0,.001)], [],
                             [(0,2,1),(0,1,3),(0,3,2),(1,2,3)])
        body = bpy.data.objects.new('MaterialFrameBody', body_mesh)
        bpy.context.scene.collection.objects.link(body)
        bpy.context.scene.ac9_cloth_sim.body = body
        self.sp['guides'] = {'torso': {'o': [0, 0, 100], 'R': np.eye(3).tolist(), 'r': 100., 'h0': -100., 'h1': 100.}}
        self.sp['placement']['A'] = {'guide': 'torso', 'theta': 0., 'h': 0., 'anchor': [15, 10]}
        ST.write(bpy.context, self.sp, keep=True)
        q = self.v - [15, 10]
        x = np.c_[100*np.cos(q[:, 0]/100), 100*np.sin(q[:, 0]/100), 100+q[:, 1]]
        PV.build(bpy.context, self.sp, {'names': ['A'], 'V0': self.v}, [self.t], [x], [], keep_moved=False)
        self.ob = PV.objects(self.sp)['A']
        old, rigid = self.edit(angle=90)
        PV.follow_layout(self.sp, rigid, old_spec=old)
        flat, _, actual = PV.hand_shape(self.ob)
        expected = x
        np.testing.assert_allclose(actual, expected, atol=.002)

    def test_old_adjusted_shape_without_plane_accepts_r_and_preserves_shape(self):
        PV.write_local_result(self.ob, (self.x + [0, 0, 5]) * .001)
        self.ob.data.pop('ac9_material_axes', None)
        before = PV.hand_shape(self.ob)[2].copy()
        matrix = np.asarray(self.ob.matrix_world).copy()
        old, rigid = self.edit(angle=37, shift=(200, -80))
        PV.follow_layout(self.sp, rigid, old_spec=old)
        np.testing.assert_array_equal(PV.hand_shape(self.ob)[2], before)
        np.testing.assert_array_equal(np.asarray(self.ob.matrix_world), matrix)

    def test_refused_rotation_then_g_then_inverse_r_cannot_move_cloth_on_update(self):
        from ac9_cloth_sim import draft_tool as DT
        from ac9_cloth_sim.core import material_frame as MF
        PV.write_local_result(self.ob,(self.x+[0,0,5])*.001)
        self.ob.data['ac9_material_frame']=json.dumps({'schema':1,'id':'stale','R':[[1,0],[0,1]],'t':[100,0],'angle':0,'revision':1,'seed':{}})
        ctx=bpy.context;ctx.scene.ac9_cloth_sim.follow_edits=True
        before=PV.hand_shape(self.ob)[2].copy()
        frame=self.ob.data.get('ac9_material_frame');mesh=self.ob.data.session_uid
        for angle,dx in [(90,0),(0,200),(-90,0)]:
            old=copy.deepcopy(ST.get(ctx)[0]);new=copy.deepcopy(old)
            rigid=D.move_piece(new,'A',deg=angle,shift=(dx,0))
            DT.commit(ctx,new,['A'],old_spec=old,rigid=rigid)
            np.testing.assert_array_equal(PV.hand_shape(self.ob)[2],before)
            self.assertTrue(ctx.scene.ac9_cloth_sim.sync_pending)
        text=ST.text(ctx).as_string()
        self.assertEqual(set(bpy.ops.ac9_cloth_sim.sync_3d()),{'FINISHED'})
        self.assertTrue(ctx.scene.ac9_cloth_sim.sync_pending)
        np.testing.assert_array_equal(PV.hand_shape(self.ob)[2],before)
        self.assertEqual(self.ob.data.session_uid,mesh)
        self.assertEqual(self.ob.data.get('ac9_material_frame'),frame)
        self.assertNotIn('ac9_material_axes',self.ob.data)
        self.assertEqual(ST.text(ctx).as_string(),text)
        # Going straight to a solver input must refuse before sync_placed or body/model preparation too.
        from ac9_cloth_sim import dress as DR
        with self.assertRaises(MF.MaterialReferenceError):
            DR.prepare(ctx,6,live=True)
        np.testing.assert_array_equal(PV.hand_shape(self.ob)[2],before)
        self.assertTrue(ctx.scene.ac9_cloth_sim.sync_pending)

    def test_second_piece_refusal_keeps_all_shapes_and_saved_2d_edit_pending(self):
        from ac9_cloth_sim import draft_tool as DT
        from ac9_cloth_sim.core import material_frame as MF
        self.sp=copy.deepcopy(self.sp)
        D.add_polygon(self.sp, [(40,0),(70,0),(70,20),(40,20)], name='B')
        self.sp['placement']['B'] = copy.deepcopy(self.sp['placement']['A'])
        self.sp['placement']['B']['anchor'] = [55,10]
        ST.commit(bpy.context,self.sp)
        PAT.rebuild(bpy.context,*ST.get(bpy.context))
        PV.build(bpy.context,self.sp,{'names':['A','B'],'V0':self.v,'V1':self.v+[40,0]},
                 [self.t,self.t],[self.x,self.x+[40,0,0]],[],keep_moved=False)
        obs=PV.objects(self.sp)
        for ob in obs.values():
            PV.write_local_result(ob,(PV.hand_shape(ob)[2]+[0,0,5])*.001)
        # B has a stale material generation. A must not be published first.
        obs['B'].data['ac9_material_frame']=json.dumps({'schema':1,'id':'stale','R':[[1,0],[0,1]],'t':[100,0],'angle':0,'revision':1,'seed':{}})
        before={n:(PV.hand_shape(ob)[2].copy(),
                   ob.data.get('ac9_material_frame'),ob.data.session_uid) for n,ob in obs.items()}
        old=copy.deepcopy(self.sp); self.sp=copy.deepcopy(self.sp); rigid={}
        for n in ('A','B'):
            rigid.update(D.move_piece(self.sp,n,deg=90))
        bpy.context.scene.ac9_cloth_sim.follow_edits=True
        bpy.context.scene.ac9_cloth_sim.sync_pending=True
        msg=DT.commit(bpy.context,self.sp,['A','B'],old_spec=old,rigid=rigid)
        self.assertIn('correspondence',DT.MSG.render(msg))
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        self.assertEqual(ST.get(bpy.context)[0]['pieces'],self.sp['pieces'])
        DT.sync_3d(bpy.context)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        for n,ob in obs.items():
            np.testing.assert_array_equal(PV.hand_shape(ob)[2],before[n][0])
            self.assertEqual((ob.data.get('ac9_material_frame'),ob.data.session_uid),before[n][1:])
        # Another organization move cannot stamp the refused rotation as already applied.
        earlier=copy.deepcopy(self.sp); next_spec=copy.deepcopy(self.sp); move={}
        for n in ('A','B'):
            move.update(D.move_piece(next_spec,n,shift=(40,0)))
        DT.commit(bpy.context,next_spec,['A','B'],old_spec=earlier,rigid=move)
        self.assertTrue(bpy.context.scene.ac9_cloth_sim.sync_pending)
        for n,ob in obs.items():
            np.testing.assert_array_equal(PV.hand_shape(ob)[2],before[n][0])
            self.assertEqual((ob.data.get('ac9_material_frame'),ob.data.session_uid),before[n][1:])
        self.sp=next_spec
        body_mesh=bpy.data.meshes.new('RecoveryBody')
        body_mesh.from_pydata([(10,0,0),(10.001,0,0),(10,.001,0),(10,0,.001)],[],
                             [(0,2,1),(0,1,3),(0,3,2),(1,2,3)])
        body=bpy.data.objects.new('RecoveryBody',body_mesh)
        bpy.context.scene.collection.objects.link(body)
        bpy.context.scene.ac9_cloth_sim.body=body
        from ac9_cloth_sim import selection as SEL
        SEL.apply(bpy.context,[],'SET',view='world')
        self.assertEqual(set(bpy.ops.ac9_cloth_sim.reset()),{'FINISHED'})
        self.assertEqual(set(bpy.ops.ac9_cloth_sim.sync_3d()),{'FINISHED'})
        self.assertFalse(bpy.context.scene.ac9_cloth_sim.sync_pending)
        for n,ob in PV.objects(self.sp).items():
            self.assertTrue(np.isfinite(PV.hand_shape(ob)[2]).all())

    def test_local_mirror_selection_checks_the_mesh_owner_without_adding_targets(self):
        from ac9_cloth_sim import dress as DR, draft_tool as DT, selection as SEL, placement as PL
        from ac9_cloth_sim.core import material_frame as MF
        ctx=bpy.context;sp=copy.deepcopy(self.sp)
        other=D.mirror_copy(sp,'A')
        sp['guides']={'torso':{'o':[0,0,100],'R':np.eye(3).tolist(),'r':100.,'h0':-200.,'h1':200.,'points':[]}}
        sp['placement']={'A':{'guide':'torso','theta':40.,'h':0.,'anchor':[15,10]}}
        sp['placement'],_=S.mirror_twins(sp,sources={'A'})
        me=bpy.data.meshes.new('MirrorLocalBody')
        me.from_pydata([(10,0,0),(10.001,0,0),(10,.001,0),(10,0,.001)],[],
                       [(0,2,1),(0,1,3),(0,3,2),(1,2,3)])
        body=bpy.data.objects.new('MirrorLocalBody',me);ctx.scene.collection.objects.link(body)
        ctx.scene.ac9_cloth_sim.body=body
        ST.commit(ctx,sp);PAT.rebuild(ctx,*ST.get(ctx))
        res=DR.prepare(ctx,6,shapes_only=True,placed_only=True)
        PV.build(ctx,sp,res['pat'],res['tris'],res['X'],res['pairs'],keep_moved=False)
        ob=PV.objects(sp)['A'];self.assertEqual(ob,PV.objects(sp)[other])
        _,tri,world=PV.hand_shape(ob)
        self.assertTrue(np.isfinite(world).all())
        self.assertTrue((np.linalg.norm(np.cross(world[tri[:,1]]-world[tri[:,0]],
                                                world[tri[:,2]]-world[tri[:,0]]),axis=1)>0).all())
        PV.write_local_result(ob,(world+[0,0,5])*.001);ob.data['ac9_material_frame']=json.dumps({'schema':1,'id':'stale','R':[[1,0],[0,1]],'t':[100,0],'angle':0,'revision':1,'seed':{}})
        before=PV.hand_shape(ob)[2].copy();ctx.scene.ac9_cloth_sim.follow_edits=True
        for deg,dx in [(90,0),(0,200),(-90,0)]:
            old=copy.deepcopy(ST.get(ctx)[0]);new=copy.deepcopy(old)
            rigid=D.move_piece(new,'A',deg=deg,shift=(dx,0))
            DT.commit(ctx,new,list(rigid),old_spec=old,rigid=rigid)
        SEL.apply(ctx,[other],'SET',active=other,view='pattern')
        self.assertEqual(set(PL.selected_pieces(ctx)),{other})
        with self.assertRaises(MF.MaterialReferenceError):
            DR.prepare(ctx,6,live=True,local=[other])
        np.testing.assert_array_equal(PV.hand_shape(ob)[2],before)
        self.assertEqual(set(PL.selected_pieces(ctx)),{other})
        self.assertTrue(ctx.scene.ac9_cloth_sim.sync_pending)


if __name__ == '__main__':
    unittest.main()
