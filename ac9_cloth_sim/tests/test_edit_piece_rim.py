# SPDX-License-Identifier: GPL-3.0-or-later
"""In Edit Pieces the flat pattern shows the selected pieces by their tint, without the wide rim that hid the picked
edges (user 2026-12-24); the selection stays through a change of tool.

Run: blender -b --factory-startup --python tests/test_edit_piece_rim.py -- <parent of ac9_cloth_sim> [out.json]
"""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
sys.path.insert(0, ARGS[0] if ARGS else str(Path(__file__).resolve().parents[2]))

import bpy                                                   # noqa: E402
import ac9_cloth_sim                                         # noqa: E402
from ac9_cloth_sim import pattern_view as PV, piece_look as PL, selection as SEL  # noqa: E402
from ac9_cloth_sim import draft_tool as DT, store, toolbar as TB               # noqa: E402
from ac9_cloth_sim.core import draft as DR, spec as S, tool_policy as TP  # noqa: E402


def setUpModule():
    ac9_cloth_sim.register()


def tearDownModule():
    try:
        ac9_cloth_sim.unregister()
    except Exception:                                       # noqa: BLE001 -- teardown only
        pass


class EditPieceRim(unittest.TestCase):
    def setUp(self):
        sp = S.new_spec('Rim')
        for k, n in enumerate(('Plain', 'Frozen', 'Other')):
            DR.add_polygon(sp, [[k * 120, 0], [k * 120 + 100, 0], [k * 120 + 100, 100], [k * 120, 100]], name=n)
        S.set_piece_state(next(p for p in sp['pieces'] if p['name'] == 'Frozen'), 'freeze')
        c = bpy.context
        if store.text(c) is None:
            store.new_text(c, sp['name'])
        store.text(c).clear()
        store.text(c).write(S.dumps(sp))
        store.invalidate()
        PV.rebuild(c, *store.get(c))
        SEL.apply(c, ['Plain', 'Frozen'], active='Plain')
        self.assertEqual(set(SEL.pieces(c)), {'Plain', 'Frozen'})      # the test stands on a real selection

    def flat(self, key):
        """(kinds of the rims drawn, the tint of each piece) of the flat pattern with tool `key` active."""
        with patch.object(TB, 'active_tool', lambda c: TP.BY_KEY[key]['id'] if key else 'builtin.select_box'):
            d = PL._flat_data(bpy.context, *store.get(bpy.context))
        n = len(d['tcol']) // 6                             # each square is two triangles
        return sorted(k for _, _, k in d['lines']), [d['tcol'][i * 6] for i in range(n)]

    def test_only_edit_pieces_leaves_the_rim_out(self):
        self.assertEqual([r['key'] for r in TP.TOOLS if not r['rim']], ['EDIT_PATTERN'])
        for key in [r['key'] for r in TP.TOOLS] + [None]:
            kinds, _ = self.flat(key)
            self.assertEqual(kinds.count('sel'), 0 if key == 'EDIT_PATTERN' else 2, key)
            self.assertEqual(kinds.count('state'), 1, key)  # Freeze keeps its own rim

    def test_every_selected_piece_keeps_a_tint_in_edit_pieces(self):
        _, whole = self.flat('TRANSFORM_PATTERN')
        _, edit = self.flat('EDIT_PATTERN')
        # The two selected pieces keep their tints; the unselected Other now has the quiet paper tint.
        self.assertEqual((len(whole), len(edit)), (3, 3))
        self.assertEqual(tuple(whole[2]), PL.PAPER_TINT)
        self.assertEqual(tuple(edit[2]), PL.PAPER_TINT)
        self.assertEqual([round(x, 5) for x in edit[0]], [round(x, 5) for x in whole[0]])   # a plain piece: the same
        self.assertEqual(tuple(whole[1]), PL.FREEZE_FILL)
        self.assertGreater(edit[1][0] - edit[1][2], whole[1][0] - whole[1][2])   # Freeze: warmer than its own tint

    def test_a_change_of_tool_keeps_the_selection(self):
        c = bpy.context
        before = (tuple(SEL.pieces(c)), SEL.lead(c))
        win = c.window_manager.windows[0]
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        for key in ('TRANSFORM_PATTERN', 'EDIT_PATTERN', 'TRANSFORM_PATTERN'):
            with c.temp_override(window=win, area=area, region=region):
                bpy.ops.ac9_cloth_sim.use_tool(tool=TP.BY_KEY[key]['id'])
                self.assertEqual(TB.active_tool(bpy.context), TP.BY_KEY[key]['id'])
            self.assertEqual((tuple(SEL.pieces(c)), SEL.lead(c)), before, key)

    def test_edit_pieces_draws_over_the_tints_and_only_once(self):
        # the order the add-on adds its handlers in is the order they draw in
        src = (Path(DT.__file__).parent / '_addon.py').read_text(encoding='utf-8')
        at = [src.index(x) for x in ('    _draft_tool.register()', '    _piece_look.register()',
                                     '    _draft_tool.register_over_tints()', '    _overlay.register()')]
        self.assertEqual(at, sorted(at))
        for r in TP.TOOLS:
            seen = []
            with patch.object(TB, 'active_tool', lambda c: r['id']), \
                    patch.object(DT, '_draw_view', lambda: seen.append(1)):
                DT._draw_under_tints()
                under = len(seen)
                DT._draw_over_tints()
            self.assertEqual((under, len(seen)), (0 if r['key'] == 'EDIT_PATTERN' else 1, 1), r['key'])


if __name__ == '__main__':
    out = ARGS[1] if len(ARGS) > 1 else None
    res = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if out:
        Path(out).write_text(json.dumps(dict(run=res.testsRun, failures=[str(t[0]) for t in res.failures],
                                             errors=[(str(t[0]), t[1][-400:]) for t in res.errors])), 'utf-8')
