# SPDX-License-Identifier: GPL-3.0-or-later
"""The button tools (Edit Buttons, Add Buttons) on a synthetic pattern: two mirrored pieces and a narrow band.
Run: blender -b --factory-startup --python tests/test_buttons_tool.py -- <folder holding ac9_cloth_sim> <out.json>
The modal operators are driven with fake events (no window input); the view maps region pixels 1:1 to layout mm.
"""
import sys, json, time, traceback, importlib
from pathlib import Path
ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT = Path(ARGS[1])
sys.path.insert(0, ARGS[0])
import bpy
import numpy as np
from mathutils import Matrix

A = importlib.import_module('ac9_cloth_sim')
A.register()
bpy.context.preferences.edit.use_global_undo = True
D = importlib.import_module('ac9_cloth_sim.dress')
_EXP = {'on': True}                       # the garment buttons are an Experimental Feature (user 2026-11-29)
D.experimental = lambda context=None: _EXP['on']
BTL, BU, TB, ST, PV = [importlib.import_module('ac9_cloth_sim.' + n) for n in
                       ('button_tool', 'button_ui', 'toolbar', 'store', 'pattern_view')]
S, DR, BT = [importlib.import_module('ac9_cloth_sim.core.' + n) for n in ('spec', 'draft', 'buttons')]
ctx = bpy.context
R = {'checks': {}, 'ok': False}


class RV:
    is_perspective = False
    view_perspective = 'ORTHO'
    view_matrix = Matrix.Identity(4)
    perspective_matrix = Matrix(((2 / 1.2, 0, 0, -1), (0, 2, 0, -1), (0, 0, -1, 0), (0, 0, 0, 1)))


class View:
    region = type('Region', (), dict(width=1200, height=1000, type='WINDOW', x=0, y=0))()
    region_data = RV()
    space_data = None

    def __getattr__(self, key):
        return getattr(bpy.context, key)


V = View()


class Ev:
    def __init__(self, t, v, x, y, shift=False, ctrl=False):
        self.type, self.value = t, v
        self.mouse_region_x, self.mouse_region_y = x, y
        self.shift, self.ctrl, self.alt = shift, ctrl, False


def fake(cls):
    """The operator's methods on a plain object (a registered Operator cannot be made from Python)."""
    class F:
        reports = []

        def as_pointer(self):
            return id(self)

        def report(self, kind, msg):
            self.reports.append((sorted(kind)[0], msg))
    for k, v in cls.__dict__.items():
        if callable(v) and not k.startswith('__') and k not in ('poll',):
            setattr(F, k, v)
    return F()


def spec():
    return ST.get(ctx)[0]


def btn(bid):
    return next(b for b in spec()['buttons'] if b['id'] == bid)


def build():
    sp = S.new_spec('ButtonTools')
    DR.add_polygon(sp, [[100, 100], [300, 100], [300, 500], [100, 500]], name='L')
    twin = DR.mirror_copy(sp, 'L', gap=50.0)             # mirror line x=325: L (250, y) <-> twin (400, y)
    DR.add_polygon(sp, [[700, 100], [712, 100], [712, 500], [700, 500]], name='Band')   # 12 mm wide
    DR.add_polygon(sp, [[800, 100], [1000, 100], [1000, 500], [800, 500]], name='Far')
    assert S.check(sp) == [], S.check(sp)
    ST.new_text(ctx, sp['name']).write(S.dumps(sp))
    ST.invalidate()
    s, ol = ST.get(ctx)
    PV.rebuild(ctx, s, ol)
    PV.layout_empty(ctx).matrix_world = Matrix.Identity(4)
    ctx.view_layer.update()
    return twin


def check(name, fn):
    try:
        R['checks'][name] = {'ok': True, 'got': fn()}
    except Exception:
        R['checks'][name] = {'ok': False, 'error': traceback.format_exc()}


def eq(a, b, tol=None):
    if tol is None:
        assert a == b, (a, b)
    else:
        assert np.allclose(a, b, atol=tol), (a, b)


