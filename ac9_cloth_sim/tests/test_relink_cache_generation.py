"""Load-time path expansion must not grant a foreign cache access to visible geometry."""
import json,struct,tempfile,unittest,shutil
from pathlib import Path
from unittest.mock import patch
import bpy,numpy as np
from ac9_cloth_sim import dress as D,job_archive as J
from ac9_cloth_sim.core import job_workspace as W

class CacheGeneration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.saved=self.root/'saved';self.saved.mkdir()
        bpy.ops.wm.save_as_mainfile(filepath=str(self.saved/'private.blend'))
        mesh=bpy.data.meshes.new('LatencyCacheProof')
        mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)])
        self.obj=bpy.data.objects.new(D.GARMENT_PREFIX+'LatencyCacheProof',mesh)
        bpy.context.scene.collection.objects.link(self.obj)
        self.mod=self.obj.modifiers.new('Owned cache','MESH_CACHE');self.mod.cache_format='PC2'
        self.mod.filepath='//gone/run42/drape.pc2'
        self.obj['ac9_job']='//AC9_ClothSim_jobs/run42'
        self.obj['ac9_job_recovery']=str(self.root/'gone-recovery')
        self.obj['ac9_job_generation']='expected-generation'
        self.exports=[]
        self.patch=patch.object(J,'_submit',side_effect=lambda *a,**k:self.exports.append(a));self.patch.start()

    def tearDown(self):
        self.patch.stop()
        bpy.data.objects.remove(self.obj,do_unlink=True)

    def source(self,token='foreign-generation',offset=2):
        p=self.root/'working'/'run42';p.mkdir(parents=True)
        (p/'job.json').write_text(json.dumps(dict(names=['A'],stages=[])))
        np.savez(p/'scene.idx.npz',offs=[0],fp=[0],F=[[0,1,2]],flat=[[0.,0.],[1.,0.],[0.,1.]],Xinit=[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        np.savez(p/'pattern.npz',names=['A'])
        points=np.array([[offset,offset,offset],[1+offset,offset,offset],[offset,1+offset,offset]],dtype='<f4')
        (p/'drape.pc2').write_bytes(struct.pack('<12siiffi',b'POINTCACHE2\0',1,3,0.,1.,1)+points.tobytes())
        W.seal_finished(p,dict(job=str(p.resolve()),token=token,writer_released=True,gui_complete=True))
        return p

    def target(self,token='foreign-generation'):
        source=self.source(token);target=self.saved/'AC9_ClothSim_jobs'/'run42'
        W.archive_finished(source,target);return target

    def evaluated(self):
        bpy.context.scene.frame_set(1);bpy.context.view_layer.update()
        return np.array([v.co[:] for v in self.obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices])

    def test_foreign_alive_candidate_keeps_evaluated_shape_and_reference(self):
        self.target();before=self.evaluated();path=self.mod.filepath
        D._relink_jobs()
        np.testing.assert_array_equal(self.evaluated(),before)
        self.assertEqual(self.mod.filepath,path);self.assertFalse(self.exports)

    def test_matching_published_generation_can_restore_missing_cache(self):
        target=self.target('expected-generation');D._relink_jobs()
        self.assertEqual(Path(bpy.path.abspath(self.mod.filepath)),target/'drape.pc2')
        np.testing.assert_array_equal(self.evaluated()[0],[2,2,2]);self.assertFalse(self.exports)

    def test_foreign_relocated_candidate_does_not_strip_owned_modifier(self):
        self.target();self.obj['ac9_job']=str(self.root/'missing'/'run42')
        before=self.evaluated();path=self.mod.filepath;D._relink_jobs()
        self.assertIn(self.mod.name,self.obj.modifiers)
        self.assertEqual(self.mod.filepath,path);np.testing.assert_array_equal(self.evaluated(),before)
        self.assertFalse(self.exports)

    def test_matching_relocated_candidate_retains_authority(self):
        target=self.target('expected-generation');self.obj['ac9_job']=str(self.root/'missing'/'run42')
        D._relink_jobs();self.assertEqual(self.obj['ac9_job'],str(target))
        self.assertEqual(Path(bpy.path.abspath(self.mod.filepath)),target/'drape.pc2')
        np.testing.assert_array_equal(self.evaluated()[0],[2,2,2]);self.assertFalse(self.exports)

    def test_legacy_reference_keeps_existing_read_capability(self):
        target=self.target();del self.obj['ac9_job_generation'];D._relink_jobs()
        self.assertEqual(Path(bpy.path.abspath(self.mod.filepath)),target/'drape.pc2')
        self.assertFalse(self.exports)

    def test_unplanned_sealed_source_is_not_adopted(self):
        source=self.source('expected-generation');self.obj['ac9_job']=str(source)
        before=self.evaluated();path=self.mod.filepath;D._relink_jobs()
        self.assertEqual(self.mod.filepath,path);np.testing.assert_array_equal(self.evaluated(),before)
        self.assertFalse(self.exports)

    def test_real_working_source_survives_failed_recovery_copy(self):
        with patch.object(J,'working_root',return_value=self.root/'AC9_ClothSim_work'), \
             patch.object(J,'_recovery_root',return_value=self.root/'recovery/AC9_ClothSim_jobs'):
            source=Path(D.job_dir(bpy.context,working=True))
            for file in self.source().iterdir():
                if file.name != W.SEAL: shutil.copyfile(file,source/file.name)
            lease=dict(job=str(source),token='expected-generation',writer_released=True,gui_complete=True)
            J.accept_result(self.obj,str(source),lease)
            self.mod.filepath='//gone/'+source.name+'/drape.pc2'
            with patch.object(W,'archive_finished',side_effect=OSError('recovery unavailable')):
                with self.assertRaisesRegex(OSError,'recovery unavailable'):
                    J.finish(bpy.context,str(source),self.obj.name,lease)
            np.testing.assert_array_equal(self.evaluated()[0],[0,0,0])
            D._relink_jobs()
            self.assertEqual(Path(bpy.path.abspath(self.mod.filepath)).resolve(),source/'drape.pc2')
            np.testing.assert_array_equal(self.evaluated()[0],[2,2,2]);self.assertFalse(self.exports)

    def test_invalid_zero_generation_is_rejected_on_relocation(self):
        self.target();self.obj['ac9_job']=str(self.root/'missing/run42')
        self.obj['ac9_job_generation']=0
        before=self.evaluated();path=self.mod.filepath;owned=self.obj['ac9_job']
        D._relink_jobs()
        self.assertEqual(self.obj['ac9_job'],owned);self.assertEqual(self.mod.filepath,path)
        np.testing.assert_array_equal(self.evaluated(),before);self.assertFalse(self.exports)

    def test_null_plan_or_seal_skips_only_bad_object(self):
        source=self.source('expected-generation')
        (source/W.SEAL).unlink()
        W._write(source/W.PLAN,dict(version=1,generation='expected-generation',working=str(source.resolve())))
        lease=dict(job=str(source.resolve()),token='expected-generation',writer_released=True,gui_complete=True)
        W.seal_finished(source,lease)
        target=self.saved/'AC9_ClothSim_jobs/run42';W.archive_finished(source,target)
        good=self.obj.copy();good.name=D.GARMENT_PREFIX+'ZValidCacheProof'
        bpy.context.scene.collection.objects.link(good);good['ac9_job']=str(target)
        self.obj['ac9_job']=str(source)
        originals={name:(source/name).read_bytes() for name in (W.PLAN,W.SEAL)}
        try:
            for name in (W.PLAN,W.SEAL):
                with self.subTest(invalid=name):
                    for key,data in originals.items(): (source/key).write_bytes(data)
                    (source/name).write_text('null')
                    self.mod.filepath='//gone/run42/drape.pc2'
                    good.modifiers[0].filepath='//gone/run42/drape.pc2'
                    before=self.evaluated();path=self.mod.filepath
                    D._relink_jobs()
                    self.assertEqual(self.mod.filepath,path);np.testing.assert_array_equal(self.evaluated(),before)
                    self.assertEqual(Path(bpy.path.abspath(good.modifiers[0].filepath)),target/'drape.pc2')
                    bpy.context.view_layer.update()
                    np.testing.assert_array_equal(good.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices[0].co[:],[2,2,2])
                    self.assertFalse(self.exports)
        finally: bpy.data.objects.remove(good,do_unlink=True)

    def test_null_recovery_seal_keeps_following_valid_object_relinkable(self):
        source=self.source('expected-generation')
        recovery=self.root/'recovery/AC9_ClothSim_jobs/run42'
        W.archive_finished(source,recovery)
        target=self.saved/'AC9_ClothSim_jobs/run42';W.archive_finished(source,target)
        self.obj['ac9_job']=str(recovery)
        self.obj['ac9_job_recovery']=str(recovery)
        good=self.obj.copy();good.name=D.GARMENT_PREFIX+'ZValidRecoveryProof'
        good['ac9_job']=str(target);good['ac9_job_recovery']=str(self.root/'gone-recovery')
        bpy.context.scene.collection.objects.link(good)
        (recovery/W.SEAL).write_text('null')
        before=self.evaluated();path=self.mod.filepath;owned=self.obj['ac9_job']
        try:
            D._relink_jobs()
            self.assertEqual(self.obj['ac9_job'],owned);self.assertEqual(self.mod.filepath,path)
            np.testing.assert_array_equal(self.evaluated(),before)
            self.assertEqual(Path(bpy.path.abspath(good.modifiers[0].filepath)),target/'drape.pc2')
            bpy.context.view_layer.update()
            np.testing.assert_array_equal(good.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices[0].co[:],[2,2,2])
            self.assertFalse(self.exports)
        finally: bpy.data.objects.remove(good,do_unlink=True)

    def test_tampered_sealed_payload_is_not_attached(self):
        target=self.target('expected-generation');(target/'drape.pc2').write_bytes(b'tampered')
        before=self.evaluated();path=self.mod.filepath;D._relink_jobs()
        self.assertEqual(self.mod.filepath,path);np.testing.assert_array_equal(self.evaluated(),before)
        self.assertFalse(self.exports)

if __name__=='__main__':unittest.main()
