# SPDX-License-Identifier: GPL-3.0-or-later
"""Who does what on the screen: actions on what is selected are the right-click menu's rows, in the Tool tab too.

- The garment's actions with nothing selected (tool_tab.GARMENT_ACTIONS) are rows of the dressed piece's menu
  (draft_tool._MENU_ITEMS['garment']): one English name for each, never a second spelling.
- A selected piece's 3D Placement actions: a placed piece's, a dressed piece's, and for a piece not placed yet while
  others are, Part to Seam only (the Back to rows would act on every placed piece under this piece's heading).
- The Tool tab's rows keep a row that cannot run now (grayed with its reason); the right-click menu leaves it out.
- Part to Seam pressed in the Properties editor picks its targets in this window's 3D view that is not the pattern
  view, and says to start in a 3D View where there is none.

Run: blender -b --factory-startup --python tests/test_panel_roles.py -- <parent of ac9_cloth_sim> [out.json]
"""
import contextlib
import json
import sys
import types
import unittest
from unittest.mock import patch
from pathlib import Path

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
sys.path.insert(0, ARGS[0] if ARGS else str(Path(__file__).resolve().parents[2]))

import bpy                                                   # noqa: E402
import ac9_cloth_sim                                         # noqa: E402
from ac9_cloth_sim import tool_tab as TT, draft_tool as DT, place_targets as PT, dress as D  # noqa: E402


class GarmentActions(unittest.TestCase):
    def test_rows_of_the_dressed_piece_menu(self):
        menu = {(r[0], r[1]) for r in DT._MENU_ITEMS['garment'] if r is not None}
        menu_ops = {op for _label, op in menu}
        for label, op in TT.GARMENT_ACTIONS:
            self.assertIn(op, menu_ops, op)
            if label is not None:                    # None: the state's name (core.spec.UNPLACE_NAME)
                self.assertIn((label, op), menu, label)

    def test_every_row_is_offered(self):
        # grayed where it cannot run, never left out (user 2026-12-15)
        self.assertEqual(len(TT.garment_action_rows()), len(TT.GARMENT_ACTIONS))


class PieceHits(unittest.TestCase):
    def hits(self, spec, name):
        with patch.object(D, 'garment', return_value=None):
            return TT._piece_hits(spec, name)

    def test_placed_piece(self):
        self.assertEqual(self.hits({'placement': {'A': {}}}, 'A'), [('piece', 'A'), ('placed', 'A', None)])

    def test_piece_not_placed_while_others_are(self):
        self.assertEqual(self.hits({'placement': {'A': {}}}, 'B'), [('piece', 'B'), ('placed', 'B', None)])

    def test_nothing_placed(self):
        # rows by kind (docs/design/DESIGN_ui_rules_2026-12-17.md §1): the 3D actions stay, grayed, with nothing placed
        self.assertEqual(self.hits({'placement': {}}, 'B'), [('piece', 'B'), ('placed', 'B', None)])
        self.assertEqual(self.hits({}, 'B'), [('piece', 'B'), ('placed', 'B', None)])

    def test_not_placed_shows_part_to_seam_only(self):
        self.assertEqual(TT.UNPLACED_OPS, {'ac9_cloth_sim.move_to_seam'})
        rows = DT.panel_rows({'pieces': []}, [('placed', 'B', None)], can_run=lambda op: True)
        kept = [r for r in rows if r is not None and r[1] in TT.UNPLACED_OPS]
        self.assertEqual([r[1] for r in kept], ['ac9_cloth_sim.move_to_seam'])


class GrayedRows(unittest.TestCase):
    def test_tool_tab_keeps_what_cannot_run(self):
        hit = ('placed', 'A', None)
        everything = DT.panel_rows({'pieces': []}, [hit], can_run=lambda op: True)
        nothing_runs = DT.panel_rows({'pieces': []}, [hit], can_run=lambda op: False)
        self.assertEqual(everything, nothing_runs)
        ops = {r[1] for r in everything if r is not None}
        for op in ('ac9_cloth_sim.move_to_seam', 'ac9_cloth_sim.move_outside', 'ac9_cloth_sim.settle_placed',
                   'ac9_cloth_sim.reset', 'ac9_cloth_sim.reset_placed', 'ac9_cloth_sim.clear_placement',
                   'ac9_cloth_sim.unplace'):
            self.assertIn(op, ops, op)


