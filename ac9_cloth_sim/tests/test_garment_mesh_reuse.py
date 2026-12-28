# SPDX-License-Identifier: GPL-3.0-or-later
"""garment_object writes only the positions into the garment's mesh when it is the mesh it made last for the same
faces, UVs and pieces and nothing was added to it since; anything else gets a new mesh as before (Blender)."""
import json
import unittest
import numpy as np
import bpy
from ac9_cloth_sim import dress as D


def made(flat, F, fp):
    """A mesh as garment_object makes it (the parts the reuse check reads)."""
    me = bpy.data.meshes.new('reuse_test')
    me.from_pydata((np.c_[flat, np.zeros(len(flat))] * 0.001).tolist(), [], F.tolist())
    me.update()
    me.uv_layers.new(name='UVMap')
    me.attributes.new('ac9_piece', 'INT', 'FACE').data.foreach_set('value', fp.astype(np.int32))
    me[D.TOPOLOGY_PROP] = D._garment_topology(flat, F, fp)
    me[D.TOPOLOGY_ATTRS_PROP] = D._attribute_names(me)
    me['ac9_material_owner'] = '{}'
    me['ac9_control_basis'] = '{}'
    ob = bpy.data.objects.new('reuse_test', me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


class GarmentMeshReuse(unittest.TestCase):
    def setUp(self):
        self.flat = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)
        self.F = np.array([[0, 1, 2], [0, 2, 3]]); self.fp = np.array([0, 1])
        self.ob = made(self.flat, self.F, self.fp)
        self.key = D._garment_topology(self.flat, self.F, self.fp)

    def tearDown(self):
        me = self.ob.data
        bpy.data.objects.remove(self.ob)
        if me.users == 0:
            bpy.data.meshes.remove(me)

    def test_the_same_mesh_is_kept(self):
        self.assertIs(D._same_garment_mesh(self.ob, self.key, self.F, 4), self.ob.data)

    def test_other_faces_uvs_or_pieces_make_a_new_one(self):
        for flat, F, fp in ((self.flat + [1, 0], self.F, self.fp), (self.flat, self.F[:, [0, 2, 1]], self.fp),
                            (self.flat, self.F, self.fp[::-1].copy())):
            self.assertIsNone(D._same_garment_mesh(self.ob, D._garment_topology(flat, F, fp), F, 4))

    def test_anything_added_since_makes_a_new_one(self):
        self.ob.shape_key_add(name='Basis')
        self.assertIsNone(D._same_garment_mesh(self.ob, self.key, self.F, 4))

    def test_an_attribute_added_since_makes_a_new_one(self):
        self.ob.data.attributes.new('paint', 'FLOAT_COLOR', 'POINT')
        self.assertIsNone(D._same_garment_mesh(self.ob, self.key, self.F, 4))

    def test_a_custom_property_of_someone_else_makes_a_new_one(self):
        self.ob.data['someone_else'] = 1
        self.assertIsNone(D._same_garment_mesh(self.ob, self.key, self.F, 4))

    def test_a_shared_mesh_makes_a_new_one(self):
        other = bpy.data.objects.new('reuse_other', self.ob.data)
        try:
            self.assertIsNone(D._same_garment_mesh(self.ob, self.key, self.F, 4))
        finally:
            bpy.data.objects.remove(other)

    def test_a_mesh_made_before_this_check_makes_a_new_one(self):
        del self.ob.data[D.TOPOLOGY_PROP]
        self.assertIsNone(D._same_garment_mesh(self.ob, self.key, self.F, 4))


    def test_points_or_faces_changed_under_the_stamp_make_a_new_one(self):
        # a person deleted a point / applied a modifier and the stamp stayed: never written into
        self.assertIsNone(D._same_garment_mesh(self.ob, self.key, self.F, 5))
        self.assertIsNone(D._same_garment_mesh(self.ob, self.key, self.F[:, [1, 2, 0]], 4))


