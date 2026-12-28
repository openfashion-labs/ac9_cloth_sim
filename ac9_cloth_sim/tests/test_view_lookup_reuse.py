"""A selection read scans pattern identity once, while preserving facts and visible fabric colors."""
import copy,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
import bpy
from ac9_cloth_sim import selection as SEL,pattern_view as PV,placed_view as PLV,piece_move as PM,store,garment_owner as GO,piece_look as PL
from ac9_cloth_sim.core import spec as S,draft as D,fabric as F

class Ob(dict):
    __eq__=object.__eq__
    __hash__=object.__hash__

class SelectionLookup(unittest.TestCase):
    def setUp(self):
        self.owner=object();self.other=object();self.spec={'name':'doc','pieces':[{'name':n} for n in ('P','Q','R')]}
        self.p=Ob({PV.PIECE_PROP:'P','ac9_pattern_spec':self.owner})
        self.q=Ob({PV.PIECE_PROP:'Q'})  # legacy ownerless representative remains accepted
        self.foreign=Ob({PV.PIECE_PROP:'R','ac9_pattern_spec':self.other})
        self.ctx=NS(view_layer=NS(objects=NS(active=self.q)))
        self.patches=[patch.object(store,'get',return_value=(self.spec,{})),patch.object(store,'text',return_value=self.owner)]
        for p in self.patches:p.start();self.addCleanup(p.stop)
    def test_one_identity_scan_keeps_order_active_and_owner_filter(self):
        duplicate=Ob({PV.PIECE_PROP:'P','ac9_pattern_spec':self.owner})
        selected=[self.q,self.foreign,duplicate,self.p]
        with patch.object(SEL,'objects',return_value=selected),patch.object(PV,'piece_objects',return_value={'P':self.p,'Q':self.q,'R':self.foreign}) as lookup:
            expected=[SEL._fact(ob,self.q) for ob in (self.q,self.p)]
            self.assertEqual(SEL.facts(self.ctx),expected);self.assertEqual(lookup.call_count,1)
    def test_empty_identity_map_is_reused_and_next_read_is_fresh(self):
        with patch.object(SEL,'objects',return_value=[self.p,self.q]),patch.object(PV,'piece_objects',side_effect=[{}, {'P':self.p,'Q':self.q}]) as lookup:
            self.assertEqual(SEL.facts(self.ctx),[])
            self.assertEqual(SEL.facts(self.ctx),[SEL._fact(self.p,self.q),SEL._fact(self.q,self.q)])
            self.assertEqual(lookup.call_count,2)
    def test_no_pattern_candidates_do_not_build_the_map(self):
        placed=Ob({PLV.PROP:'P',PV.PIECE_PROP:'P',PLV.GARMENT_PROP:'doc'})
        handle=Ob({SEL.HANDLE_NAMES:'Q','ac9_handle_garment':'doc','ac9_handle_spec':self.owner})
        self.ctx.view_layer.objects.active=handle
        with patch.object(SEL,'objects',return_value=[placed,handle]),patch.object(PV,'piece_objects') as lookup,patch.object(GO,'owns',return_value=True) as owned,patch.object(PM,'handles',return_value=[handle]):
            self.assertEqual(SEL.facts(self.ctx),[SEL._fact(placed,handle),SEL._fact(handle,handle)])
            lookup.assert_not_called();self.assertEqual(owned.call_count,1)
    def test_unowned_placed_and_handle_are_still_rejected(self):
        placed=Ob({PLV.PROP:'P',PLV.GARMENT_PROP:'other'})
        handle=Ob({SEL.HANDLE_NAMES:'Q','ac9_handle_garment':'other','ac9_handle_spec':self.other})
        with patch.object(SEL,'objects',return_value=[placed,handle]),patch.object(PV,'piece_objects') as lookup,patch.object(GO,'owns',return_value=False),patch.object(PM,'handles',return_value=[handle]):
            self.assertEqual(SEL.facts(self.ctx),[]);lookup.assert_not_called()
    def test_standalone_owns_still_gets_its_own_current_map(self):
        with patch.object(PV,'piece_objects',side_effect=[{'P':self.p},{}]) as lookup:
            self.assertTrue(SEL.owns(self.ctx,self.p));self.assertFalse(SEL.owns(self.ctx,self.p))
            self.assertEqual(lookup.call_count,2)
    def test_empty_selection_and_missing_document_do_not_scan(self):
        with patch.object(SEL,'objects',return_value=[]),patch.object(PV,'piece_objects') as lookup:
            self.assertEqual(SEL.facts(self.ctx),[]);lookup.assert_not_called()
        with patch.object(store,'get',return_value=(None,{})),patch.object(PV,'piece_objects') as lookup:
            self.assertEqual(SEL.facts(self.ctx),[]);lookup.assert_not_called()