class InfoMarks(unittest.TestCase):
    def test_every_mark_has_its_note(self):
        # each info_mark(..., 'key') in the add-on names a note the table has (an unknown key: an empty tooltip)
        import ast
        root = Path(TT.__file__).parent
        keys = set()
        for f in root.glob('*.py'):
            for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
                if (isinstance(n, ast.Call) and getattr(n.func, 'attr', getattr(n.func, 'id', '')) == 'info_mark'
                        and len(n.args) > 1 and isinstance(n.args[1], ast.Constant)):
                    keys.add(n.args[1].value)
        self.assertTrue(keys)
        self.assertLessEqual(keys, set(TT.NOTES))
        for k in TT.NOTES:                            # every note says something (keys passed by a variable too)
            self.assertTrue(TT.note_text(k), k)
        self.assertEqual(TT.note_text('no such note'), '')


class DraftMark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(bpy.types.Scene, 'ac9_cloth_sim'):
            ac9_cloth_sim.register()
            cls.addClassCleanup(ac9_cloth_sim.unregister)

    def test_mark_only_where_draft_cannot_work(self):
        # no mark while Draft works, on or off; one where no draft distance is there for Particle Distance: grayed, or
        # on and not working and still switchable (user 2026-12-24)
        from ac9_cloth_sim import ui as U
        seen, lines = {}, {}
        for mm in (6.0, 4.0):
            for on in (False, True):
                out = []

                class Lay:
                    def __init__(self, parent=None):
                        self.parent, self.enabled = parent, True

                    def on(self):
                        return self.enabled and (self.parent is None or self.parent.on())

                    def __getattr__(self, name):
                        return lambda *a, **k: Lay(self)

                    def prop(self, _d, name, **_k):
                        out.append((name, self))

                    def operator(self, idname, **_k):
                        out.append((idname, Lay(self)))
                        return out[-1][1]

                    def label(self, text='', **_k):
                        said.append(text)

                    def panel(self, *_a, **_k):
                        return Lay(self), None          # Settings folded
                said = []
                p = bpy.context.scene.ac9_cloth_sim
                self.addCleanup(lambda m=p.mesh_size, d=p.draft_mode: (setattr(p, 'mesh_size', m),
                                                                      setattr(p, 'draft_mode', d)))
                p.mesh_size, p.draft_mode = mm, on
                U.draw_run(Lay(), bpy.context, status=False)
                rows = [r for n, r in out if n == 'draft_mode']
                self.assertEqual(len(rows), 1)
                names = [n for n, _r in out]
                self.assertEqual(names.index('draft_mode'), names.index('live_gravity') + 1)     # beside Gravity
                seen[mm, on] = rows[0].on(), [r.note for n, r in out if n == 'ac9_cloth_sim.row_info']
                # under Particle Distance: no second switch, one line with the distance Simulate uses, always there
                out.clear(); said.clear()
                U.draw_fabric(Lay(), bpy.context, {'pieces': []}, fabric=False)
                self.assertNotIn('draft_mode', [n for n, _r in out])
                lines[mm, on] = [s for s in said if 'mm' in s]
        self.assertEqual(seen, {(6.0, False): (True, []), (6.0, True): (True, []),
                                (4.0, False): (False, ['draft']), (4.0, True): (True, ['draft'])})
        from ac9_cloth_sim.i18n import tx
        self.assertEqual(lines, {(6.0, False): [tx("Simulates at {0:g} mm", 6.0)],
                                 (6.0, True): [tx("Draft on: simulates at {0:g} mm", 12.0)],
                                 (4.0, False): [tx("Simulates at {0:g} mm", 4.0)],
                                 (4.0, True): [tx("Simulates at {0:g} mm (Draft works at {1:g} mm only)", 4.0, 6.0)]})

    def test_switching_draft_says_nothing_and_a_new_distance_does(self):
        from unittest.mock import patch
        from ac9_cloth_sim import say, draft_tool
        p = bpy.context.scene.ac9_cloth_sim
        self.addCleanup(lambda m=p.mesh_size, d=p.draft_mode: (setattr(p, 'draft_mode', d), setattr(p, 'mesh_size', m)))
        p.mesh_size, p.draft_mode = 6.0, False
        with patch.object(say, 'show_caution') as caution, patch.object(draft_tool, 'prewarm_later') as warm:
            p.draft_mode = True
            self.assertEqual((caution.call_count, warm.call_count), (0, 1))
            p.mesh_size = 5.0
            self.assertEqual((caution.call_count, warm.call_count), (1, 2))

    def test_setup_imports_and_exports_precede_variable_screen_messages(self):
        from ac9_cloth_sim import item_ops, ui as U
        from ac9_cloth_sim.core import item

        class Layout:
            def __init__(self, calls=None):
                self.calls = [] if calls is None else calls

            def box(self):
                return Layout(self.calls)

            def __getattr__(self, name):
                return lambda *a, **k: self

            def operator(self, name, **kw):
                self.calls.append((name, self))
                return types.SimpleNamespace()

            def label(self, text='', **kw):
                self.calls.append((text, self))

        context = types.SimpleNamespace(scene=bpy.context.scene, region=None, preferences=bpy.context.preferences)
        spec = {'pieces': [], 'garments': []}
        long_text = 'A status that takes extra space. ' * 10
        for active, legacy, warning in ((spec, [], ''), (spec, ['old'], long_text), (None, [], long_text)):
            context.screen = {'ac9_view_warning': warning}
            panel = types.SimpleNamespace(layout=Layout())
            with (patch.object(U.store, 'get', return_value=(active, None)),
                  patch.object(U.store, 'text', return_value=object()),
                  patch.object(U.store, 'error', return_value=long_text),
                  patch.object(item_ops, 'others', return_value=legacy),
                  patch.object(item, 'bom_sources', return_value={'S': {'drape': {'seams': 1}}})):
                U.AC9_PT_SimMain.draw(panel, context)
            calls = [name for name, _ in panel.layout.calls]
            controls = [calls.index(f'ac9_cloth_sim.{op}') for op in ('import_dxf', 'export_dxf', 'export_retopo', 'import_bom')]
            self.assertEqual(controls, sorted(controls))
            groups = dict(panel.layout.calls)
            bom = groups['ac9_cloth_sim.import_bom']
            if active is not None:
                self.assertIs(groups['ac9_cloth_sim.seams_from_bom'], bom)
                self.assertIs(groups['ac9_cloth_sim.read_drape'], bom)
            if legacy:
                self.assertGreater(calls.index('ac9_cloth_sim.merge_patterns'), controls[-1])
            if active is None:
                self.assertGreater(calls.index('ac9_cloth_sim.refresh'), controls[-1])
            if warning:
                self.assertGreater(next(i for i, s in enumerate(calls) if s.startswith('A status')), controls[-1])


