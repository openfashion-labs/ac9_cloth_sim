"""Internal-line menu commands retain their clicked owner across span selections."""
import copy, inspect, unittest
from types import SimpleNamespace
from unittest.mock import patch
import bpy
from ac9_cloth_sim import draft_tool as T, spread_ui as U
from ac9_cloth_sim.core import draft as D, spec as S

def fixture():
    sp=S.new_spec('Internal command targets')
    for offset,name in ((0,'A'),(500,'B')):
        D.add_polygon(sp,[[offset,0],[offset+400,0],[offset+400,400],[offset,400]],name=name)
        D.add_internal(sp,name,[[offset+125,y] for y in (0,100,200,300,400)],mirror=False,authored=True)
        D.add_internal(sp,name,[[offset+300,50],[offset+300,350]],mirror=False,authored=True)
    assert not D.problems(sp,['A','B'])
    return sp

COMMANDS={'ac9_cloth_sim.cut_line':U.AC9_OT_SimCutLine,'ac9_cloth_sim.spread':U.AC9_OT_SimSpread,
          'ac9_cloth_sim.parallel_line':T.AC9_OT_SimParallelLine}

class InternalLineCommands(unittest.TestCase):
    def test_authored_span_menu_has_all_whole_line_commands(self):
        sp=fixture()
        for hit in (('iline','A','I1',0),('iline','A','I1',3),('iline','A','I1')):
            rows=[r for r in T.menu_items(sp,hit,'EDIT_PATTERN') if r]
            for name in COMMANDS:
                row=next(r for r in rows if r[1]==name)
                self.assertEqual(row[3],dict(piece='A',line='I1',menu_target=True,_invoke=True))
            self.assertTrue(any(r[2]=='SPLIT' for r in rows))
            self.assertTrue(any(r[2]=='CURVE' for r in rows))

    def test_multiple_span_selections_keep_clicked_line_on_invoke(self):
        sp=fixture()
        selections=[[('A','I1',0)],[('A','I1',0),('A','I1',1)],[('A','I1',0),('A','I1',2)],
                    [('A','I1',i) for i in range(4)],[('A','I1',0),('A','I2',0)],[('A','I1',0),('B','I1',0)]]
        for selection in selections:
            with self.subTest(selection=selection),patch.object(T,'_companion_scope'),patch('ac9_cloth_sim.tool_tab.publish'):
                for i,(piece,line,span) in enumerate(selection):T.select_span(bpy.context,sp,piece,line,span,extend=bool(i))
                before=list(T._span_sel)
                for piece,line in (selection[0][:2],selection[-1][:2],('B','I2')):
                    rows=T.menu_items(sp,('iline',piece,line,0),'EDIT_PATTERN')
                    for row in (r for r in rows if r and r[1] in COMMANDS):
                        chosen=[];reports=[]
                        op=SimpleNamespace(piece=row[3]['piece'],line=row[3]['line'],menu_target=True,edges='E1',
                                           report=lambda *a:reports.append(a),execute=lambda ctx:chosen.append((piece,line)) or {'FINISHED'})
                        def opened(operator,context):chosen.append((operator.piece,operator.line));return {'FINISHED'}
                        with patch.object(T.AC9_OT_SimPatternDrag,'poll',return_value=True),patch.object(T.store,'get',return_value=(sp,{})),patch.object(T,'pick',side_effect=AssertionError('must not re-hit')),patch.object(T,'parameter_open',side_effect=opened):
                            self.assertEqual(inspect.unwrap(COMMANDS[row[1]].invoke)(op,bpy.context,SimpleNamespace()),{'FINISHED'},(row[1],piece,line,reports))
                        self.assertEqual(chosen,[(piece,line)]);self.assertEqual(T._span_sel,before)

    def test_missing_menu_target_refuses_without_fallback(self):
        sp=fixture();before=copy.deepcopy(sp)
        for cls in COMMANDS.values():
            reports=[];op=SimpleNamespace(piece='A',line='missing',menu_target=True,edges='',report=lambda *a:reports.append(a))
            with patch.object(T.AC9_OT_SimPatternDrag,'poll',return_value=True),patch.object(T.store,'get',return_value=(sp,{})),patch.object(T,'pick',side_effect=AssertionError('must not fall back')),patch.object(T,'parameter_open',side_effect=AssertionError('must refuse')):
                self.assertEqual(inspect.unwrap(cls.invoke)(op,bpy.context,SimpleNamespace()),{'CANCELLED'})
            self.assertTrue(reports);self.assertEqual(sp,before)

    def test_cut_discards_missing_spans_but_keeps_other_piece_selection(self):
        from ac9_cloth_sim.core import cut as C
        sp=fixture()
        with patch.object(T,'_companion_scope'),patch('ac9_cloth_sim.tool_tab.publish'):
            for i,(nm,lid,j) in enumerate([('A','I1',0),('A','I1',2),('B','I1',0)]):
                T.select_span(bpy.context,sp,nm,lid,j,extend=bool(i))
        C.cut(sp,'A','I1',twins=False)
        # A saved stale selection must also be safe before its next commit.
        self.assertTrue(all(row[1]=='B' for row in T.picked_lines(sp) if row[0]=='ipoint'))
        T.prune_span_selection(sp)
        self.assertEqual(T._span_sel,[('B','I1',0)])

    def test_removed_vertex_selection_is_safe_for_draw_and_undo(self):
        from ac9_cloth_sim.core import cut as C
        sp=fixture();old=copy.deepcopy(sp)
        with patch.object(T,'_psel',[('A','I1',1),('B','I1',1)]),patch.object(T,'_span_sel',[('A','I1',0),('B','I1',0)]):
            C.cut(sp,'A','I1',twins=False)
            self.assertEqual(T.valid_point_selection(sp),[('B','I1',1)])
            self.assertEqual(T.valid_span_selection(sp),[('B','I1',0)])
            # Read paths must not discard valid references of a different undo snapshot.
            self.assertEqual(len(T.valid_point_selection(old)),2)
            self.assertEqual(len(T.valid_span_selection(old)),2)
            with patch.object(T.store,'get',return_value=(sp,{})),patch.object(T.VV,'pattern_names',return_value={'A','B'}),patch.object(T.PV,'layout_matrix',return_value=__import__('numpy').eye(4)),patch.object(T,'shown_handles',return_value=[]):
                T._draw_shown_handles(SimpleNamespace())
            T.prune_span_selection(sp)
            self.assertEqual(T._psel,[('B','I1',1)])

    def test_pair_restore_rows_keep_both_explicit_directions(self):
        sp=fixture()
        sp['pairs']=[['A','B']]
        for tool in ('EDIT_PATTERN','TRANSFORM_PATTERN'):
            rows=[r for r in T.menu_items(sp,('piece','A'),tool)
                  if r and r[1]=='ac9_cloth_sim.restore_pair']
            self.assertEqual([(r[3]['source'],r[3]['other']) for r in rows],[('A','B'),('B','A')])
            self.assertTrue(all(r[3]['_invoke'] for r in rows))

    def test_whole_tool_and_endpoints_do_not_offer_invalid_commands(self):
        sp=fixture()
        rows=T.menu_items(sp,('iline','A','I1'),'TRANSFORM_PATTERN')
        self.assertFalse(any(r and r[1] in COMMANDS for r in rows))
        rows=T.menu_items(sp,('iend','A','I1','start'),'EDIT_PATTERN')
        self.assertFalse(any(r and r[2]=='REMOVE' for r in rows))
        D.add_internal(sp,'A',[[20,20],[60,20],[60,60],[20,20]],closed=True,mirror=False,authored=True)
        rows=T.menu_items(sp,('iline','A','I3',0),'EDIT_PATTERN')
        self.assertFalse(any(r and r[1] in COMMANDS for r in rows))



