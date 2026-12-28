# SPDX-License-Identifier: GPL-3.0-or-later
"""The pair panel reads mirror-result code only for a displayed result that needs it.
Run: blender -b --factory-startup --python tests/test_pair_panel_imports.py -- <parent of ac9_cloth_sim>
"""
import sys,types,unittest,builtins
from pathlib import Path
from unittest.mock import patch
import bpy
ARGS=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
sys.path.insert(0,ARGS[0] if ARGS else str(Path(__file__).resolve().parents[2]))
import ac9_cloth_sim as A
from ac9_cloth_sim import store,pattern_view as PV,tool_tab as T,dress as D
from ac9_cloth_sim.core import spec as S,draft as DR

def setUpModule():A.register()
def tearDownModule():A.unregister()

class Layout:
    def __init__(self,rows=None):self.rows=[] if rows is None else rows
    def __getattr__(self,key):
        def call(*args,**kwargs):
            self.rows.append((key,args,kwargs));return Layout(self.rows)
        return call

class Imports(unittest.TestCase):
    def check_case(self,paired,have,expected):
        sp=S.new_spec('PairPanelImports')
        for i,name in enumerate(['A','B']):DR.add_polygon(sp,[[i*120,0],[i*120+100,0],[i*120+100,100],[i*120,100]],name=name)
        sp['pairs']=[['A','B']] if paired else []
        self.assertEqual(S.check(sp),[])
        original=builtins.__import__;hits=[]
        def observe(module,globals=None,locals=None,fromlist=(),level=0):
            if module=='core' and 'mirror_result' in fromlist:hits.append('mirror_result')
            return original(module,globals,locals,fromlist,level)
        layout=Layout()
        with patch.object(D,'garment',return_value=object() if have else None),patch.object(D,'has_result',return_value=bool(have)),patch.object(D,'garment_pieces',return_value=list(have)),patch.object(D,'hidden_pieces',return_value=[]),patch('builtins.__import__',observe):
            T.draw_pair_box(layout,bpy.context,sp,'A')
        self.assertEqual(len(hits),expected)
        mirror_buttons=[r for r in layout.rows if r[0]=='operator' and r[1][0]=='ac9_cloth_sim.mirror_result']
        # Copy to Pair always there on a pair, grayed until both have a result (docs/design/DESIGN_ui_rules_2026-12-17.md)
        self.assertEqual(bool(mirror_buttons),paired)
    def test_unpaired(self):self.check_case(False,(),0)
    def marks(self,paired,opened=True,symmetry=None):
        """The 'pair' info marks AC9 Piece draws for piece A, its sections open or folded."""
        sp=S.new_spec('PairPanelMark')
        for i,name in enumerate(['A','B']):DR.add_polygon(sp,[[i*120,0],[i*120+100,0],[i*120+100,100],[i*120,100]],name=name)
        sp['pairs']=[['A','B']] if paired else []
        if symmetry:sp['symmetry']=symmetry
        if store.text(bpy.context) is None:store.new_text(bpy.context,sp['name'])
        store.text(bpy.context).clear();store.text(bpy.context).write(S.dumps(sp));store.invalidate()
        PV.rebuild(bpy.context,*store.get(bpy.context))
        out,panels=[],[]
        class Tracked:
            def __init__(self,parent=None):object.__setattr__(self,'parent',parent);object.__setattr__(self,'enabled',True)
            def __setattr__(self,k,v):object.__setattr__(self,k,v)
            def __getattr__(self,key):
                if key.startswith('__'):raise AttributeError(key)
                def call(*args,**kwargs):
                    if key=='panel':
                        panels.append(args[0]);return Tracked(self),Tracked(self) if opened else None
                    made=Tracked(self)
                    if key=='operator' and args and args[0]=='ac9_cloth_sim.row_info':out.append(made)
                    return made
                return call
        with patch.object(T,'attribute_selection',return_value=(('A',),'A')):
            T.AC9_PT_ToolPiece.draw(types.SimpleNamespace(layout=Tracked()),bpy.context)
        self.assertIn('ac9_cloth_sim_piece_pair2',panels)
        return [m for m in out if m.note=='pair']
    def test_info_mark_on_the_open_heading(self):
        # one mark for the grayed table, on the section's heading, not grayed itself (user 2026-12-22, 12-24)
        found=self.marks(False)
        self.assertEqual(len(found),1)
        m=found[0]
        while m is not None:
            self.assertTrue(m.enabled);m=m.parent
    def test_no_mark_folded_or_paired(self):
        self.assertEqual(self.marks(False,opened=False),[])
        for symmetry in (None,'off'):self.assertEqual(self.marks(True,symmetry=symmetry),[],symmetry)
    def test_paired_without_result(self):self.check_case(True,(),0)
    def test_selected_piece_has_no_result(self):self.check_case(True,('B',),0)
    def test_both_result_pieces_keep_the_button(self):self.check_case(True,('A','B'),1)

if __name__=='__main__':unittest.main(argv=['test'],exit=True)