class RunMark(unittest.TestCase):
    """While Simulate runs, one mark on the header says why the fields are gray, left of the help button; no row of
    the panel comes or goes (user 2026-12-01, 2026-12-22)."""
    def header(self, cls, running):
        from ac9_cloth_sim import manual_links as ML
        self.assertIn(cls.__name__, ML.PANEL_PAGES)          # the mark is drawn with the header's help button
        rows = []

        class Layout:
            def operator(self, idname, **kw):
                rows.append((idname, types.SimpleNamespace()))
                return rows[-1][1]
        with patch.object(TT.U, 'live_running', lambda: running):
            panel = type('P', (), {'run_note': cls.run_note, 'layout': Layout()})()
            ML._help_button(ML.PANEL_PAGES[cls.__name__])(panel, None)
        return rows

    def test_mark_only_while_running(self):
        marked = [c for c in TT.CLASSES if getattr(c, 'run_note', '')]
        self.assertEqual({c.__name__ for c in marked}, {
            'AC9_PT_ToolRun', 'AC9_PT_ToolGarment', 'AC9_PT_ToolItem', 'AC9_PT_ToolPiece', 'AC9_PT_ToolFabric',
            'AC9_PT_ToolInterlining', 'AC9_PT_ToolSeam', 'AC9_PT_ToolInternal'})
        for c in marked:
            self.assertIn(c.run_note, TT.NOTES)
            self.assertEqual([r[0] for r in self.header(c, False)], ['ac9_cloth_sim.open_docs'], c)
            rows = self.header(c, True)
            self.assertEqual([r[0] for r in rows], ['ac9_cloth_sim.row_info', 'ac9_cloth_sim.open_docs'], c)
            self.assertEqual(rows[0][1].note, c.run_note)