class FabricLookup(unittest.TestCase):
    def setUp(self):
        self.ctx=NS(scene=NS(ac9_cloth_sim=NS(show_fabric_colors=True)))
        self.spec=S.new_spec('FabricRead')
        D.add_polygon(self.spec,[[0,0],[100,0],[100,100],[0,100]],name='P')
        self.twin=D.mirror_copy(self.spec,'P')
        self.spec['fabrics']=[{'id':'base'},{'id':'own'},{'id':'twin'}];self.spec['default_fabric_id']='base'
    def expected(self,sp):
        colors=PL.fabric_colors(sp);out={}
        if self.ctx.scene.ac9_cloth_sim.show_fabric_colors:
            for pc in sp['pieces']:
                f=F.resolved(sp,pc['name']);c=colors.get(f['id']) if f else None
                if c is not None:out[pc['name']]=(*c[:3],PL.FABRIC_ALPHA)
        out.update({p['name']:(.72,.28,.95,.48) for p in sp['pieces'] if p.get('strengthen')})
        return out
    def test_batch_colors_match_own_twin_default_and_missing_legacy_inputs(self):
        cases=[]
        for own,twin,default,symmetry,enabled,detached in [(None,None,'base','on',True,False),
                (None,'twin','base','on',True,False),('own','twin','base','on',True,False),
                ('missing','twin','base','on',True,False),(None,'twin','base','off',True,False),
                (None,'twin','base','on',False,False),(None,'twin','base','on',True,True),
                (None,None,'missing','on',True,False)]:
            sp=copy.deepcopy(self.spec);p,q=sp['pieces'];sp['symmetry']=symmetry
            if own:p['fabric_id']=own
            if twin:q['fabric_id']=twin
            sp['default_fabric_id']=default;q['enabled']=enabled;q['pair_detached']=detached
            cases.append(sp)
        old=copy.deepcopy(self.spec);old.pop('default_fabric_id');old['fabrics']=[];cases.append(old)
        for sp in cases:
            with self.subTest(spec=sp):
                before=copy.deepcopy(sp);expected=self.expected(sp)
                with patch.object(S,'twins',wraps=S.twins) as twins:
                    self.assertEqual(PL._fabric_fills(self.ctx,sp),expected);self.assertEqual(twins.call_count,1)
                self.assertEqual(sp,before)
    def test_strengthen_survives_both_switch_states_and_reads_do_not_persist(self):
        sp=self.spec;sp['pieces'][0]['strengthen']=True
        for enabled in (True,False,True):
            self.ctx.scene.ac9_cloth_sim.show_fabric_colors=enabled
            self.assertEqual(PL._fabric_fills(self.ctx,sp),self.expected(sp))
            sp['pieces'][1]['fabric_id']='twin' if enabled else 'own'
        self.ctx.scene.ac9_cloth_sim.show_fabric_colors=False
        with patch.object(S,'twins') as twins:
            self.assertEqual(PL._fabric_fills(self.ctx,sp),{'P':(.72,.28,.95,.48)});twins.assert_not_called()

if __name__=='__main__':unittest.main()
