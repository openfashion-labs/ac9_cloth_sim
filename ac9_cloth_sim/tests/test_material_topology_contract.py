"""Healthy synthetic mirrored cloth: topology evidence across control, archives and local inputs.

No physical simulation. Synthetic data isolates an invariant; submitted/standard garments
are checked separately and are never embedded in distributable tests.
"""
import json
import copy
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import bpy
import numpy as np
from ac9_cloth_sim import store as ST, pattern_view as PAT, placed_view as PV, dress as DR, shape_sync as SS, selection as SEL
from ac9_cloth_sim.core import spec as S, draft as D, pattern_build as PB


class MaterialTopologyContract(unittest.TestCase):
    plane='x'
    center=(0.,0.,0.)
    def setUp(self):
        for ob in list(bpy.data.objects):bpy.data.objects.remove(ob,do_unlink=True)
        for me in list(bpy.data.meshes):bpy.data.meshes.remove(me)
        for tx in list(bpy.data.texts):bpy.data.texts.remove(tx)
        ST.invalidate()
        self.ctx=bpy.context
        self.ctx.scene.ac9_cloth_sim.follow_edits=False
        self.ctx.scene.ac9_cloth_sim.sync_pending=False
        self.ctx.scene.ac9_cloth_sim.body=None
        self.ctx.scene.ac9_cloth_sim.mesh_size=15.
        self.sp=S.new_spec('TopologyContract')
        D.add_polygon(self.sp,[[30,0],[80,0],[80,40],[30,40]],name='A')
        self.twin=D.mirror_copy(self.sp,'A',plane=self.plane)
        S.set_garment_center(self.sp,list(self.center))
        self.sp['placement']['A']=dict(guide='flat',anchor=[55,20],flat=dict(o=[100,0,100],R=np.eye(3).tolist()))
        self.sp['placement'],_=S.mirror_twins(self.sp)
        ST.new_text(self.ctx,self.sp['name']);ST.write(self.ctx,self.sp,keep=True)
        PAT.rebuild(self.ctx,*ST.get(self.ctx),switch_document=True)
        PAT.require_integrity(self.ctx,self.sp)
        self.assertEqual(D.problems(self.sp,['A',self.twin]),[])
        pat,_=PB.build(self.sp,15.)
        tris,bad=DR.triangulate(pat);self.assertFalse(bad)
        names=list(map(str,pat['names']))
        X=[np.c_[pat[f'V{i}'],np.full(len(pat[f'V{i}']),100.)] for i in range(len(names))]
        for x,t in zip(X,tris):
            self.assertTrue(np.isfinite(x).all())
            self.assertTrue((np.linalg.norm(np.cross(x[t[:,1]]-x[t[:,0]],x[t[:,2]]-x[t[:,0]]),axis=1)>1e-8).all())
        PV.build(self.ctx,self.sp,pat,tris,X,[(names.index('A'),names.index(self.twin))])
        self.ob=PV.objects(self.sp)['A']
        SS.require_source(self.ob)

    def assert_stamp(self,me):
        self.assertEqual(me.get('ac9_material_topology'),SS.topology_key([p.vertices[:] for p in me.polygons],len(me.vertices)))

    def reflected(self,points,unit=1.):
        result=points.copy();k=S.axis_of(self.plane)
        result[:,k]=2*self.center[k]*unit-result[:,k]
        return result

    def test_repeated_control_switch_remains_a_valid_source(self):
        world=PV.hand_shape(self.ob)[2].copy()
        for name in [self.twin,'A',self.twin,'A']:
            PV.activate_side(self.ctx,self.sp,name)
            self.assertEqual(self.ob[PV.PROP],name)
            self.assert_stamp(self.ob.data)
            SS.require_source(self.ob)
        np.testing.assert_allclose(PV.hand_shape(self.ob)[2],world,atol=.0001,rtol=0)

    def test_switch_reissues_live_kept_and_before_seam_evidence(self):
        PV.keep(self.ob,self.sp)
        PV.save_before_seam(self.ob,self.sp)
        PV.activate_side(self.ctx,self.sp,self.twin)
        for me in (self.ob.data,PV._kept(self.sp)[self.twin],PV.before_seam(self.sp)[self.twin]):
            self.assert_stamp(me)

    def test_split_pair_is_guarded_against_later_external_face_changes(self):
        PV.split_pair(self.ctx,self.sp,ST.get(self.ctx)[1],'A',self.twin,keep_shape=True)
        other=PV.objects(self.sp)[self.twin]
        self.assert_stamp(other.data)
        SS.require_source(other)
        other.data.flip_normals()
        with self.assertRaises(SS.SyncError):SS.require_source(other)

    def test_control_switch_does_not_certify_an_invalid_source(self):
        self.ob.data.flip_normals()
        uid=self.ob.data.session_uid
        with self.assertRaises(SS.SyncError):PV.activate_side(self.ctx,self.sp,self.twin)
        self.assertEqual(self.ob[PV.PROP],'A')
        self.assertEqual(self.ob.data.session_uid,uid)

    def test_remesh_does_not_certify_an_invalid_source(self):
        v,t,_=PV.hand_shape(self.ob)
        self.ob.data.flip_normals()
        with self.assertRaises(SS.SyncError):PV.remesh_candidate(self.ob,v,t)

    def test_local_input_follows_control_side_and_keeps_external_baseline(self):
        # Legacy shared Local-result representation; selection would normally
        # detach it. Isolate the explicit material conversion contract here.
        guard=patch.object(SEL,'_projecting',[True]);guard.start();self.addCleanup(guard.stop)
        before=PV.hand_shape(self.ob)[2].copy()
        PV.write_local_result(self.ob,(before+[0,0,7])*.001)
        baseline=self.ob.data[PV.LOCAL_INPUT]
        original=np.array([v.co[:] for v in baseline.vertices])
        outsider=bpy.data.objects.new('ExternalBaseline',baseline)
        self.ctx.scene.collection.objects.link(outsider)
        PV.activate_side(self.ctx,self.sp,self.twin)
        self.assertEqual(json.loads(self.ob.data[PV.LOCAL_RECORD])['piece'],self.twin)
        self.assertIsNot(self.ob.data[PV.LOCAL_INPUT],baseline)
        self.assert_stamp(self.ob.data[PV.LOCAL_INPUT])
        self.assertEqual(PV.restore_local_inputs(self.sp,[self.twin]),{self.twin})
        expected=self.reflected(before)
        np.testing.assert_allclose(PV.hand_shape(self.ob)[2],expected,atol=.0001,rtol=0)
        np.testing.assert_array_equal(np.array([v.co[:] for v in outsider.data.vertices]),original)
        self.assertEqual(outsider.data,baseline)
        SS.require_source(self.ob)

    def test_control_side_transfers_material_generation(self):
        from ac9_cloth_sim.core import material_frame as MF
        for pc in self.sp['pieces']:MF.record(pc,np.eye(2),np.zeros(2),0.)
        ST.write(self.ctx,self.sp,keep=True)
        self.ob.data['ac9_material_frame']=json.dumps(S.piece_index(self.sp)['A'][MF.KEY])
        PV.require_layout_generations(self.sp)
        PV.activate_side(self.ctx,self.sp,self.twin)
        PV.require_layout_generations(self.sp)

    def test_world_archive_switch_preserves_its_storage_format(self):
        flat,t,world=PV.hand_shape(self.ob)
        PV.keep_shape(self.sp,'A',flat,t,world)
        PV.activate_side(self.ctx,self.sp,self.twin)
        me=PV._kept(self.sp)[self.twin]
        record=json.loads(me[PV.KEEP_PROP])
        self.assertTrue(record['world']);self.assertNotIn('matrix',record)
        expected=self.reflected(world)
        np.testing.assert_allclose(np.array([v.co[:] for v in me.vertices])*1000,expected,atol=.0001,rtol=0)
        self.assert_stamp(me)
        PV.center_control_origins(self.ctx,self.sp,[self.ob])
        np.testing.assert_allclose(np.array([v.co[:] for v in PV._kept(self.sp)[self.twin].vertices])*1000,expected,atol=.0001,rtol=0)

    def test_control_side_transfers_generated_coordinate_frame(self):
        from mathutils import Matrix
        old=self.ob.matrix_world.copy()
        PV._set_world_co(self.ob,PV._world_co(self.ob),old @ Matrix.Translation((.017,.009,.003)),from_matrix=old)
        original=PV.generated_co(self.ob,np.array([v.co[:] for v in self.ob.data.vertices]))
        PV.activate_side(self.ctx,self.sp,self.twin)
        expected=self.reflected(original,.001)
        np.testing.assert_allclose(PV.generated_co(self.ob,np.array([v.co[:] for v in self.ob.data.vertices])),expected,atol=1e-7,rtol=0)

    def legacy_reverse_stamp(self):
        self.ob.data['ac9_material_topology']=SS.topology_key(np.array([p.vertices[:] for p in self.ob.data.polygons])[:,::-1],len(self.ob.data.vertices))
        self.ob.data.pop('ac9_material_topology_schema',None)

    def test_old_reversed_record_is_proven_without_changing_shape(self):
        self.legacy_reverse_stamp();before=PV.hand_shape(self.ob)[2].copy()
        DR.screen_ready(self.ctx,None)
        self.ob=PV.objects(self.sp)['A']
        SS.require_source(self.ob);self.assert_stamp(self.ob.data)
        np.testing.assert_array_equal(PV.hand_shape(self.ob)[2],before)

    def test_external_all_face_reversal_is_not_old_record_repair(self):
        self.ob.data.pop('ac9_material_topology_schema',None)
        self.ob.data.flip_normals()
        before=PV.hand_shape(self.ob)[2].copy();stamp=self.ob.data['ac9_material_topology']
        with self.assertRaises(SS.SyncError):DR.screen_ready(self.ctx,None)
        ob=PV.objects(self.sp)['A']
        self.assertEqual(ob.data['ac9_material_topology'],stamp)
        np.testing.assert_array_equal(PV.hand_shape(ob)[2],before)

    def test_new_record_never_uses_legacy_repair(self):
        self.legacy_reverse_stamp();self.ob.data['ac9_material_topology_schema']=1
        with self.assertRaises(SS.SyncError):DR.screen_ready(self.ctx,None)

    def test_new_record_cannot_silently_become_an_unrecorded_legacy_surface(self):
        del self.ob.data['ac9_material_topology']
        with self.assertRaises(SS.SyncError):SS.require_source(self.ob)

    def test_old_unrecorded_surface_remains_compatible(self):
        self.ob.data.pop('ac9_material_topology_schema',None)
        del self.ob.data['ac9_material_topology']
        SS.require_source(self.ob)
        DR.screen_ready(self.ctx,None)
        self.ob=PV.objects(self.sp)['A'];self.assert_stamp(self.ob.data)

    def test_invalid_archive_refuses_before_publishing_any_shape(self):
        PV.save_before_seam(self.ob,self.sp)
        archive=PV.before_seam(self.sp)['A'];archive.flip_normals()
        bad_faces=[p.vertices[:] for p in archive.polygons]
        before=self.ob.data.session_uid;stamp=self.ob.data['ac9_material_topology']
        meshes={m.session_uid for m in bpy.data.meshes}
        with self.assertRaises(SS.SyncError):PV.activate_side(self.ctx,self.sp,self.twin)
        self.assertEqual(self.ob[PV.PROP],'A');self.assertEqual(self.ob.data.session_uid,before)
        self.assertEqual(self.ob.data['ac9_material_topology'],stamp)
        # The operation's existing rollback replaces retained archives with
        # owned snapshots. Count allocations, and verify the archive contents.
        self.assertEqual(len(bpy.data.meshes),len(meshes))
        restored=PV.before_seam(self.sp)['A']
        self.assertEqual(restored.get('ac9_material_topology'),stamp)
        self.assertEqual([p.vertices[:] for p in restored.polygons],bad_faces)

    def test_changed_legacy_material_point_identity_refuses(self):
        self.legacy_reverse_stamp()
        a=self.ob.data.attributes[PV.FLAT_ATTR]
        v0=a.data[0].vector[:];v1=a.data[1].vector[:]
        a.data[0].vector=v1;a.data[1].vector=v0
        with self.assertRaises(SS.SyncError):DR.screen_ready(self.ctx,None)

    def test_stale_material_region_cannot_be_relabelled_as_current(self):
        from ac9_cloth_sim.core import material_frame as MF
        for pc in self.sp['pieces']:MF.record(pc,np.eye(2),np.zeros(2),0.)
        ST.write(self.ctx,self.sp,keep=True)
        saved=dict(S.piece_index(self.sp)['A'][MF.KEY],regions=[['A','other-cut']])
        self.ob.data['ac9_material_frame']=json.dumps(saved)
        with self.assertRaises(ValueError):PV.activate_side(self.ctx,self.sp,self.twin)

    def test_shared_live_keep_can_switch_both_ways_without_duplicate_owners(self):
        PV.keep(self.ob,self.sp)
        for name in (self.twin,'A',self.twin,'A'):
            PV.activate_side(self.ctx,self.sp,name)
            self.assertEqual(set(PV._kept(self.sp)),{name})
            self.assertNotIn(PV.KEEP_PROP,self.ob.data)
            self.assertNotIn(PV.BEFORE_SEAM_PROP,self.ob.data)

    def test_legacy_reversed_archives_are_validated_again_on_reuse(self):
        PV.save_before_seam(self.ob,self.sp);PV.keep(self.ob,self.sp)
        for me in {self.ob.data,*PV.before_seam(self.sp).values(),*PV._kept(self.sp).values()}:
            me.pop('ac9_material_topology_schema',None)
            t=np.array([p.vertices[:] for p in me.polygons])
            me['ac9_material_topology']=SS.topology_key(t[:,::-1],len(me.vertices))
        DR.screen_ready(self.ctx,None)
        self.ob=PV.objects(self.sp)['A']
        for name in (self.twin,'A'):
            PV.activate_side(self.ctx,self.sp,name)
            self.assertEqual(set(PV._kept(self.sp)),{name})
            for me in (self.ob.data,PV._kept(self.sp)[name],PV.before_seam(self.sp)[name]):self.assert_stamp(me)

    def test_invalid_generated_data_never_allocates_a_legacy_repair(self):
        self.legacy_reverse_stamp()
        self.ob.data.attributes[PV.GEN_ATTR].data[0].vector.x=float('nan')
        count=len(bpy.data.meshes)
        for _ in range(3):
            with self.assertRaises(SS.SyncError):DR.screen_ready(self.ctx,None)
            self.assertEqual(len(bpy.data.meshes),count)

    def test_legacy_unrecorded_external_reversal_cannot_be_certified_by_writers(self):
        v,t,x=PV.hand_shape(self.ob)
        self.ob.data.pop('ac9_material_topology_schema',None)
        self.ob.data.pop('ac9_material_topology',None)
        self.ob.data.flip_normals()
        SS.require_source(self.ob)  # Reading old files remains supported.
        before=[p.vertices[:] for p in self.ob.data.polygons]
        with self.assertRaises(SS.SyncError):DR.screen_ready(self.ctx,None)
        self.ob=PV.objects(self.sp)['A']
        self.assertEqual([p.vertices[:] for p in self.ob.data.polygons],before)
        with self.assertRaises(SS.SyncError):PV.activate_side(self.ctx,self.sp,self.twin)
        self.ob=PV.objects(self.sp)['A']
        with self.assertRaises(SS.SyncError):PV.split_pair(self.ctx,self.sp,ST.get(self.ctx)[1],'A',self.twin,keep_shape=True)
        with self.assertRaises(SS.SyncError):PV.remesh_candidate(self.ob,v,t)

    def test_rejected_private_construction_leaves_no_mesh(self):
        v,t,x=PV.hand_shape(self.ob);bad=np.vstack([t,t[:1]])
        count=len(bpy.data.meshes)
        with self.assertRaises(ValueError):PV._mesh('InvalidOutput',v,bad,x,np.zeros(3))
        self.assertEqual(len(bpy.data.meshes),count)
        with self.assertRaises(ValueError):PV.remesh_candidate(self.ob,v,bad)
        self.assertEqual(len(bpy.data.meshes),count)

    def records(self,prop):
        return [me for me in bpy.data.meshes if me.get(prop) and json.loads(me[prop]).get('piece')=='A']

    def test_keep_then_before_seam_issues_only_the_destination_role(self):
        PV.keep(self.ob,self.sp);PV.save_before_seam(self.ob,self.sp)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertEqual(len(self.records(PV.BEFORE_SEAM_PROP)),1)
        self.assertNotIn(PV.KEEP_PROP,PV.before_seam(self.sp)['A'])
        PV.restore_before_seam(self.sp,['A'])
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertEqual(len(self.records(PV.BEFORE_SEAM_PROP)),0)
        PV.forget(self.sp,['A']);self.assertEqual(len(self.records(PV.KEEP_PROP)),0)

    def test_local_result_and_restore_never_duplicate_the_kept_owner(self):
        guard=patch.object(SEL,'_projecting',[True]);guard.start();self.addCleanup(guard.stop)
        PV.keep(self.ob,self.sp);original=PV._kept(self.sp)['A']
        before=PV.hand_shape(self.ob)[2].copy()
        PV.write_local_result(self.ob,(before+[0,0,7])*.001)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertEqual(PV._kept(self.sp)['A'],original)
        self.assertNotIn(PV.KEEP_PROP,self.ob.data)
        PV.restore_local_inputs(self.sp,['A'])
        np.testing.assert_allclose(PV.hand_shape(self.ob)[2],before,atol=.0001,rtol=0)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertNotIn(PV.KEEP_PROP,self.ob.data)
        PV.forget(self.sp,['A']);self.assertEqual(len(self.records(PV.KEEP_PROP)),0)

    def test_recentering_never_duplicates_kept_ownership(self):
        for vertex in self.ob.data.vertices:vertex.co.x+=.012
        PV.keep(self.ob,self.sp);before=PV.hand_shape(self.ob)[2].copy()
        PV.center_control_origins(self.ctx,self.sp,[self.ob])
        np.testing.assert_allclose(PV.hand_shape(self.ob)[2],before,atol=.0001,rtol=0)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertNotIn(PV.KEEP_PROP,self.ob.data)
        PV.forget(self.sp,['A']);self.assertEqual(len(self.records(PV.KEEP_PROP)),0)

    def test_layout_transfer_assigns_only_the_kept_archive_role(self):
        PV.keep(self.ob,self.sp);old=copy.deepcopy(self.sp)
        rigid=D.move_piece(self.sp,'A',shift=(10,0))
        ST.write(self.ctx,self.sp,keep=True)
        PV.follow_layout(self.sp,rigid,old_spec=old)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertNotIn(PV.KEEP_PROP,self.ob.data)

    def old_dual_role_archive(self):
        PV.keep(self.ob,self.sp);value=self.ob.data[PV.KEEP_PROP]
        PV.save_before_seam(self.ob,self.sp)
        legacy=PV.before_seam(self.sp)['A'];legacy[PV.KEEP_PROP]=value
        self.ob.data.pop(PV.KEEP_PROP,None);self.ob.data.use_fake_user=False
        # This is the old saved representation, not a hand-made malformed face.
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        path=str(Path(temp.name)/'legacy_roles.blend')
        bpy.context.preferences.filepaths.save_version=0;bpy.context.preferences.filepaths.file_preview_type='NONE'
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)
        self.ctx=bpy.context;self.sp=ST.get(self.ctx)[0];self.ob=PV.objects(self.sp)['A']
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertEqual(len(self.records(PV.BEFORE_SEAM_PROP)),1)

    def test_retiring_old_kept_role_preserves_the_saved_before_seam_role(self):
        self.old_dual_role_archive();before=PV.hand_shape(self.ob)[2].copy()
        PV.forget(self.sp,['A'])
        self.assertEqual(len(self.records(PV.KEEP_PROP)),0)
        self.assertEqual(len(self.records(PV.BEFORE_SEAM_PROP)),1)
        self.assertTrue(PV.before_seam(self.sp)['A'].use_fake_user)
        PV.restore_before_seam(self.sp,['A'])
        np.testing.assert_array_equal(PV.hand_shape(self.ob)[2],before)
        self.assertEqual(len(self.records(PV.BEFORE_SEAM_PROP)),0)

    def test_retiring_old_before_seam_role_preserves_the_saved_kept_role(self):
        self.old_dual_role_archive();before=PV.hand_shape(self.ob)[2].copy()
        PV.forget_before_seam(self.sp,['A'])
        self.assertEqual(len(self.records(PV.BEFORE_SEAM_PROP)),0)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertTrue(PV._kept(self.sp)['A'].use_fake_user)
        PV._give_back(self.ob,PV._kept(self.sp)['A'])
        np.testing.assert_array_equal(PV.hand_shape(self.ob)[2],before)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),0)

    def test_legacy_raw_duplicate_role_switch_consumes_only_replaced_owners(self):
        PV.keep(self.ob,self.sp);value=self.ob.data[PV.KEEP_PROP]
        PV.save_before_seam(self.ob,self.sp)
        PV.before_seam(self.sp)['A'][PV.KEEP_PROP]=value
        self.assertEqual(len(self.records(PV.KEEP_PROP)),2)
        for name in (self.twin,'A'):
            PV.activate_side(self.ctx,self.sp,name)
            self.assertEqual(set(PV._kept(self.sp)),{name})
            self.assertEqual(set(PV.before_seam(self.sp)),{name})
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)

    def test_conflicting_old_kept_records_are_preserved_and_refused(self):
        PV.keep(self.ob,self.sp);first=PV._kept(self.sp)['A']
        second=first.copy();second.use_fake_user=True;second.vertices[0].co.z+=.007
        with self.assertRaises(ValueError):PV._kept(self.sp)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),2)
        from ac9_cloth_sim import private_ids
        sizes=(len(bpy.data.meshes),len(bpy.data.objects),len(private_ids._owners))
        for _ in range(3):
            with self.assertRaises(ValueError):PV.activate_side(self.ctx,self.sp,self.twin)
            self.assertEqual((len(bpy.data.meshes),len(bpy.data.objects),len(private_ids._owners)),sizes)
        with self.assertRaises(ValueError):PV.keep(self.ob,self.sp)
        flat,tri,world=PV.hand_shape(self.ob)
        with self.assertRaises(ValueError):PV.keep_shape(self.sp,'A',flat,tri,world)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),2)
        # An explicit discard still consumes every instance of this role.
        PV.forget(self.sp,['A']);self.assertEqual(len(self.records(PV.KEEP_PROP)),0)

    def test_giving_back_an_old_kept_alias_preserves_other_archive_roles(self):
        PV.keep(self.ob,self.sp);value=self.ob.data[PV.KEEP_PROP]
        PV.save_before_seam(self.ob,self.sp)
        PV.before_seam(self.sp)['A'][PV.KEEP_PROP]=value
        PV._give_back(self.ob,PV._kept(self.sp)['A'])
        self.assertEqual(len(self.records(PV.KEEP_PROP)),0)
        self.assertEqual(len(self.records(PV.BEFORE_SEAM_PROP)),1)

    def test_hidden_old_before_seam_recovery_replaces_all_kept_aliases(self):
        PV.keep(self.ob,self.sp);value=self.ob.data[PV.KEEP_PROP]
        PV.save_before_seam(self.ob,self.sp)
        PV.before_seam(self.sp)['A'][PV.KEEP_PROP]=value
        PV.remove(['A'],self.sp,forget_kept=False)
        PV.restore_before_seam(self.sp,['A'])
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertEqual(len(self.records(PV.BEFORE_SEAM_PROP)),0)

    def test_hidden_local_recovery_replaces_all_identical_kept_aliases(self):
        guard=patch.object(SEL,'_projecting',[True]);guard.start();self.addCleanup(guard.stop)
        before=PV.hand_shape(self.ob)[2].copy()
        PV.write_local_result(self.ob,(before+[0,0,7])*.001)
        PV.keep(self.ob,self.sp)
        same=self.ob.data.copy();same.use_fake_user=True
        PV.remove(['A'],self.sp,forget_kept=False)
        PV.restore_local_inputs(self.sp,['A'])
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        kept=PV._kept(self.sp)['A'];rec=json.loads(kept[PV.KEEP_PROP])
        world=(np.c_[np.array([v.co[:] for v in kept.vertices]),np.ones(len(kept.vertices))] @ np.asarray(rec['matrix']).reshape(4,4).T)[:,:3]*1000
        np.testing.assert_allclose(world,before,atol=.0001,rtol=0)

    def test_invalid_new_kept_shape_does_not_discard_its_predecessor(self):
        PV.keep(self.ob,self.sp);original=PV._kept(self.sp)['A']
        v,t,x=PV.hand_shape(self.ob);bad=np.vstack([t,t[:1]])
        with self.assertRaises(ValueError):PV.keep_shape(self.sp,'A',v,bad,x)
        self.assertEqual(PV._kept(self.sp)['A'],original)

    def conflicting_legacy_records(self):
        PV.keep(self.ob,self.sp)
        other=self.ob.data.copy();other.use_fake_user=True
        other.vertices[0].co.z+=.007
        return other

    def test_explicit_placed_reset_exits_saved_conflict(self):
        self.conflicting_legacy_records()
        with tempfile.TemporaryDirectory() as tmp:
            path=str(Path(tmp)/'legacy_conflict.blend')
            bpy.ops.wm.save_as_mainfile(filepath=path)
            bpy.ops.wm.open_mainfile(filepath=path)
        self.ctx=bpy.context;self.sp=ST.get(self.ctx)[0]
        ob=PV.objects(self.sp)['A']
        for obj in self.ctx.selected_objects:obj.select_set(False)
        ob.select_set(True);self.ctx.view_layer.objects.active=ob
        with self.assertRaises(ValueError):DR.screen_ready(self.ctx,None)
        self.assertEqual(bpy.ops.ac9_cloth_sim.reset_placed(),{'FINISHED'})
        self.assertFalse(self.records(PV.KEEP_PROP))
        DR.screen_ready(self.ctx,None)

    def test_failed_explicit_reset_restores_both_conflicting_records(self):
        from ac9_cloth_sim import placement as PL
        self.conflicting_legacy_records()
        before=sorted(tuple(v.co[:]) for me in self.records(PV.KEEP_PROP) for v in me.vertices)
        self.ob.select_set(True);self.ctx.view_layer.objects.active=self.ob
        with patch.object(DR,'prepare',side_effect=ValueError('injected preparation refusal')):
            with self.assertRaisesRegex(RuntimeError,'injected preparation refusal'):
                bpy.ops.ac9_cloth_sim.reset_placed()
        after=sorted(tuple(v.co[:]) for me in self.records(PV.KEEP_PROP) for v in me.vertices)
        self.assertEqual(before,after)
        self.assertEqual(len(self.records(PV.KEEP_PROP)),2)

    def test_failed_part_to_seam_does_not_copy_archive_membership(self):
        from ac9_cloth_sim import place_seam as PS
        PV.keep(self.ob,self.sp)
        with patch.object(PS,'_move_prepared',return_value=(False,'injected refusal')):
            self.assertFalse(PS.move(self.ctx,self.sp,'A')[0])
        self.assertEqual(len(self.records(PV.KEEP_PROP)),1)
        self.assertNotIn(PV.KEEP_PROP,PV.objects(self.sp)['A'].data)

    def test_legacy_repair_rolls_back_if_later_fold_plan_refuses(self):
        self.legacy_reverse_stamp();before=PV.hand_shape(self.ob)[2].copy();stamp=self.ob.data['ac9_material_topology']
        with patch.object(SS,'_fold_plan',side_effect=ValueError('later failure')):
            with self.assertRaises(SS.SyncError):DR.screen_ready(self.ctx,None)
        ob=PV.objects(self.sp)['A']
        self.assertEqual(ob.data['ac9_material_topology'],stamp)
        self.assertIsNone(ob.data.get('ac9_material_topology_schema'))
        np.testing.assert_array_equal(PV.hand_shape(ob)[2],before)


class MaterialTopologyYContract(MaterialTopologyContract):
    plane='y'
    center=(13.,27.,0.)


if __name__=='__main__':unittest.main()