class ToolTabMatchesMenu(unittest.TestCase):
    """The Tool tab's Actions of an internal line and an edge are their right-click rows (user 2026-11-29: Parallel Line
    was missing, and an internal line had no Add Point / Curve where an edge had)."""

    def _rows(self, sp, hits):
        with patch.object(T, '_span_sel', []), patch.object(T, 'selected_edges', return_value=[]):
            return [r for r in T.panel_rows(sp, hits, can_run=lambda op: True) if r]

    def _run(self, sp, row):
        import json
        from ac9_cloth_sim.core import iline as IL
        out = {}
        op = SimpleNamespace(action=row[2], target=row[3]['target'], report=lambda *a: None)
        with patch.object(T.store, 'get', return_value=(sp, {})), \
                patch.object(T, 'commit', side_effect=lambda c, s, ch, old_spec=None: out.update(spec=s)), \
                patch.object(T, 'mouse_mm', side_effect=AssertionError('must not read the cursor')):
            self.assertEqual(inspect.unwrap(T.AC9_OT_SimPatternEdit.invoke)(op, bpy.context, SimpleNamespace()),
                             {'FINISHED'})
        return out['spec'], json.loads(row[3]['target'])

    def test_internal_line_has_the_menu_rows(self):
        from ac9_cloth_sim.core import iline as IL
        sp = fixture()
        labels = [r[0] for r in self._rows(sp, [('iline', 'A', 'I1')])]
        for want in ("Cut Along Line", "Slash and Spread", "Parallel Line", "Add Point at Middle", "Curve"):
            self.assertIn(want, labels)
        # one span: a point at its middle, and Curve bends that span
        rows = self._rows(sp, [('iline', 'A', 'I2')])
        split = next(r for r in rows if r[2] == 'SPLIT')
        new, t = self._run(sp, split)
        self.assertEqual(len(IL.shape(D.internal(D.piece(new, 'A'), 'I2'))[0]), 3)
        self.assertAlmostEqual(t[4], 200.0, places=3)
        curve = next(r for r in rows if r[2] == 'CURVE')
        new, t = self._run(sp, curve)
        self.assertEqual(t[5], 0)
        self.assertIsNotNone(IL.shape(D.internal(D.piece(new, 'A'), 'I2'))[1][0])
        # several spans and none picked: Curve bends them all, a second time straightens them all
        curve = next(r for r in self._rows(sp, [('iline', 'A', 'I1')]) if r[2] == 'CURVE')
        new, t = self._run(sp, curve)
        self.assertEqual(t[5], -1)
        C = IL.shape(D.internal(D.piece(new, 'A'), 'I1'))[1]
        self.assertTrue(C and all(c is not None for c in C))
        again, _ = self._run(new, next(r for r in self._rows(new, [('iline', 'A', 'I1')]) if r[2] == 'CURVE'))
        self.assertTrue(all(c is None for c in IL.shape(D.internal(D.piece(again, 'A'), 'I1'))[1]))

    def test_edge_has_parallel_line_and_dart(self):
        sp = fixture()
        eid = D.piece(sp, 'A')['edges'][0]['id']
        rows = self._rows(sp, [('edge', 'A', eid)])
        par = next(r for r in rows if r[1] == 'ac9_cloth_sim.parallel_line')
        self.assertEqual((par[3]['piece'], par[3]['edges'], par[3]['line'], par[3]['menu_target']), ('A', eid, '', True))
        dart = next(r for r in rows if r[1] == 'ac9_cloth_sim.add_dart')
        self.assertEqual((dart[0], dart[3]['edge'], dart[3]['t']), ("Add Dart at Middle", eid, 0.5))
        opened = []
        op = SimpleNamespace(piece='A', line='', edges=eid, menu_target=True, report=lambda *a: None)
        with patch.object(T.store, 'get', return_value=(sp, {})), \
                patch.object(T, 'pick', side_effect=AssertionError('must not read the cursor')), \
                patch.object(T, 'parameter_open', side_effect=lambda o, c: opened.append((o.piece, o.edges, o.line)) or {'FINISHED'}):
            inspect.unwrap(T.AC9_OT_SimParallelLine.invoke)(op, bpy.context, SimpleNamespace())
        self.assertEqual(opened, [('A', eid, '')])

    def test_seam_rows_grouped(self):
        rows = T._MENU_ITEMS['seam']
        groups, cur = [], []
        for r in rows + [None]:
            if r is None:
                groups.append([x[0] for x in cur]); cur = []
            else:
                cur.append(r)
        self.assertEqual(groups[0], ["Reverse Direction"])
        self.assertEqual(groups[1], ["Match Length A", "Match Length B"])
        self.assertEqual(groups[-1], ["Turn Off", "Delete"])


if __name__ == '__main__':
    unittest.main()
