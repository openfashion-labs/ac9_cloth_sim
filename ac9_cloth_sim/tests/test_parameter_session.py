# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression inputs captured from Blender 5.2's overlapping native regions."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from message_fixture import load_messages, report_sink
MSG = load_messages()

TREE=ast.parse((Path(__file__).resolve().parents[1]/'draft_tool.py').read_text(encoding='utf-8'))


def function(name,env=None):
    ns={'MSG':MSG, **(env or {})}
    node=next(n for n in TREE.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'draft_tool.py','exec'),ns)
    return ns[name]


class ParameterSession(unittest.TestCase):
    def test_header_enter_is_field_input_even_when_the_canvas_extends_behind_it(self):
        # Actual regions in native_field_fixed.json: canvas reaches y=774,
        # but tool settings occupy y=722..748 and the main header y=748..774.
        regions=[NS(type=t,x=x,y=y,width=w,height=h) for t,x,y,w,h in
                 [('WINDOW',2,79,982,695),('TOOL_HEADER',2,722,982,26),
                  ('HEADER',2,748,982,26),('TOOLS',2,79,56,643),('UI',750,79,234,643)]]
        canvas=function('parameter_canvas');area=NS(regions=regions)
        self.assertTrue(canvas(area,600,350))
        for point in [(380,735),(380,760),(30,350),(800,350),(1200,350)]:
            self.assertFalse(canvas(area,*point),point)

    def test_non_viewport_invocation_without_a_pattern_view_is_rejected_before_allocating_any_resource(self):
        for kind in (None,'PROPERTIES','OUTLINER'):
            calls=[];state={'op':None};op=NS(report=report_sink(MSG,calls))
            ctx=NS(area=NS(type=kind) if kind else None,window=object(),space_data=NS(type=kind))
            def forbidden(*args,**kwargs):raise AssertionError('resource allocated for non-viewport')
            begin=function('parameter_open',dict(_parameter=state,rpt=lambda s:s,_pattern_area=lambda c:None,
                                                 _parameter_begin=forbidden))
            self.assertEqual(begin(op,ctx),{'CANCELLED'})
            self.assertEqual(calls,[({'WARNING'},'Open the pattern view first')]);self.assertEqual(state,{'op':None})

    def test_tool_tab_button_opens_over_the_pattern_view(self):
        # the Tool tab is in the Properties editor: its buttons open the input window over the pattern view
        from contextlib import contextmanager
        area=NS(type='VIEW_3D',spaces=NS(active=NS(type='VIEW_3D')));region=NS(type='WINDOW')
        seen={}
        ctx=NS(area=NS(type='PROPERTIES'),window=object())
        @contextmanager
        def override(**kw):
            old=dict(ctx.__dict__);ctx.__dict__.update(kw)
            try:yield
            finally:ctx.__dict__.clear();ctx.__dict__.update(old)
        ctx.temp_override=override
        def begin_(op,c):seen.update(area=c.area,region=c.region);return {'RUNNING_MODAL'}
        begin=function('parameter_open',dict(_parameter={'op':None},rpt=lambda s:s,
                                             _pattern_area=lambda c:(area,region),_parameter_begin=begin_))
        self.assertEqual(begin(NS(report=None),ctx),{'RUNNING_MODAL'})
        self.assertIs(seen['area'],area);self.assertIs(seen['region'],region)
        self.assertEqual(ctx.area.type,'PROPERTIES')

    def test_file_load_cleanup_does_not_dereference_the_removed_operator(self):
        class Removed:
            def __getattr__(self,key):raise ReferenceError('RNA was removed')
        op=Removed();timer=object();removed=[];cleared=[]
        space=NS(show_region_tool_header=True)
        state=dict(op=op,action='APPLY',timer=timer,space=space,show_header=False)
        close=function('_parameter_close',dict(_parameter=state,clear_ghost=lambda:cleared.append(True),_redraw_views=lambda:None))
        close(op,NS(window_manager=NS(event_timer_remove=removed.append)))
        self.assertTrue(space.show_region_tool_header)
        close(op,NS(window_manager=NS(event_timer_remove=removed.append)))
        self.assertEqual(removed,[timer]);self.assertEqual(cleared,[True])
        self.assertEqual(state,dict(op=None,action=None,timer=None,space=None,show_header=None,ui=None))


if __name__=='__main__':unittest.main()