def mesh_state(ob):
    me = ob.data
    co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers['UVMap'].data.foreach_get('uv', uv)
    pc = np.empty(len(me.polygons), np.int32); me.attributes['ac9_piece'].data.foreach_get('value', pc)
    mi = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('material_index', mi)
    sm = np.empty(len(me.polygons), bool); me.polygons.foreach_get('use_smooth', sm)
    return dict(co=co, lv=lv, uv=uv, piece=pc, slot=mi, smooth=sm, mats=[m.name if m else None for m in me.materials],
                names=ob.get('ac9_piece_names'))


class GarmentObjectReuse(unittest.TestCase):
    """garment_object itself: a press that reuses the mesh leaves what a press that makes it anew leaves."""
    def setUp(self):
        g = np.mgrid[0:4, 0:4].reshape(2, -1).T.astype(float) * 10
        self.flat = g; q = [(i * 4 + j, i * 4 + j + 1, i * 4 + j + 5) for i in range(3) for j in range(3)]
        self.F = np.array(q + [(a, c, c - 1) for a, b, c in q]); self.fp = (np.arange(len(self.F)) % 2)
        self.names = ['A', 'B']
        self.made = []

    def tearDown(self):
        for ob in self.made:
            me = ob.data
            bpy.data.objects.remove(ob)
            if me.users == 0:
                bpy.data.meshes.remove(me)

    def press(self, name, X, F=None, fp=None):
        ob = D.garment_object(bpy.context, name, self.flat, self.F if F is None else F,
                              self.fp if fp is None else fp, X, self.names)
        if ob not in self.made:
            self.made.append(ob)
        return ob

    def X(self, k):
        return np.c_[self.flat, np.full(len(self.flat), 5.0 * k)] + k

    def test_reused_equals_made_anew(self):
        ob = self.press('reuse_go', self.X(0)); me = ob.data
        mat = bpy.data.materials.new('reuse_go_mat'); me.materials.append(mat)
        ob = self.press('reuse_go', self.X(1))
        self.assertIs(ob.data, me)                                    # the same mesh took the positions
        fresh = self.press('reuse_go_fresh', self.X(1))
        fresh.data.materials.clear(); fresh.data.materials.append(mat)
        a, b = mesh_state(ob), mesh_state(fresh)
        for k in a:
            if isinstance(a[k], np.ndarray):
                np.testing.assert_array_equal(a[k], b[k], err_msg=k)
            else:
                self.assertEqual(a[k], b[k], k)
        bpy.data.materials.remove(mat)

    def test_two_looks_since_still_reused_and_a_look_taken_off_puts_all_faces_on_the_first_slot(self):
        # apply_garment writes material_index after the stamp: a garment with two looks must still be reused, and a
        # press without looks leaves every face on slot 0, as a new mesh has it
        from ac9_cloth_sim import look_apply as LA
        ob = self.press('reuse_look', self.X(0)); me = ob.data
        m1, m2 = bpy.data.materials.new('reuse_look_1'), bpy.data.materials.new('reuse_look_2')
        LA.set_slots(me, [m1, m2], self.fp)
        self.assertIsNotNone(me.attributes.get('material_index'))
        ob = self.press('reuse_look', self.X(1))
        self.assertIs(ob.data, me)
        self.assertEqual(mesh_state(ob)['slot'].tolist(), [0] * len(self.F))
        self.assertEqual(mesh_state(ob)['mats'], ['reuse_look_1', 'reuse_look_2'])
        bpy.data.materials.remove(m1); bpy.data.materials.remove(m2)

    def test_a_point_deleted_since_makes_a_new_one_without_failing(self):
        ob = self.press('reuse_del', self.X(0)); me = ob.data
        import bmesh
        bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[0]], context='VERTS'); bm.to_mesh(me); bm.free()
        ob = self.press('reuse_del', self.X(1))
        self.assertIsNot(ob.data, me)
        self.assertEqual(len(ob.data.vertices), len(self.flat))

    def test_other_pieces_make_a_new_one(self):
        ob = self.press('reuse_fp', self.X(0)); me = ob.data
        ob = self.press('reuse_fp', self.X(1), fp=1 - self.fp)
        self.assertIsNot(ob.data, me)
        self.assertEqual(mesh_state(ob)['piece'].tolist(), (1 - self.fp).tolist())


if __name__ == '__main__':
    unittest.main(argv=['test_garment_mesh_reuse'])
