"""Raw reads reuse bytes, while replacements and failed reads invalidate them."""
import builtins
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bpy
import numpy as np
from ac9_cloth_sim.core import read_cache as RC
from ac9_cloth_sim import dress as DR
from ac9_cloth_sim import overlay as OV


class SharedReads(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='shared_read_test_'))
        self.path = self.root/'sample.bin'
        self.path.write_bytes(b'abc')
        self.cache = RC.FileReadCache()
        DR._PC2.clear(); DR._PC2.update(key=None, co=None)

    def test_unchanged_raw_read_opens_once(self):
        original=Path.read_bytes
        with patch.object(Path, 'read_bytes', autospec=True, side_effect=lambda p: original(Path(p))) as read:
            for _ in range(10):
                self.assertEqual(self.cache.read(self.path, lambda p: Path(p).read_bytes()), b'abc')
            self.assertEqual(read.call_count, 1)

    def test_same_path_replacement_with_preserved_size_and_mtime(self):
        self.assertEqual(self.cache.read(self.path, lambda p: Path(p).read_bytes()), b'abc')
        stamp = self.path.stat()
        other = self.root/'replacement'; other.write_bytes(b'xyz')
        os.utime(other, ns=(stamp.st_atime_ns,stamp.st_mtime_ns)); os.replace(other,self.path)
        self.assertEqual(self.cache.read(self.path, lambda p: Path(p).read_bytes()), b'xyz')

    def test_in_place_update_and_delete_recreate(self):
        self.cache.read(self.path, lambda p: Path(p).read_bytes())
        stamp = self.path.stat()
        self.path.write_bytes(b'def');os.utime(self.path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns+10000000))
        self.assertEqual(self.cache.read(self.path, lambda p: Path(p).read_bytes()), b'def')
        self.path.unlink()
        with self.assertRaises(OSError):self.cache.read(self.path,lambda p: Path(p).read_bytes())
        self.path.write_bytes(b'new')
        self.assertEqual(self.cache.read(self.path,lambda p: Path(p).read_bytes()),b'new')

    def test_failures_are_not_cached(self):
        with self.assertRaises(ValueError):
            self.cache.read(self.path,lambda p: (_ for _ in ()).throw(ValueError('injected')))
        self.assertEqual(self.cache.read(self.path,lambda p: Path(p).read_bytes()),b'abc')

    def test_change_during_read_is_rejected(self):
        def unstable(p):
            result=Path(p).read_bytes();Path(p).write_bytes(b'longer');return result
        with self.assertRaises(OSError):self.cache.read(self.path,unstable)
        self.assertEqual(self.cache.read(self.path,lambda p: Path(p).read_bytes()),b'longer')

    def test_memory_and_entry_limits(self):
        cache=RC.FileReadCache(entries=1,byte_limit=5)
        cache.read(self.path,lambda p:'1234')
        other=self.root/'other';other.write_bytes(b'2')
        cache.read(other,lambda p:'1234')
        self.assertEqual(len(cache._items),1);self.assertEqual(cache._bytes,4)
        cache.read(other,lambda p:'123456')  # existing value is reused
        other.write_bytes(b'changed')
        cache.read(other,lambda p:'123456')
        self.assertEqual(len(cache._items),0)

    def frames(self):
        self.path=self.root/'drape.pc2'
        data=np.arange(18,dtype=np.float32).reshape(3,2,3)
        DR.write_pc2(str(self.path),data)
        return data

    def test_pc2_identical_and_clamped_frames_do_not_reopen(self):
        data=self.frames();actual=DR._pc2_frame(str(self.path),0)
        with patch.object(DR,'open',side_effect=AssertionError('cache hit reopened file'),create=True):
            for _ in range(100):self.assertIs(DR._pc2_frame(str(self.path),-100),actual)
        np.testing.assert_array_equal(actual,data[0])
        last=DR._pc2_frame(str(self.path),100)
        with patch.object(DR,'open',side_effect=AssertionError('clamped hit reopened'),create=True):
            self.assertIs(DR._pc2_frame(str(self.path),3),last)
        np.testing.assert_array_equal(last,data[-1])
        np.testing.assert_array_equal(DR._pc2_frame(str(self.path),1),data[1])

    def test_pc2_same_name_new_file_and_in_place_live_update(self):
        data=self.frames();DR._pc2_frame(str(self.path),0);stamp=self.path.stat()
        DR.write_pc2(str(self.path),data+100)
        os.utime(self.path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
        np.testing.assert_array_equal(DR._pc2_frame(str(self.path),0),data[0]+100)
        with builtins.open(self.path,'r+b') as stream:
            stream.seek(32);stream.write((data[0]+200).tobytes())
        os.utime(self.path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns+10000000))
        np.testing.assert_array_equal(DR._pc2_frame(str(self.path),0),data[0]+200)

    def test_pc2_missing_or_changed_during_read_does_not_reuse_old(self):
        data=self.frames();DR._pc2_frame(str(self.path),0)
        self.path.unlink();self.assertIsNone(DR._pc2_frame(str(self.path),0))
        DR.write_pc2(str(self.path),data)
        stamp=RC.file_version(self.path)
        with patch.object(RC,'file_version',side_effect=[stamp,stamp[:-1]+(stamp[-1]+1,)]):
            self.assertIsNone(DR._pc2_frame(str(self.path),0))
        np.testing.assert_array_equal(DR._pc2_frame(str(self.path),0),data[0])

    def test_known_pc2_generation_refreshes_same_stamp_via_shared_reader(self):
        data=self.frames();stamp=RC.file_version(self.path);stat=self.path.stat()
        mesh=bpy.data.meshes.new('GenerationProbe');mesh.from_pydata(data[0].tolist(),[],[])
        ob=bpy.data.objects.new('GenerationProbe',mesh)
        mc=ob.modifiers.new('Cache','MESH_CACHE');mc.filepath=str(self.path);mc.frame_start=1
        ob.modifiers.new('Thickness','SOLIDIFY')
        bpy.context.scene.frame_set(1)
        try:
            ob['ac9_job_generation']='A'
            np.testing.assert_array_equal(DR.garment_co(bpy.context,ob),data[0])
            with builtins.open(self.path,'r+b') as stream:
                stream.seek(32);stream.write((data[0]+300).tobytes())
            os.utime(self.path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
            if os.name=='nt':self.assertEqual(RC.file_version(self.path),stamp)
            ob['ac9_job_generation']='B'
            np.testing.assert_array_equal(DR.garment_co(bpy.context,ob),data[0]+300)
            with patch.object(DR,'open',side_effect=AssertionError('same generation reopened'),create=True):
                for _ in range(100):np.testing.assert_array_equal(DR.garment_co(bpy.context,ob),data[0]+300)
            ob['ac9_job_generation']='A'  # never revive a superseded byte snapshot
            np.testing.assert_array_equal(DR.garment_co(bpy.context,ob),data[0]+300)
        finally:bpy.data.objects.remove(ob);bpy.data.meshes.remove(mesh)


class SeamRawReads(unittest.TestCase):
    """Finite disjoint triangles isolate cache reuse from cloth solver quality."""
    def setUp(self):
        self.root=Path(tempfile.mkdtemp(prefix='seam_raw_read_test_'))
        self.flat=np.array([[0,0],[30,0],[0,30],[100,0],[130,0],[100,30]],float)
        self.faces=np.array([[0,1,2],[3,4,5]],np.int32)
        self.mesh=bpy.data.meshes.new('RawReadMesh')
        self.mesh.from_pydata(np.c_[self.flat/1000,np.zeros(6)].tolist(),[],self.faces.tolist())
        self.ob=bpy.data.objects.new('RawReadOwner',self.mesh)
        self.ob['ac9_piece_names']='["A", "B"]'
        attr=self.mesh.attributes.new('ac9_piece','INT','FACE');attr.data.foreach_set('value',[0,1])
        self.mesh.uv_layers.new(name='UVMap').data.foreach_set('uv',(self.flat[self.faces.ravel()]/1000).ravel())
        self.index=dict(flat=self.flat,offs=np.array([0,3]),F=self.faces,fp=np.array([0,1]),
                        E_st=np.array([[0,3]]),E_seam=np.array(['S1']))
        np.savez(self.root/'scene.idx.npz',**self.index)
        (self.root/'job.json').write_text(json.dumps(dict(names=['A','B'])))
        self.spec=dict(seams=[dict(id='S1',a=dict(piece='A'),b=dict(piece='B'))])
        OV._result_reads.clear()
        self.fallback=patch.object(OV,'_scene_seam_index',return_value=None);self.fallback.start()
    def tearDown(self):
        self.fallback.stop();bpy.data.objects.remove(self.ob);bpy.data.meshes.remove(self.mesh)
        OV._result_reads.clear()
    def read(self):return OV._seam_index(str(self.root),self.ob,6,self.spec,{})

    def test_retargeted_id_does_not_poison_cached_raw_stitches(self):
        self.assertEqual(len(self.read()[2]),1)
        with patch.object(OV.np,'load',wraps=OV.np.load) as load:
            self.spec['seams'][0]['a']['piece']='B'
            self.assertEqual(len(self.read()[2]),0)
            self.spec['seams'][0]['a']['piece']='A'
            self.assertEqual(len(self.read()[2]),1)
            self.assertEqual(load.call_count,0)

    def test_cached_bytes_still_revalidate_uv_and_face_ownership(self):
        self.assertEqual(self.read()[-1],'job')
        uv=self.mesh.uv_layers['UVMap'];before=uv.data[0].uv.copy();uv.data[0].uv.x+=1
        self.assertIsNone(self.read());uv.data[0].uv=before
        self.assertEqual(self.read()[-1],'job')
        attr=self.mesh.attributes['ac9_piece'];attr.data[1].value=0
        self.assertIsNone(self.read());attr.data[1].value=1
        self.assertEqual(self.read()[-1],'job')

    def test_same_named_index_and_job_replacements_refresh(self):
        self.assertEqual(self.read()[-1],'job')
        previous=(self.root/'scene.idx.npz').stat()
        changed=dict(self.index,flat=self.flat+2)
        np.savez(self.root/'new.npz',**changed)
        os.utime(self.root/'new.npz',ns=(previous.st_atime_ns,previous.st_mtime_ns))
        os.replace(self.root/'new.npz',self.root/'scene.idx.npz')
        self.assertIsNone(self.read())
        np.savez(self.root/'scene.idx.npz',**self.index)
        self.assertEqual(self.read()[-1],'job')
        (self.root/'new.json').write_text(json.dumps(dict(names=['B','A'])))
        os.replace(self.root/'new.json',self.root/'job.json')
        self.assertIsNone(self.read())

    def test_known_generation_refreshes_same_inode_size_and_times(self):
        self.ob['ac9_job_generation']='A'
        old=self.read()[2].copy();path=self.root/'scene.idx.npz'
        stamp=RC.file_version(path);stat=path.stat()
        changed=dict(self.index,E_st=np.array([[1,4]]))
        import io
        buffer=io.BytesIO();np.savez(buffer,**changed)
        self.assertEqual(len(buffer.getvalue()),stat.st_size)
        with builtins.open(path,'r+b') as stream:stream.write(buffer.getvalue())
        os.utime(path,ns=(stat.st_atime_ns,stat.st_mtime_ns))
        if os.name=='nt':self.assertEqual(RC.file_version(path),stamp)
        self.ob['ac9_job_generation']='B'
        self.assertFalse(np.array_equal(self.read()[2],old))
        np.testing.assert_array_equal(self.read()[2],changed['E_st'])
        with patch.object(OV.np,'load',side_effect=AssertionError('same generation reopened')):
            for _ in range(100):np.testing.assert_array_equal(self.read()[2],changed['E_st'])
        self.ob['ac9_job_generation']='A'
        np.testing.assert_array_equal(self.read()[2],changed['E_st'])


if __name__=='__main__':unittest.main()
