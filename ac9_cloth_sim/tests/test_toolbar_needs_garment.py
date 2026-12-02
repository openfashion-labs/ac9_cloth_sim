# SPDX-License-Identifier: GPL-3.0-or-later
"""The left toolbar shows no AC9 tool in a file without a garment, not even the measure tapes or 3D Placement (a file
that only has the add-on installed must look like Blender's own); the first garment turns them all on, a sidebar tool
button turns them on too, and the switch turned off takes them all away again.
Run: blender -b --factory-startup --python tests/test_toolbar_needs_garment.py -- <folder holding ac9_cloth_sim> <out.json>
"""
import sys, json, traceback, importlib
from pathlib import Path
ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(ARGS[1])
sys.path.insert(0, ARGS[0])
import bpy

A = importlib.import_module('ac9_cloth_sim')
A.register()
TB, ST = [importlib.import_module('ac9_cloth_sim.' + n) for n in ('toolbar', 'store')]
S, DR = [importlib.import_module('ac9_cloth_sim.core.' + n) for n in ('spec', 'draft')]
ctx = bpy.context
R = {'checks': {}, 'ok': False}
MEASURE_PLACE = set(TB.ALL_TOOL_IDS) - set(TB.PATTERN_TOOL_IDS)


def reg():
    return {c.bl_idname for c in TB._registered}


def check(name, fn):
    try:
        R['checks'][name] = {'ok': True, 'got': fn()}
    except Exception:
        R['checks'][name] = {'ok': False, 'error': traceback.format_exc()}


def view():
    area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
    return area, next(r for r in area.regions if r.type == 'WINDOW')


try:
    def no_garment_no_tools():
        TB.sync(ctx)
        got = reg()
        assert not got, got
        assert ctx.scene.ac9_cloth_sim.spec_text is None
        assert not ctx.scene.ac9_cloth_sim.pattern_tools
        assert len(MEASURE_PLACE) == 5, MEASURE_PLACE
        area, region = view()
        with ctx.temp_override(area=area, region=region):
            for tid in sorted(MEASURE_PLACE):          # not registered: Blender cannot pick them
                try:
                    r = sorted(bpy.ops.wm.tool_set_by_id(name=tid))
                except RuntimeError:
                    r = ['ERROR']
                assert TB.active_tool(ctx) != tid, tid
        return dict(registered=len(got))
    check('no_garment_no_tools', no_garment_no_tools)

    def sidebar_button_turns_them_on():
        # the Body panel's tape buttons go through use_tool: pressing one is asking for the tools
        area, region = view()
        with ctx.temp_override(area=area, region=region):
            r = sorted(bpy.ops.ac9_cloth_sim.use_tool(tool='ac9_cloth_sim.measure_tool'))
        assert r == ['FINISHED'], r
        assert ctx.scene.ac9_cloth_sim.pattern_tools
        got = reg()
        assert MEASURE_PLACE <= got, got
        assert TB.active_tool(ctx) == 'ac9_cloth_sim.measure_tool', TB.active_tool(ctx)
        return dict(registered=len(got))
    check('sidebar_button_turns_them_on', sidebar_button_turns_them_on)

    def switch_off_takes_all():
        ctx.scene.ac9_cloth_sim.pattern_tools = False
        got = reg()
        assert not got, got
        assert TB.active_tool(ctx) not in TB.ALL_TOOL_IDS, TB.active_tool(ctx)
        return dict(registered=len(got), active=TB.active_tool(ctx))
    check('switch_off_takes_all', switch_off_takes_all)

    def first_garment_turns_them_on():
        ctx.scene.ac9_cloth_sim.pattern_tools_set = False      # a fresh file's state: not decided yet
        sp = S.new_spec('ToolbarGate')
        DR.add_polygon(sp, [[100, 100], [300, 100], [300, 500], [100, 500]], name='P')
        ST.new_text(ctx, sp['name']).write(S.dumps(sp))
        ST.invalidate()
        TB.sync(ctx)
        got = reg()
        assert ctx.scene.ac9_cloth_sim.pattern_tools
        assert MEASURE_PLACE <= got and 'ac9_cloth_sim.edit_pattern_tool' in got, got
        return dict(registered=len(got))
    check('first_garment_turns_them_on', first_garment_turns_them_on)

    R['ok'] = all(c['ok'] for c in R['checks'].values())
except Exception:
    R['error'] = traceback.format_exc()
OUT.write_text(json.dumps(R, indent=1, ensure_ascii=False), encoding='utf-8')
