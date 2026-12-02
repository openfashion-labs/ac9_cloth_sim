# SPDX-License-Identifier: GPL-3.0-or-later
"""Rigid outside placement crosses intervening layers and clears its endpoint (Blender)."""
import unittest
import bpy
import numpy as np
import contextlib
from unittest.mock import patch, Mock
from ac9_cloth_sim import outside as O


def sheet(z=0.,size=10.):
    return np.array([[-size,-size,z],[size,-size,z],[size,size,z],[-size,size,z]]),np.array([[0,1,2],[0,2,3]])


def box(lo=(-50.,-50.,-50.),hi=(50.,50.,-40.)):
    a,b,c=lo;d,e,f=hi
    X=np.array([[a,b,c],[d,b,c],[d,e,c],[a,e,c],[a,b,f],[d,b,f],[d,e,f],[a,e,f]])
    F=np.array([[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]])
    return X,F


class Outermost(unittest.TestCase):
    def solve(self,z,others,body=None,**kw):
        X,F=sheet(z)
        W,num=O.correct(X,F,others,box() if body is None else body,8.,**kw)
        np.testing.assert_allclose(W-X,np.broadcast_to(W[0]-X[0],X.shape),atol=1e-10)
        return W,num

    def test_crosses_separate_layers_to_the_outermost(self):
        W,num=self.solve(-1.,[sheet(0.),sheet(20.)])
        np.testing.assert_allclose(W[:,2],28.)
        self.assertEqual(num['cross_after'],0)

    def test_opposing_intervening_face_does_not_block(self):
        X,F=sheet(20.)
        W,_=self.solve(-1.,[sheet(0.),(X,F[:,::-1])])
        np.testing.assert_allclose(W[:,2],28.)

    def test_near_coplanar_layers_do_not_block(self):
        W,_=self.solve(-.001,[sheet(0.),sheet(.002)])
        np.testing.assert_allclose(W[:,2],8.002)

    def test_already_outside_stays_exact(self):
        X,F=sheet(30.)
        W,num=self.solve(30.,[sheet(0.),sheet(20.)])
        np.testing.assert_array_equal(W,X)
        self.assertEqual(num['distance'],0.)

    def test_repeat_does_not_keep_moving(self):
        W,_=self.solve(-1.,[sheet(0.),sheet(20.)])
        V,num=O.correct(W,sheet()[1],[sheet(0.),sheet(20.)],box(),8.)
        np.testing.assert_array_equal(V,W)
        self.assertEqual(num['distance'],0.)

    def test_body_in_front_is_cleared_in_the_same_direction(self):
        W,_=self.solve(-1.,[sheet(0.)],box((-5.,-5.,10.),(5.,5.,20.)))
        np.testing.assert_allclose(W[:,2],28.)

    def test_face_crossing_body_with_all_vertices_outside_is_rejected(self):
        X,F=sheet(15.)
        with self.assertRaisesRegex(ValueError,'body'):
            O.validate_motion(X,F,X,[sheet(0.)],box((-5.,-5.,10.),(5.,5.,20.)))

    def test_tangent_cloth_uses_one_support_plane_move(self):
        X=np.array([[0.,-3.,0.],[0.,3.,0.],[0.,3.,20.],[0.,-3.,20.]])
        W,num=self.solve(-1.,[sheet(0.),(X,sheet()[1])],direction=np.array([0.,0.,1.]))
        self.assertTrue(num.get('support_fallback'))
        np.testing.assert_allclose(W[:,2],28.)

    def test_minimum_shared_pair_distance_is_respected(self):
        W,num=self.solve(-1.,[sheet(0.)],minimum=40.)
        self.assertGreaterEqual(num['distance'],40.)
        np.testing.assert_allclose(W[:,2],39.)

    def test_translation_is_rigid_after_rotating_the_scene(self):
        X,F=sheet(-1.);other,G=sheet(20.);B,H=box()
        rot=np.array([[1.,0.,0.],[0.,.8,-.6],[0.,.6,.8]])
        shift=np.array([120.,-50.,300.])
        W,_=O.correct(X@rot.T+shift,F,[(other@rot.T+shift,G)],(B@rot.T+shift,H),8.)
        np.testing.assert_allclose(W,(X+np.array([0.,0.,29.]))@rot.T+shift,atol=1e-5)

    def test_endpoint_validation_allows_crossing_the_route(self):
        X,F=sheet(-1.);W=X+np.array([0.,0.,29.])
        num=O.validate_motion(X,F,W,[sheet(0.),sheet(20.)],box())
        self.assertEqual(num['cross_after'],0)

    def test_shape_change_still_refused(self):
        X,F=sheet(-1.);W=X.copy();W[0,0]+=1.
        with self.assertRaisesRegex(ValueError,'rigid'):
            O.validate_motion(X,F,W,[sheet(0.)],box())