class HoleRows(unittest.TestCase):
    def spec(self):
        pts = [[0.0, 0.0], [0.1, 0.0], [0.1, 0.1], [0.0, 0.1]]
        line = {'id': 'L1', 'closed': True, 'hole': True, 'pts': pts}
        return {'pieces': [{'name': 'A', 'outline': [[-1, -1], [1, -1], [1, 1], [-1, 1]], 'internals': [line]}]}

    def test_curve_left_out_of_the_menu_kept_grayed_in_the_tool_tab(self):
        hit = ('iline', 'A', 'L1')
        menu = [r for r in DT.menu_items(self.spec(), hit) if r is not None]
        panel = [r for r in DT.menu_items(self.spec(), hit, panel=True) if r is not None]
        self.assertFalse([r for r in menu if r[2] == 'CURVE'])
        curve = [r for r in panel if r[2] == 'CURVE']
        self.assertTrue(curve)
        self.assertEqual({r[3].get('_off') for r in curve}, {'hole'})


class _Area:
    def __init__(self, kind, w=100, h=100):
        self.type, self.width, self.height = kind, w, h
        self.regions = [types.SimpleNamespace(type='WINDOW')]
        self.spaces = types.SimpleNamespace(active=types.SimpleNamespace(kind=kind))


class _Context:
    def __init__(self, areas, area):
        self.window = types.SimpleNamespace(screen=types.SimpleNamespace(areas=areas))
        self.area = area

    @contextlib.contextmanager
    def temp_override(self, area=None, region=None, space_data=None, **_):
        old = self.area
        self.area = area if area is not None else old
        try:
            yield self
        finally:
            self.area = old


class PartToSeamFromTheToolTab(unittest.TestCase):
    def setUp(self):
        self.reports = []
        self.op = types.SimpleNamespace(report=lambda kind, text: self.reports.append(text))
        self.pattern = _Area('VIEW_3D', 900, 900)            # the biggest, but the pattern view
        self.model = _Area('VIEW_3D', 400, 400)
        self.props = _Area('PROPERTIES', 200, 600)
        from ac9_cloth_sim import silhouette as SIL
        self.sil = patch.object(SIL, 'pattern_view', side_effect=lambda ctx: ctx.area is self.pattern)
        self.sil.start()
        self.addCleanup(self.sil.stop)

    def test_model_area_skips_the_pattern_view(self):
        ctx = _Context([self.pattern, self.model, self.props], self.props)
        self.assertIs(PT._model_area(ctx)[0], self.model)

    def test_no_model_view_says_where_to_start(self):
        ctx = _Context([self.pattern, self.props], self.props)
        self.assertIsNone(PT._model_area(ctx))
        with patch.object(PT, '_active', None):
            self.assertEqual(PT.invoke(self.op, ctx, None), {'CANCELLED'})
        self.assertEqual(len(self.reports), 1)

    def test_pressed_in_properties_starts_in_the_model_view(self):
        ctx = _Context([self.pattern, self.model, self.props], self.props)
        seen = []
        from ac9_cloth_sim import store

        def stop(context):                                   # the area invoke goes on with, then out
            seen.append(context.area)
            raise RuntimeError('stop here')
        with patch.object(PT, '_active', None), patch.object(store, 'get', side_effect=stop):
            with self.assertRaises(RuntimeError):
                PT.invoke(self.op, ctx, None)
        self.assertEqual(seen, [self.model])
        self.assertIs(ctx.area, self.props)                  # the override ends with the call


if __name__ == '__main__':
    result = unittest.main(argv=[sys.argv[0]], exit=False, verbosity=2).result
    if len(ARGS) > 1:
        Path(ARGS[1]).write_text(json.dumps({'ok': result.wasSuccessful(), 'run': result.testsRun}), encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
