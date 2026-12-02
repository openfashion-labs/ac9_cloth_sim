"""Independent pattern and placement links preserve authored data and the remembered partner."""
import copy
import unittest
import numpy as np
from ac9_cloth_sim.core import spec as S, draft as D, internal_sync as IS


def fixture(mirrored=True):
    sp = S.new_spec('Pair links')
    D.add_polygon(sp, [[0,0],[100,0],[100,120],[0,120]], name='A')
    if mirrored:
        b = D.mirror_copy(sp, 'A')
    else:
        b = D.add_polygon(sp, [[300,0],[400,0],[400,120],[300,120]], name='B')
        sp['pairs'] = [['A', b]]
    assert not D.problems(sp, ['A', b]) and not S.check(sp)
    return sp, b


class PairLinks(unittest.TestCase):
    def test_four_link_states_and_roundtrip(self):
        for route in (False, True):
            for placement in (False, True):
                for shape in (False, True):
                    with self.subTest(route=route, placement=placement, shape=shape):
                        sp,b = fixture(route)
                        if shape:
                            D.restore_pair(sp, 'A', b)
                        else:
                            D.unlink_pattern_pair(sp, 'A', b)
                        for p in sp['pieces']:
                            p['placement_unlinked'] = not placement
                        saved = S.loads(S.dumps(sp))
                        self.assertEqual(S.pair_relations(saved), [('A',b)])
                        self.assertEqual(bool(S.twins(saved)), shape)
                        self.assertEqual(bool(S.placement_pairs(saved)), placement)

    def test_shape_unlink_keeps_bom_geometry_settings_and_placement(self):
        sp,b = fixture()
        for p in sp['pieces']:
            p['bom'] = {'family':'ImportedFamily','idx':7}
            p['fabric'] = 'OwnFabric'
        sp['placement'] = {'A':{'guide':S.FLAT,'anchor':[50,60]}}
        before = copy.deepcopy(sp)
        D.unlink_pattern_pair(sp, 'A', b)
        for old,new in zip(before['pieces'],sp['pieces']):
            self.assertEqual({k:v for k,v in new.items() if k!='pattern_unlinked'},old)
        self.assertEqual(sp['placement'],before['placement'])
        other_before = copy.deepcopy(D.piece(sp,b)['edges'])
        D.move_edge(sp,'A','E1',[0,10])
        self.assertEqual(D.piece(sp,b)['edges'],other_before)
        D.restore_pair(sp, 'A', b)
        self.assertIsNotNone(D.twin_corner_map(sp,'A')[1])
        self.assertEqual([p['bom'] for p in sp['pieces']],[p['bom'] for p in before['pieces']])

    def test_full_unpair_does_not_rediscover_family_and_allows_new_copy(self):
        sp,b = fixture()
        old = copy.deepcopy(sp['pieces'])
        D.unlink_pattern_pair(sp,'A',b,forget=True)
        self.assertEqual(S.pair_relations(sp,any_state=True),[])
        self.assertEqual(S.twins(sp),[])
        for a,n in zip(old,sp['pieces']):
            self.assertEqual(a['edges'],n['edges'])
        self.assertFalse(D.has_partner(sp,'A'))
        new = D.mirror_copy(sp,'A')
        self.assertEqual(S.twins(sp),[('A',new)])
        self.assertNotIn(b, S.twins(sp)[0])

    def test_pose_is_mirrored_for_both_creation_routes(self):
        for route in (False,True):
            sp,b=fixture(route)
            sp['placement']={'A':{'guide':S.FLAT,'anchor':[50,60],
                'flat':{'o':[200,0,200],'R':np.eye(3).tolist()},
                'pose':{'loc':[10,20,30],'rot':[10,20,30]}}}
            pl,_=S.mirror_twins(sp,sources={'A'})
            self.assertEqual(pl[b]['pose'],S.mirror_pose(sp['placement']['A']['pose']))

    def test_repair_with_new_partner_keeps_original_bom(self):
        sp,b=fixture()
        D.piece(sp,'A')['bom']={'family':'Original','idx':1}
        D.unlink_pattern_pair(sp,'A',b,forget=True)
        c=D.add_polygon(sp,[[500,0],[600,0],[600,120],[500,120]],name='C')
        sp['pairs']=[['A',c]]
        D.restore_pair(sp,'A',c)
        self.assertEqual(S.twins(sp),[('A',c)])
        self.assertEqual(D.piece(sp,'A')['bom'],{'family':'Original','idx':1})
        self.assertNotIn(b,S.twins(sp)[0])

    def test_reassigned_saved_pair_relinks_without_detached_marker(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                sp,b=fixture()
                c=D.add_polygon(sp,[[500,0],[600,0],[600,120],[500,120]],name='C')
                d=D.mirror_copy(sp,c)
                D.unlink_pattern_pair(sp,'A',b,forget=True)
                D.unlink_pattern_pair(sp,c,d,forget=True)
                sp['pairs']=[['A',c]]
                # Pair clears the detached marker. Reproduce already saved data.
                for name in ('A',c):D.piece(sp,name).pop('pair_detached',None)
                sp=S.loads(S.dumps(sp))
                self.assertEqual(S.check(sp)+D.problems(sp,[p['name'] for p in sp['pieces']]),[])
                previous={n:copy.deepcopy(D.piece(sp,n)) for n in (b,d)}
                bom=[copy.deepcopy(p.get('bom')) for p in sp['pieces']]
                source,target=(c,'A') if reverse else ('A',c)
                D.restore_pair(sp,source,target)
                self.assertEqual({frozenset(p) for p in S.twins(sp)},{frozenset(('A',c))})
                for n in (b,d):self.assertEqual(D.piece(sp,n),previous[n])
                self.assertEqual([p.get('bom') for p in sp['pieces']],bom)
                old=copy.deepcopy(D.piece(sp,target)['edges'])
                D.move_edge(sp,source,'E1',[0,10])
                self.assertNotEqual(D.piece(sp,target)['edges'],old)

    def test_actual_third_partner_refuses_without_mutation(self):
        sp,b=fixture()
        c=D.add_polygon(sp,[[500,0],[600,0],[600,120],[500,120]],name='C')
        sp['pairs']=[['A',c]]
        before=S.dumps(sp)
        with self.assertRaisesRegex(ValueError,'another pattern family'):D.restore_pair(sp,'A',c)
        self.assertEqual(S.dumps(sp),before)

    def test_orphan_internal_id_stays_editable_after_relink(self):
        sp,b=fixture()
        lid=D.add_internal(sp,'A',[[20,30],[30,50]],authored=True)
        D.unlink_pattern_pair(sp,'A',b)
        D.piece(sp,b)['internals']=[]
        D.restore_pair(sp,'A',b)
        self.assertNotIn(IS.KEY,D.internal(D.piece(sp,'A'),lid))
        self.assertIsNone(IS.match(sp,'A',lid))
        D.move_internal(sp,'A',lid,'BOTH',[1,0])

    def test_partner_survives_off_state_and_global_symmetry_off(self):
        sp,b=fixture()
        D.unlink_pattern_pair(sp,'A',b)
        D.piece(sp,b)['enabled']=False
        sp['symmetry']='off'
        self.assertEqual(S.pair_relations(sp,any_state=True),[('A',b)])
        self.assertEqual(S.placement_pairs(sp),[])

    def test_manual_pair_cannot_gain_a_second_mirror_partner(self):
        sp,b=fixture(False)
        before=S.dumps(sp)
        self.assertEqual(D.mirror_group(sp,['A']),({},['A']))
        with self.assertRaises(ValueError):D.mirror_copy(sp,'A')
        self.assertEqual(S.dumps(sp),before)

    def test_both_creation_routes_resolve_seams_the_same_after_unlink_and_unpair(self):
        from ac9_cloth_sim.core import seam_twin as SM
        for route in (True,False):
            sp,b=fixture(route)
            D.unlink_pattern_pair(sp,'A',b)
            self.assertEqual(SM._lr_counterpart(sp,'A'),('pair',b))
            D.unlink_pattern_pair(sp,'A',b,forget=True)
            self.assertEqual(SM._lr_counterpart(sp,'A'),(None,None))

    def test_global_pause_refuses_relink_without_changing_saved_state(self):
        sp,b=fixture()
        D.unlink_pattern_pair(sp,'A',b)
        sp['symmetry']='off'
        before=S.dumps(sp)
        with self.assertRaisesRegex(ValueError,'symmetry'):D.restore_pair(sp,'A',b)
        self.assertEqual(S.dumps(sp),before)


if __name__=='__main__':unittest.main()