class LinkedOutermost(unittest.TestCase):
    def setUp(self):
        from ac9_cloth_sim import placed_view as PV
        self.owner=bpy.data.objects.new('OutsidePairFixture',None)
        bpy.context.scene.collection.objects.link(self.owner)
        self.owner[PV.PROP]='A';self.owner[PV.TWIN_PROP]='B'
        X,F=sheet();self.left=X+[-40.,0.,0.];self.F=F
        self.layers=[(self.left.copy(),F),(self.left+[0.,0.,12.],F),
                     (X+[40.,0.,0.],F),
                     (np.array([[40.,-3.,15.],[40.,3.,15.],[40.,3.,25.],[40.,-3.,25.]]),F)]

    def tearDown(self):
        bpy.data.objects.remove(self.owner,do_unlink=True)

    def snapshot(self,*args,**kw):
        X=self.left+np.asarray(self.owner.matrix_world.translation)*1000.
        shapes={'A':dict(X=X,T=self.F,owner='placed',ob=self.owner),
                'B':dict(X=X*[-1.,1.,1.],T=self.F[:,::-1],owner='placed',ob=self.owner)}
        for i,(x,f) in enumerate(self.layers):shapes[str(i)]=dict(X=x,T=f,owner='result',ob=None)
        return shapes,None,None

    def run_pair(self,name):
        from ac9_cloth_sim import store,placed_view as PV,placement as PL,piece_move as PM
        with contextlib.ExitStack() as stack:
            for obj,key,value in [(store,'get',({},)),(PV,'PreparedResetBackup',Mock()),
                    (O.PB,'operation',contextlib.nullcontext(None)),(PL,'body_arrays',box()),
                    (PL,'restore_selection',None),(PV,'sync_pose',None),
                    (PM,'rebase_handles',None),(PV,'invalidate_shown',None)]:
                stack.enter_context(patch.object(obj,key,return_value=value))
            stack.enter_context(patch.object(O,'snapshot',side_effect=self.snapshot))
            return O.move_selected(bpy.context,[name])

    def assert_pair(self,name):
        rows,already=self.run_pair(name)
        self.assertFalse(already);self.assertAlmostEqual(rows[name]['distance'],33.)
        self.assertAlmostEqual(self.owner.matrix_world.translation.z*1000.,33.,places=5)
        for n in ('A','B'):
            v=self.snapshot()[0][n]
            O.validate_motion(v['X'],v['T'],v['X'],self.layers,box())
        old=self.owner.matrix_world.copy()
        rows,already=self.run_pair(name)
        self.assertFalse(rows);self.assertIn(name,already)
        self.assertEqual(self.owner.matrix_world,old)

    def test_left_selected_gets_the_shared_safe_distance(self):self.assert_pair('A')
    def test_right_selected_gets_the_same_distance(self):self.assert_pair('B')

    def test_reversed_left_winding_does_not_reverse_repeat(self):
        self.F=self.F[:,::-1]
        self.assert_pair('A')

    def test_reversed_right_winding_does_not_reverse_repeat(self):
        self.F=self.F[:,::-1]
        self.assert_pair('B')

    def test_unbacked_front_does_not_write(self):
        self.layers=self.layers[-1:]
        before=self.owner.matrix_world.copy()
        with self.assertRaises(ValueError):self.run_pair('B')
        self.assertEqual(self.owner.matrix_world,before)

    def assert_adjacent_does_not_choose_front(self,shared):
        from ac9_cloth_sim import placed_view as PV
        del self.owner[PV.TWIN_PROP]
        base,F=sheet()
        wall=np.array([[0.,-3.,5.],[0.,3.,5.],[0.,3.,35.],[0.,-3.,35.]])
        adjacent=base+[35.,0.,31.]
        for flip in (False,True):
            for side_flip in (False,True):
                self.owner.matrix_world.identity()
                sideF=F[:,::-1] if side_flip else F
                layers=[(base,F),(wall,F),(adjacent,sideF)]
                if shared:layers=[(np.vstack([base,adjacent]),np.vstack([F,sideF+4])),(wall,F)]
                def snapshot(*args,**kw):
                    X=base+np.asarray(self.owner.matrix_world.translation)*1000.
                    rows={'A':dict(X=X,T=F[:,::-1] if flip else F,owner='placed',ob=self.owner)}
                    for i,(x,f) in enumerate(layers):rows[str(i)]=dict(X=x,T=f,owner='result',ob=None)
                    return rows,None,None
                with patch.object(self,'snapshot',side_effect=snapshot):
                    self.run_pair('A')
                    self.assertAlmostEqual(self.owner.matrix_world.translation.z*1000.,43.,places=5)
                    before=self.owner.matrix_world.copy()
                    rows,already=self.run_pair('A')
                    self.assertFalse(rows);self.assertIn('A',already)
                    self.assertEqual(self.owner.matrix_world,before)

    def test_adjacent_sheet_winding_does_not_choose_front(self):
        self.assert_adjacent_does_not_choose_front(False)

    def test_nonoverlapping_faces_in_same_mesh_do_not_choose_front(self):
        self.assert_adjacent_does_not_choose_front(True)

    def test_destination_fallback_does_not_depend_on_display_language(self):
        from ac9_cloth_sim import messages as MSG
        with patch.object(MSG,'render',return_value='移動先の交差'):
            self.assert_pair('A')

    def test_refused_endpoint_does_not_write_the_owner(self):
        validate=O.validate_motion
        def refuse(Y,T,W,*args,**kw):
            if float(W[:,2].min())>30.:raise ValueError('injected destination refusal')
            return validate(Y,T,W,*args,**kw)
        before=self.owner.matrix_world.copy()
        with patch.object(O,'validate_motion',side_effect=refuse):
            with self.assertRaisesRegex(ValueError,'injected destination refusal'):self.run_pair('A')
        self.assertEqual(self.owner.matrix_world,before)
