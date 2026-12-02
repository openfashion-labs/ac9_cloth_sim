# SPDX-License-Identifier: GPL-3.0-or-later
"""Parallel Beziers preserve ordered shape, tangent joins, and saved curve editing."""
import copy,unittest
import numpy as np
from ac9_cloth_sim.core import spec as S,draft as D,iline as IL,parallel_curve as O


def fixture():
    sp=S.new_spec('Parallel curves')
    D.add_polygon(sp,[[0,0],[500,0],[500,500],[0,500]],name='A')
    pc=D.piece(sp,'A')
    lid=D.add_internal(sp,'A',[[50,350],[150,350],[250,150],[450,150]],mirror=False,authored=True)
    it=D.internal(pc,lid);N,C,_,_=IL.shape(it);C[1]=np.array([[150,250],[250,250]])
    IL.set_shape(it,N,C)
    assert not D.problems(sp,['A']) and not D.internal_problems(sp,'A')
    return sp,pc,lid


class ParallelCurve(unittest.TestCase):
    def test_centerline_and_cross_axis_lines_still_extend_to_both_outline_ends(self):
        for P in ([[200,100],[200,300]],[[100,100],[300,300]]):
            sp=S.new_spec('Full line');D.add_polygon(sp,[[0,0],[400,0],[400,400],[0,400]],name='A')
            pc=D.piece(sp,'A');pc['mirror_edit']=True
            lid=D.add_internal(sp,'A',P,mirror=False,authored=True)
            for sign in (1,-1):
                g=D.offset_internal(pc,lid,10,sign,True,editable=True)
                ends=np.asarray(g['pts'])[[0,-1]]
                self.assertLess(D._dist_to_polyline(ends,np.array([[0,0],[400,0],[400,400],[0,400],[0,0]])).max(),.0002)

    def test_nearly_axis_parallel_offset_cannot_change_half_or_drop_axis_connection(self):
        sp=S.new_spec('Near axis');D.add_polygon(sp,[[0,0],[400,0],[400,400],[0,400]],name='A')
        pc=D.piece(sp,'A');pc['mirror_edit']=True
        for reverse in (False,True):
            P=[[190,100],[200,300]]
            lid=D.add_internal(sp,'A',P[::-1] if reverse else P,mirror=False,authored=True)
            for sign in (1,-1):
                with self.assertRaises(ValueError):D.offset_internal(pc,lid,10,sign,True,editable=True)

    def test_symmetric_half_line_stops_at_center_in_both_directions_and_rotations(self):
        for angle in (0,37,90):
            for reverse in (False,True):
                sp=S.new_spec('Half line');D.add_polygon(sp,[[0,0],[200,0],[200,200],[0,200]],name='A')
                pc=D.piece(sp,'A');pc['mirror_edit']=True
                P=[[100,80],[200,120]]
                if reverse:P=P[::-1]
                lid=D.add_internal(sp,'A',P,mirror=False,authored=True)
                if angle:D.transform_piece(sp,'A',deg=angle)
                c,u=D.self_axis(pc);normal=np.array([u[1],-u[0]])
                for sign in (1,-1):
                    g=D.offset_internal(pc,lid,10,sign,True,editable=True)
                    signed=(np.asarray(g['pts'])-c)@normal
                    self.assertGreaterEqual(signed.min(),-.0002)
                    self.assertLess(min(abs(signed[0]),abs(signed[-1])),.0002)

    def test_immediate_handles_both_sides_and_no_end_reverse(self):
        for sign in (1,-1):
            sp,pc,lid=fixture();old=copy.deepcopy(pc)
            for d in (5,10,15):
                g=D.offset_internal(pc,lid,d,sign,False,editable=True)
                N,C,_,own=IL.shape(g);self.assertTrue(own)
                curves=[k for k,c in enumerate(C) if c is not None];self.assertTrue(curves)
                for k in curves:
                    raw=IL.span_points(g)[k]
                    self.assertGreaterEqual(float((raw[1]-raw[0])@(C[k][0]-N[k])),-1e-7)
                    self.assertGreaterEqual(float((raw[-1]-raw[-2])@(N[k+1]-C[k][1])),-1e-7)
                clone=S.new_spec('Handle edit');clone['pieces']=[copy.deepcopy(pc)];p=clone['pieces'][0]
                ident=D.add_internal(clone,'A',g['pts'],mirror=False);D.internal(p,ident).update(g)
                IL.set_handle(clone,'A',ident,curves[0],0,C[curves[0]][0]+[.2,0])
            self.assertEqual(pc,old)

    def test_saved_curves_track_analytic_offset(self):
        sp,pc,lid=fixture();it=D.internal(pc,lid);N,C,_,_=IL.shape(it)
        for sign in (1,-1):
            source=O.Span([N[1],*C[1],N[2]],10*sign)
            for P,c in O._fit_target(source.at,source.tangent,0,1):
                saved=D.bezier_pts(P[0],*c,P[-1]);ref=source.at(np.linspace(0,1,5001))
                self.assertLess(D._dist_to_polyline(saved,ref).max(),O.STORE_TOL)
                h=O.Span([P[0],*c,P[-1]])
                self.assertTrue(np.isfinite(h.at([0,.5,1])).all())

    def test_grid_between_samples_cusp_is_rejected(self):
        u=256.5/512;e=.0001
        p0=np.array([100*u*u,-e*u]);c1=np.array([-200*u,e]);c2=np.array([100.,0.])
        p1=p0+c1/3;p2=c2/3+2*p1-p0;p3=3*p2-3*p1+p0
        with self.assertRaises(ValueError):O.Span([p0,p1,p2,p3],-.01).check()

    def test_collinear_raw_backtrack_is_not_erased(self):
        with self.assertRaises(ValueError):O._source([[0,0],[80,0],[45,0],[100,0]],None)

    def test_imported_raw_curve_is_checked_after_storage(self):
        sp,pc,_=fixture();theta=np.linspace(0,.5,241)
        P=np.column_stack([200+200*np.sin(theta),200+200*(1-np.cos(theta))])
        lid=D.add_internal(sp,'A',P,mirror=False)
        g=D.offset_internal(pc,lid,5,extend=False,editable=True)
        self.assertTrue(any(c is not None for c in IL.shape(g)[1]))
        ref=D._offset(pc,P,5,1,False)
        Q=np.asarray(g['pts'])
        self.assertLess(max(D._dist_to_polyline(Q,ref).max(),D._dist_to_polyline(ref,Q).max()),O.STORE_TOL)

    def test_raw_collinear_samples_do_not_reject_outer_join(self):
        sp,pc,_=fixture()
        a=O.build(pc,[([[50,350],[150,350]],None),([[150,350],[150,250]],None)],10,False)
        b=O.build(pc,[([[50,350],[100,350],[150,350]],None),([[150,350],[150,250]],None)],10,False)
        np.testing.assert_allclose(a['pts'],b['pts'],atol=1e-4)

    def test_boundary_trim_ends_have_small_residual(self):
        sp,pc,lid=fixture()
        for side in (1,-1):
            g=D.offset_internal(pc,lid,10,side,True,editable=True)
            ends=np.asarray(g['pts'])[[0,-1]]
            self.assertLess(D._dist_to_polyline(ends,np.array([[0,0],[500,0],[500,500],[0,500],[0,0]])).max(),.0002)
            saved=S.new_spec('Saved parallel');saved['test_geometry']=g
            self.assertEqual(S.loads(S.dumps(saved))['test_geometry'],g)

if __name__=='__main__':unittest.main()
