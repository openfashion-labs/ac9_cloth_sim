"""Pair symmetry repairs preserve existing pieces and reject incompatible retained data."""
import copy
import unittest
from ac9_cloth_sim.core import draft as D, spec as S


def fixture(twin=False):
    sp = S.new_spec('Restore pair')
    D.add_polygon(sp, [[0,0],[100,0],[100,120],[0,120]], name='A')
    if twin:
        other = D.mirror_copy(sp, 'A')
    else:
        other = 'B'
        D.add_polygon(sp, [[300,0],[400,0],[400,120],[300,120]], name=other)
        sp['pairs'] = [['A', other]]
    assert not D.problems(sp, ['A', other])
    return sp, other


class PairRestore(unittest.TestCase):
    def test_both_directions_keep_piece_identity_and_independent_attributes(self):
        for twin in (False, True):
            for keep_other in (False, True):
                with self.subTest(twin=twin, keep_other=keep_other):
                    sp, other = fixture(twin)
                    source, target = (other, 'A') if keep_other else ('A', other)
                    pc = D.piece(sp, target)
                    x = D.corners_all(pc)[:,0].min()+30
                    pc.update(fabric='OwnFabric', internals=[{'id':'I1','pts':[[x,30],[x,70]]}])
                    old = copy.deepcopy(pc)
                    before_source = copy.deepcopy(D.piece(sp,source)['edges'])
                    D.restore_pair(sp, source, target)
                    now = D.piece(sp, target)
                    self.assertEqual(len(sp['pieces']), 2)
                    self.assertEqual(now['fabric'], old['fabric'])
                    self.assertEqual(now['internals'], old['internals'])
                    self.assertEqual({e['id'] for e in now['edges']}, {e['id'] for e in old['edges']})
                    self.assertEqual(D.piece(sp,source)['edges'],before_source)
                    self.assertIsNotNone(D.twin_corner_map(sp,source)[1])
                    self.assertEqual(D.problems(sp,[source,target]), [])

    def test_notches_use_target_edge_ids(self):
        sp, other = fixture()
        for i,e in enumerate(D.piece(sp,other)['edges']):e['id']='Target'+str(i)
        D.piece(sp,'A')['notches']=[{'id':'N1','edge':'E1','t':.25,'kind':'slit'}]
        D.restore_pair(sp,'A',other)
        notch = D.piece(sp,other)['notches'][0]
        self.assertIn(notch['edge'],{e['id'] for e in D.piece(sp,other)['edges']})
        self.assertEqual(notch['t'],.75)
        self.assertEqual(S.check(sp),[])

    def test_outside_internal_refuses_without_mutation(self):
        sp, other = fixture()
        D.piece(sp,other)['internals']=[{'id':'I1','pts':[[310,20],[490,80]]}]
        old = S.dumps(sp)
        with self.assertRaises(ValueError):D.restore_pair(sp,'A',other)
        self.assertEqual(S.dumps(sp),old)

    def test_unrelated_pair_refuses_without_mutation(self):
        sp, other = fixture()
        sp['pairs']=[]
        old=S.dumps(sp)
        with self.assertRaises(ValueError):D.restore_pair(sp,'A',other)
        self.assertEqual(S.dumps(sp),old)

    def test_retained_material_attachments_outside_are_atomic(self):
        sp, other=fixture()
        DR= D.piece(sp,'A')
        for edge in DR['edges']:
            edge['pts']=[[q[0]*.2,q[1]*.2] for q in edge['pts']]
        sp['buttons']=[{'id':'B1','piece':other,'pt':[310,10],
                        'hole':{'piece':other,'pt':[315,10]}}]
        sp['tacks']=[{'a':'A','pa':[10,10],'b':other,'pb':[310,10]}]
        before=S.dumps(sp)
        with self.assertRaises(ValueError):D.restore_pair(sp,'A',other)
        self.assertEqual(S.dumps(sp),before)

    def test_zipper_edge_topology_is_not_silently_reassigned(self):
        from ac9_cloth_sim.core import zippers
        sp,other=fixture()
        D.split_edge(sp,other,'E1',.5,twins=False)
        zippers.add(sp,other,'A',['E5'],['E1'])
        before=S.dumps(sp)
        with self.assertRaises(ValueError):D.restore_pair(sp,'A',other)
        self.assertEqual(S.dumps(sp),before)


if __name__ == '__main__':unittest.main()