def place(x, y, hx=None, hy=None, ctrl=False, enter=False):
    op = fake(BTL.AC9_OT_SimButtonPlace)
    op.stage = 'START'
    r = op.modal(V, Ev('LEFTMOUSE', 'PRESS', x, y))
    if 'FINISHED' in r or 'CANCELLED' in r:
        return r, op
    if enter:
        return op.modal(V, Ev('RET', 'PRESS', x, y)), op
    op.modal(V, Ev('MOUSEMOVE', 'NOTHING', hx, hy, ctrl=ctrl))
    return op.modal(V, Ev('LEFTMOUSE', 'PRESS', hx, hy, ctrl=ctrl)), op


def edit(x0, y0, x1, y1, shift=False):
    op = fake(BTL.AC9_OT_SimButtonEditPress)
    op.started = False
    op.modal(V, Ev('LEFTMOUSE', 'PRESS', x0, y0, shift=shift))
    for k in (0.3, 0.7, 1.0):
        op.modal(V, Ev('MOUSEMOVE', 'NOTHING', x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, shift=shift))
    return op.modal(V, Ev('LEFTMOUSE', 'RELEASE', x1, y1, shift=shift)), op


def delete(x, y):
    op = fake(BTL.AC9_OT_SimButtonDeleteKey)
    return op.invoke(V, Ev('X', 'PRESS', x, y)), op


