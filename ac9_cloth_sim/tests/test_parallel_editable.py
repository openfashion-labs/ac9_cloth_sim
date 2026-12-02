# SPDX-License-Identifier: GPL-3.0-or-later
"""Offset drafting vertices retain source span identity without altering the offset."""
import copy
import unittest
import numpy as np
from ac9_cloth_sim.core import draft as D, spec as S, iline as IL


def fixture():
    sp = S.new_spec('Parallel vertices')
    D.add_polygon(sp, [[0,0],[400,0],[400,400],[0,400]], name='A')
    assert not D.problems(sp, ['A'])
    return sp, D.piece(sp, 'A')


def source(sp, pc):
    lid = D.add_internal(sp, 'A', [[40,150],[130,150],[220,220],[310,220],[360,150]], mirror=False, authored=True)
    it = D.internal(pc, lid)
    N,C,_,_ = IL.shape(it)
    C[1] = np.array([[155,150],[195,220]])
    IL.set_shape(it,N,C)
    assert not D.internal_problems(sp,'A')
    return lid


class ParallelEditable(unittest.TestCase):
    def test_curve_vertices_and_exact_shape_no_extend(self):
        sp,pc=fixture(); lid=source(sp,pc); before=copy.deepcopy(pc)
        for side in (1,-1):
            for dist in (2,5,8):
                old=D.offset_internal(pc,lid,dist,side,False)
                g=D.offset_internal(pc,lid,dist,side,False,editable=True)
                self.assertTrue(IL.editable(g));self.assertGreaterEqual(len(IL.shape(g)[0]),5)
                self.assertTrue(any(c is not None for c in IL.shape(g)[1]))
                np.testing.assert_allclose(g['pts'],old,atol=1e-4)
        self.assertEqual(pc,before)

    def test_collinear_splits_survive_outline_and_internal(self):
        sp,pc=fixture()
        lid=D.add_internal(sp,'A',[[0,180],[100,180],[200,180],[400,180]],mirror=False,authored=True)
        g=D.offset_internal(pc,lid,10,extend=True,editable=True)
        self.assertEqual(len(IL.shape(g)[0]),4)
        np.testing.assert_allclose(IL.shape(g)[0][:,0],[0,100,200,400])
        D.split_edge(sp,'A','E1',0.25)
        ids=[e['id'] for e in pc['edges'][:2]]
        g=D.offset_line(pc,ids,10,editable=True)
        self.assertEqual(len(IL.shape(g)[0]),3)
        np.testing.assert_allclose(IL.shape(g)[0][1],[100,10])

    def test_extension_trim_and_duplicate_points(self):
        sp,pc=fixture()
        for P,expected in (([[-40,180],[0,180],[100,180],[450,180]],3),
                           ([[0,180],[0,180],[100,180],[400,180]],3),
                           ([[40,180],[100,180],[350,180]],5)):
            lid=D.add_internal(sp,'A',P,mirror=False,authored=True)
            g=D.offset_internal(pc,lid,10,editable=True)
            N,_,_,own=IL.shape(g)
            self.assertTrue(own);self.assertEqual(len(N),expected)
            self.assertTrue(np.all(np.linalg.norm(np.diff(N,axis=0),axis=1)>1e-6))
            self.assertAlmostEqual(N[0,0],0);self.assertAlmostEqual(N[-1,0],400)

    def test_point_edit_curve_handle_and_second_generation(self):
        sp,pc=fixture(); lid=source(sp,pc)
        g=D.offset_internal(pc,lid,10,extend=False,editable=True)
        out=D.add_offset_internal(sp,'A',g); it=D.internal(pc,out)
        g2=D.offset_internal(pc,out,2,extend=False,editable=True)
        self.assertGreaterEqual(len(IL.shape(g2)[0]),len(IL.shape(it)[0]))
        self.assertTrue(any(c is not None for c in IL.shape(g2)[1]))
        original=copy.deepcopy(D.internal(pc,lid)); raw=IL.span_points(it)
        IL.move_node(sp,'A',out,1,[0,7])
        np.testing.assert_allclose(IL.shape(it)[0][1],IL.shape(g)[0][1]+[0,7],atol=1e-4)
        np.testing.assert_allclose(IL.span_points(it)[-1],raw[-1],atol=1e-4)
        other=IL.span_points(it)[-1].copy()
        C=IL.shape(it)[1];s=next(k for k,c in enumerate(C) if c is not None)
        IL.set_handle(sp,'A',out,s,0,C[s][0]+[0,4])
        np.testing.assert_allclose(IL.span_points(it)[-1],other,atol=1e-4)
        self.assertEqual(D.internal(pc,lid),original)
        loaded=S.loads(S.dumps(sp)); self.assertTrue(IL.shape(D.internal(D.piece(loaded,'A'),out))[3])

    def test_curved_outline_keeps_original_edge_boundaries(self):
        sp,pc=fixture()
        pc['edges'][0]['ctrl']=[[100,60],[300,60]];D.refresh_curve(pc['edges'][0])
        g=D.offset_line(pc,['E1'],10,editable=True)
        self.assertTrue(IL.shape(g)[3]);self.assertGreater(len(g['pts']),12)
        legacy=D.offset_line(pc,['E1'],10)
        self.assertLessEqual(float(D._dist_to_polyline(np.asarray(g['pts']),legacy).max()),1e-4)

    def test_mirror_created_editable_before_any_edit(self):
        for self_mirror in (False,True):
            sp,pc=fixture();lid=source(sp,pc)
            if self_mirror:
                pc['mirror_edit'] = True
            else:D.mirror_copy(sp,'A')
            g=D.offset_internal(pc,lid,10,extend=False,editable=True)
            out=D.add_offset_internal(sp,'A',g)
            peers=D.mirror_lines(sp,'A',out)
            self.assertTrue(peers)
            for name,ident,M in peers:
                target=D.internal(D.piece(sp,name),ident)
                self.assertTrue(IL.shape(target)[3]);self.assertEqual(len(IL.shape(target)[0]),len(IL.shape(g)[0]))
                np.testing.assert_allclose(target['pts'],M(g['pts']),atol=1e-4)

    def test_existing_near_mirror_is_not_overwritten(self):
        sp,pc=fixture();pc['mirror_edit']=True
        old=D.add_internal(sp,'A',[[300.2,20],[300.2,200],[300.2,380]],mirror=False,authored=True)
        original=copy.deepcopy(D.internal(pc,old))
        g=D._offset_shape(np.array([[100.,20],[100,200],[100,380]]),[0,1,2])
        out=D.add_offset_internal(sp,'A',g)
        self.assertEqual(D.internal(pc,old),original)
        fresh=[it for it in pc['internals'] if it['id'] not in (old,out)]
        self.assertEqual(len(fresh),1);self.assertTrue(IL.shape(fresh[0])[3])
        np.testing.assert_allclose(IL.shape(fresh[0])[0][:,0],300)

    def test_self_symmetry_plus_twin_keeps_two_distinct_peers(self):
        from ac9_cloth_sim.core import internal_sync as IS
        for near_old in (None,300.2,300.0005):
            sp,pc=fixture()
            if near_old is not None:
                D.add_internal(sp,'A',[[near_old,20],[near_old,380]],mirror=False,authored=True)
            other=D.mirror_copy(sp,'A');pc['mirror_edit']=True
            before={(p['name'],it['id']):copy.deepcopy(it) for p in sp['pieces'] for it in p.get('internals',[])}
            g=D._offset_shape(np.array([[100.,20],[100,200],[100,380]]),[0,1,2])
            out=D.add_offset_internal(sp,'A',g)
            for (name,lid),original in before.items():self.assertEqual(D.internal(D.piece(sp,name),lid),original)
            fresh=[it for it in pc['internals'] if ('A',it['id']) not in before]
            self.assertEqual(len(fresh),2)
            for it in fresh:
                name,lid=IS.match(sp,'A',it['id']);target=D.internal(D.piece(sp,name),lid)
                self.assertTrue(IL.shape(target)[3]);self.assertEqual(len(IL.shape(target)[0]),3)
                np.testing.assert_allclose(target['pts'],D.mirror_fn(pc,D.piece(sp,name))(it['pts']),atol=1e-4)
            IL.move_node(sp,'A',out,1,[0,5])
            for (name,lid),original in before.items():self.assertEqual(D.internal(D.piece(sp,name),lid),original)
            for it in fresh:
                self.assertAlmostEqual(IL.shape(it)[0][1,1],205)
                name,lid=IS.match(sp,'A',it['id']);target=D.internal(D.piece(sp,name),lid)
                np.testing.assert_allclose(target['pts'],D.mirror_fn(pc,D.piece(sp,name))(it['pts']),atol=1e-4)
            keys=[row[:2] for row in D.mirror_lines(sp,'A',out)]
            self.assertEqual(len(keys),len(set(keys)))
            name,lid=IS.match(sp,'A',out)
            IL.move_node(sp,name,lid,1,[0,5])
            for (n,l),original in before.items():self.assertEqual(D.internal(D.piece(sp,n),l),original)
            for it in fresh:
                self.assertAlmostEqual(IL.shape(it)[0][1,1],210)
                n,l=IS.match(sp,'A',it['id']);target=D.internal(D.piece(sp,n),l)
                np.testing.assert_allclose(target['pts'],D.mirror_fn(pc,D.piece(sp,n))(it['pts']),atol=1e-4)
            sp2=S.loads(S.dumps(sp));pc2=D.piece(sp2,'A')
            self.assertEqual(D.self_mirror_line(pc2,out)[0],fresh[1]['id'])
            if near_old is not None:
                protected={('A',it['id']):copy.deepcopy(it) for it in fresh}
                for it in fresh:
                    peer=IS.match(sp,'A',it['id'])
                    protected[peer]=copy.deepcopy(D.internal(D.piece(sp,peer[0]),peer[1]))
                oldid=next(l for n,l in before if n=='A')
                IL.move_node(sp,'A',oldid,0,[1,0])
                for (n,l),original in protected.items():self.assertEqual(D.internal(D.piece(sp,n),l),original)

    def test_broken_saved_local_pair_does_not_pick_a_nearby_line(self):
        sp,pc=fixture();pc['mirror_edit']=True
        old=D.add_internal(sp,'A',[[300.0005,20],[300.0005,380]],mirror=False,authored=True)
        g=D._offset_shape(np.array([[100.,20],[100,200],[100,380]]),[0,1,2])
        out=D.add_offset_internal(sp,'A',g);it=D.internal(pc,out)
        peer=it[D.SELF_MIRROR_KEY]
        pc['internals']=[x for x in pc['internals'] if x['id']!=peer]
        self.assertEqual(D.self_mirror_line(pc,out),(None,0))


if __name__=='__main__':unittest.main()
