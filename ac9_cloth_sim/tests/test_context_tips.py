# SPDX-License-Identifier: GPL-3.0-or-later
"""Every right-click row says what it does (docs/design/DESIGN_ui_rules_2026-12-17.md §1): a tooltip of its own, in
Japanese, and not the one of another row of the same menu (user 2026-12-24: every row showed "Run a menu item on what
was under the cursor").

Run: blender -b --factory-startup --python tests/test_context_tips.py -- <parent of ac9_cloth_sim> [out.json]
"""
import collections,io,json,re,sys,types,unittest
from pathlib import Path
ARGS=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,ARGS[0] if ARGS else str(ROOT.parent));sys.path.insert(0,str(ROOT/'tests'))
import bpy
import ac9_cloth_sim
from ac9_cloth_sim import draft_tool as T
import menu_rows as M


class ContextTips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ac9_cloth_sim.register()
        v=bpy.context.preferences.view
        cls.was=(v.language,v.use_translate_interface,v.use_translate_tooltips)
        v.language='ja_JP';v.use_translate_interface=v.use_translate_tooltips=True
        cls.rows=M.all_rows()

    @classmethod
    def tearDownClass(cls):
        v=bpy.context.preferences.view
        v.language,v.use_translate_interface,v.use_translate_tooltips=cls.was
        ac9_cloth_sim.unregister()

    def test_every_row_has_its_own_japanese_tooltip(self):
        bare,english,menus=[],[],collections.defaultdict(lambda:collections.defaultdict(set))
        for row in self.rows:
            kind,tool,hit,label,op,props=row
            text=M.tip_of(bpy.context,row)
            if not text.strip():bare.append((kind,label,op))
            elif not re.search('[\u3040-\u30ff\u4e00-\u9fff]',text):english.append((kind,label,text))
            menus[(kind,tool)][text].add(label)
        self.assertGreater(len(self.rows),60)
        self.assertEqual(sorted(set(bare)),[])
        self.assertEqual(sorted(set(english)),[])
        same=sorted({(k[0],tuple(sorted(v))) for k,t in menus.items() for v in t.values() if len(v)>1})
        self.assertEqual(same,[])

    def test_every_menu_of_the_addon_is_in_the_table(self):
        mine={c.__name__ for c in bpy.types.Menu.__subclasses__() if c.__module__.split('.')[0]=='ac9_cloth_sim'}
        self.assertEqual(mine,M.MENUS,'a right-click menu: add its rows to menu_rows.all_rows() and its name to MENUS')

    def test_the_buttons_tooltip_is_the_rows(self):
        """context_do, the operator the menu draws, gives the row's text and not its own."""
        own=T.tip(T.AC9_OT_SimContextDo.__doc__)
        for op,action,part in (('ac9_cloth_sim.mirror_copy','',None),('ac9_cloth_sim.match_length','side=b','B 側'),
                               ('transform.rotate','',None)):
            got=T.AC9_OT_SimContextDo.description(bpy.context,types.SimpleNamespace(op=op,action=action))
            self.assertNotEqual(got,own)
            self.assertEqual(got,T.operator_tip(bpy.context,op,T.action_kwargs(action)))
            if part:self.assertIn(part,got)

    def test_what_was_clicked_names_itself(self):
        def text(hit,action):
            return M.tip_of(bpy.context,(hit[0],'',hit,'','ac9_cloth_sim.pattern_edit',{'action':action}))
        self.assertIn('合印',text(('notch','P','N1'),'REMOVE'))
        self.assertIn('内部線',text(('iline','P','L1',0),'SPLIT'))
        self.assertIn('角',text(('corner','P',1),'REMOVE'))
        self.assertEqual(len({text((k,'P','X',0),'REMOVE') for k in ('corner','inode','iline','notch')}),4)


if __name__=='__main__':
    stream=io.StringIO();r=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ContextTips))
    if len(ARGS)>1:Path(ARGS[1]).write_text(json.dumps({'ok':r.wasSuccessful(),'tests':r.testsRun,'log':stream.getvalue()},indent=2,ensure_ascii=False),encoding='utf-8')
    sys.exit(0 if r.wasSuccessful() else 1)