try:
    TW = build()
    sc = ctx.scene
    sc.ac9_button_layout = 'ONE'
    sc.ac9_button_target = 'CLICK'

    def tools():
        area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        got = {}
        ctx.scene.ac9_cloth_sim.pattern_tools = True
        with ctx.temp_override(area=area, region=region):
            for tid in BTL.TOOL_IDS:
                got[tid] = sorted(bpy.ops.wm.tool_set_by_id(name=tid))
                eq(TB.active_tool(ctx), tid)
        assert all(t in TB.PATTERN_TOOL_IDS for t in BTL.TOOL_IDS)
        return dict(set=got, pattern_tools=len(TB.PATTERN_TOOL_IDS))
    check('both_tools_register_and_become_active', tools)

    def experimental_gate():
        # off: the two tools leave the toolbar (an active one goes to Select Box), the Lists tab and AC9 Button hide;
        # on again: back
        reg = lambda: {c.bl_idname for c in TB._registered}
        TT = importlib.import_module('ac9_cloth_sim.tool_tab')
        _EXP['on'] = False
        TB.sync(ctx)
        off = reg()
        assert not (off & set(BTL.TOOL_IDS)), off
        assert 'ac9_cloth_sim.edit_pattern_tool' in off
        assert TB.active_tool(ctx) not in BTL.TOOL_IDS, TB.active_tool(ctx)
        assert not TT.AC9_PT_ToolButton.poll(ctx)
        _EXP['on'] = True
        TB.sync(ctx)
        on = reg()
        assert set(BTL.TOOL_IDS) <= on, on
        return dict(off=len(off), on=len(on))
    check('experimental_gate_hides_and_restores_tools', experimental_gate)

    def snapped():
        n0 = len(spec().get('buttons', []))
        r, op = place(250, 300, 401, 302)                 # a click near the twin's mirror point snaps onto it
        eq(sorted(r), ['FINISHED'])
        b = spec()['buttons'][-1]
        eq(len(spec()['buttons']), n0 + 1)
        eq(b['hole']['piece'], TW)
        eq(b['hole']['pt'], [400.0, 300.0], tol=0.5)
        assert 'hole_by' not in b and b['fastened']
        return dict(button=b, reports=op.reports)
    check('add_two_clicks_snaps_hole_on_twin', snapped)

    def follows():
        bid = spec()['buttons'][-1]['id']
        r, _op = edit(250, 300, 230, 340)                # drag the button 20 mm left, 40 mm up
        eq(sorted(r), ['FINISHED'])
        b = btn(bid)
        eq(b['pt'], [230.0, 340.0], tol=0.01)
        eq(b['hole']['pt'], [420.0, 340.0], tol=0.5)     # the snapped hole followed its button
        return b
    check('drag_moves_button_and_snapped_hole_follows', follows)

    def by_hand():
        r, _op = place(150, 200, 870, 250, ctrl=True)    # Ctrl: no snapping, the hole where clicked
        eq(sorted(r), ['FINISHED'])
        b = spec()['buttons'][-1]
        eq(b['hole'], {'piece': 'Far', 'pt': [870.0, 250.0]})
        eq(b.get('hole_by'), 'hand')
        r, _op = edit(150, 200, 160, 210)
        b2 = btn(b['id'])
        eq(b2['pt'], [160.0, 210.0], tol=0.01)
        eq(b2['hole']['pt'], [870.0, 250.0])             # a hand-placed hole stays
        return b2
    check('hand_hole_stays_when_button_moves', by_hand)

    def for_show():
        n0 = len(spec()['buttons'])
        r, _op = place(150, 450, enter=True)
        eq(sorted(r), ['FINISHED'])
        b = spec()['buttons'][-1]
        eq(len(spec()['buttons']), n0 + 1)
        assert b['hole'] is None and not b['fastened'] and b.get('hole_by') == 'hand'
        return b
    check('enter_makes_button_for_show', for_show)

    def refused():
        n0 = len(spec()['buttons'])
        r, op = place(150, 300, 950, 700)               # the hole off every piece: the tool waits
        eq(sorted(r), ['RUNNING_MODAL'])
        r, op2 = place(150, 300, 155, 305, ctrl=True)    # own piece, 7 mm from its button: refused
        eq(sorted(r), ['RUNNING_MODAL'])
        eq(len(spec()['buttons']), n0)
        return dict(off=op.reports, own=op2.reports)
    check('hole_off_piece_or_too_near_refused', refused)

    def hole_drag():
        bid = spec()['buttons'][0]['id']
        h = btn(bid)['hole']['pt']
        r, _op = edit(h[0], h[1], 450, 200)
        b = btn(bid)
        eq(b['hole'], {'piece': TW, 'pt': [450.0, 200.0]})
        eq(b.get('hole_by'), 'hand')
        return b
    check('drag_hole_sets_it_by_hand', hole_drag)

    def box_and_multi():
        ids = [b['id'] for b in spec()['buttons'] if b['piece'] == 'L']
        r, _op = edit(105, 105, 295, 495)                # a drag on nothing: the box
        eq(sorted(BU.selected_ids(ctx, spec())), sorted(ids))
        before = {i: list(btn(i)['pt']) for i in ids}
        p = before[ids[0]]
        edit(p[0], p[1], p[0] + 10, p[1] - 5)
        for i in ids:
            eq(btn(i)['pt'], [before[i][0] + 10, before[i][1] - 5], tol=0.02)
        return dict(ids=ids)
    check('box_picks_and_drag_moves_all_picked', box_and_multi)

    def delete_hole_then_button():
        bid = spec()['buttons'][0]['id']
        h = btn(bid)['hole']['pt']
        n0 = len(spec()['buttons'])
        r, _op = delete(h[0], h[1])
        eq(sorted(r), ['FINISHED'])
        b = btn(bid)
        assert b['hole'] is None and not b['fastened']
        eq(len(spec()['buttons']), n0)
        r, _op = delete(*b['pt'])
        eq(len(spec()['buttons']), n0 - 1)
        return n0
    check('x_on_hole_removes_hole_x_on_button_removes_button', delete_hole_then_button)

    def line_rows():
        sc.ac9_button_layout = 'LINE'
        sc.ac9_button_count = 4
        sc.ac9_button_inset = 0.015                      # 15 mm in from the edge of a 12 mm band
        n0 = len(spec()['buttons'])
        name, line, pts = BTL.row_under(V, 702, 300, spec(), ST.get(ctx)[1])   # near the band's left edge
        bad = name == 'Band' and pts and not all(BT.inside(spec(), name, p) for p in pts)
        r, op = place(702, 300, 0, 0)
        eq(sorted(r), ['CANCELLED'])                     # the row runs off the band: refused
        eq(len(spec()['buttons']), n0)
        sc.ac9_button_inset = 0.006
        name2, line2, pts2 = BTL.row_under(V, 102, 300, spec(), ST.get(ctx)[1])  # L's left edge
        r, op2 = place(102, 300, 2 * 325 - 102, 300)     # the hole row on the twin's mirrored edge
        eq(sorted(r), ['FINISHED'])
        new = spec()['buttons'][n0:]
        eq(len(new), 4)
        for b in new:
            eq(b['hole']['piece'], TW)
            eq(b['hole']['pt'], [650 - b['pt'][0], b['pt'][1]], tol=0.5)
        sc.ac9_button_layout = 'ONE'
        return dict(band_refused=bool(bad), band_reports=op.reports, row=[b['pt'] for b in new])
    check('line_row_on_narrow_band_refused_and_on_edge_snaps', line_rows)

    def core_translate():
        sp = spec()
        holes, snapped, ok = BT.holes_for_click(sp, 'L', [[200, 200], [200, 260]], 'Far', [900, 300], snap=True)
        assert not snapped and ok
        eq([h['pt'] for h in holes], [[900, 300], [900, 360]], tol=0.01)
        holes, snapped, ok = BT.holes_for_click(sp, 'L', [[200, 200], [200, 260]], 'Far', [900, 480])
        assert not ok
        return True
    check('core_row_translates_and_off_piece_not_ok', core_translate)

    def undo_redo():
        bpy.ops.ed.undo_push(message="before")
        n0 = len(spec()['buttons'])
        r, _op = place(250, 420, 400, 420)
        eq(len(spec()['buttons']), n0 + 1)
        bpy.ops.ed.undo()
        ST.invalidate()
        n_undo = len(spec().get('buttons', []))
        bpy.ops.ed.redo()
        ST.invalidate()
        n_redo = len(spec().get('buttons', []))
        eq((n_undo, n_redo), (n0, n0 + 1))
        return dict(before=n0, after_undo=n_undo, after_redo=n_redo)
    check('add_is_one_undo_step', undo_redo)

    def hover_moves():
        for layout in ('ONE', 'LINE'):
            ctx.scene.ac9_button_layout = layout
            for x, y in ((150, 300), (151, 301), (151, 301), (102, 300), (950, 900), (950, 900), (160, 310)):
                BTL.hover(V, Ev('MOUSEMOVE', 'NOTHING', x, y), 'ADD_BUTTON')
            for x, y in ((150, 300), (230, 340), (230, 340)):
                BTL.hover(V, Ev('MOUSEMOVE', 'NOTHING', x, y), 'EDIT_BUTTONS')
        ctx.scene.ac9_button_layout = 'ONE'
        return True
    check('hover_repeated_moves_both_tools', hover_moves)

    def timing():
        sp = S.loads(S.dumps(spec()))
        for k in range(60):
            BT.add(sp, 'L', [110 + 3 * (k % 60), 110 + 6 * k], 'round', auto=False)
        BU.commit(ctx, sp)
        n = len(spec()['buttons'])
        t = time.perf_counter()
        for _ in range(20):
            BTL.items(V, spec())
        t_items = (time.perf_counter() - t) / 20 * 1000
        t = time.perf_counter()
        for _ in range(20):
            BTL.hover(V, Ev('MOUSEMOVE', 'NOTHING', 200, 300), 'EDIT_BUTTONS')
        t_hover = (time.perf_counter() - t) / 20 * 1000
        ctx.scene.ac9_button_layout = 'LINE'
        t = time.perf_counter()
        for _ in range(20):
            BTL.hover(V, Ev('MOUSEMOVE', 'NOTHING', 102, 300), 'ADD_BUTTON')
        t_line = (time.perf_counter() - t) / 20 * 1000
        ctx.scene.ac9_button_layout = 'ONE'
        return dict(buttons=n, items_ms=round(t_items, 3), hover_edit_ms=round(t_hover, 3),
                    hover_add_line_ms=round(t_line, 3))
    check('timing_with_60_buttons', timing)

    R['ok'] = all(c['ok'] for c in R['checks'].values())
except Exception:
    R['error'] = traceback.format_exc()
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(R, indent=1, default=str), encoding='utf-8')
