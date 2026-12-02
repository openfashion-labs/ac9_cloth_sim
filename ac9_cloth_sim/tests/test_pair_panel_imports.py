# SPDX-License-Identifier: GPL-3.0-or-later
"""The pair panel reads mirror-result code only for a displayed result that needs it.
Run: blender -b --factory-startup --python tests/test_pair_panel_imports.py -- <parent of ac9_cloth_sim>
"""
import sys,unittest,builtins
from pathlib import Path
from unittest.mock import patch
import bpy
ARGS=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
sys.path.insert(0,ARGS[0] if ARGS else str(Path(__file__).resolve().parents[2]))
import ac9_cloth_sim as A
from ac9_cloth_sim import tool_tab as T,dress as D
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
        self.assertEqual(bool(mirror_buttons),bool(expected and 'B' in have))
    def test_unpaired(self):self.check_case(False,(),0)
    def test_paired_without_result(self):self.check_case(True,(),0)
    def test_selected_piece_has_no_result(self):self.check_case(True,('B',),0)
    def test_both_result_pieces_keep_the_button(self):self.check_case(True,('A','B'),1)

if __name__=='__main__':unittest.main(argv=['test'],exit=True)
