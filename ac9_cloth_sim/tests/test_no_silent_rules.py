# SPDX-License-Identifier: GPL-3.0-or-later
"""blender -b --factory-startup --python tests/test_no_silent_rules.py -- <package parent> [<result.json>]

Rules decided and not in the code, or a failure nobody was told of (found by reading every file, 2026-12-22):
a band's proportions refused Band on Edge; an unplaced piece went to the guide most of its partners were on; an End
Taper the pattern could not take stopped every other change sent to a running Live; a dart's mouth that could not be
trued was left without a word."""
import json
import sys
import unittest

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import numpy as np
import ac9_cloth_sim  # noqa: F401
from ac9_cloth_sim import place_lay, place_seam
from ac9_cloth_sim.core import dart, draft as D, recipe, spec as S


def box(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def seam(sid, a, b):
    def side(e):
        return {'piece': e[0], 'from': [e[1], 0.0], 'to': [e[1], 1.0], 'dir': 1}
    return {'id': sid, 'enabled': True, 'source': 'user', 'a': side(a), 'b': side(b)}


class NoSilentRules(unittest.TestCase):
    def sewn(self, w, h, ends=('low',)):
        sp = S.new_spec('t')
        D.add_polygon(sp, box(0, 0, 300, 300), name='Body')
        D.add_polygon(sp, box(400, 0, w, h), name='Part')
        ids = {n: [e['id'] for e in D.piece(sp, n)['edges']] for n in ('Body', 'Part')}
        k = {'low': 0, 'top': 2}
        sp['seams'] = [seam(f'S{i}', ('Body', ids['Body'][k[e]]), ('Part', ids['Part'][k[e]])) for i, e in enumerate(ends)]
        return sp

    def test_a_band_s_proportions_do_not_refuse_it(self):
        self.assertIsNone(place_lay.band_why(self.sewn(200, 20), 'Part'))
        self.assertIsNone(place_lay.band_why(self.sewn(200, 90), 'Part'))          # 2.2 : 1
        self.assertIsNotNone(place_lay.band_why(self.sewn(200, 90, ('low', 'top')), 'Part'))   # sewn on both sides

    def test_a_panel_squashed_flat_is_still_refused(self):
        V = np.array([[0, 0], [10, 0], [0, 10], [10, 10]], float)
        T = np.array([[0, 1, 2], [1, 3, 2]])
        self.assertEqual(place_lay._squashed(V, T, np.c_[V, np.zeros(4)]), 0)
        self.assertEqual(place_lay._squashed(V, T, np.c_[V[:, 0], 0.01 * V[:, 1], np.zeros(4)]), 2)

    def test_the_guide_nearest_the_sewn_points(self):
        up = np.eye(3).tolist()
        guides = {'torso': {'o': [0, 0, 1000], 'R': up, 'r': 150, 'h0': 0, 'h1': 380},
                  'neck': {'o': [0, 30, 1400], 'R': up, 'r': 60, 'h0': 0, 'h1': 80},
                  'arm_L': {'o': [180, 0, 1350], 'R': [[0, 1, 0], [0, 0, 1], [1, 0, 0]], 'r': 50, 'h0': 0, 'h1': 500}}
        a = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        ring = np.c_[70 * np.cos(a), 30 + 70 * np.sin(a), np.full(24, 1415.0)]       # round the neck, on the bodice
        self.assertEqual(place_seam.nearest_guide(guides, ring), 'neck')
        self.assertEqual(place_seam.nearest_guide(guides, [[60, -140, 1150], [100, -130, 1150]]), 'torso')
        self.assertEqual(place_seam.nearest_guide(guides, [[400, 40, 1350], [400, -40, 1350]]), 'arm_L')

    def test_a_taper_refused_does_not_stop_the_rest(self):
        sp = self.sewn(200, 20)
        sp['folds'] = [{'piece': 'Body', 'line': 'gone', 'deg': 60.0, 'end_taper_mm': 10.0}]
        with self.assertRaises(ValueError):
            recipe.live_params(sp, ['Body'], True)
        D.piece(sp, 'Part')['frozen'] = True
        p = recipe.live_params(sp, ['Body', 'Part'], False, last={'fold_terminal': {'lines': {}}})
        self.assertEqual((p['gravity'], p['frozen'], p['fold_terminal']), (False, ['Part'], {'lines': {}}))
        # the taper kept goes with the angle it was made for: the solver stops on another
        D.piece(sp, 'Body')['internals'] = [{'id': 'L', 'kind': 'line', 'pts': [[50, 150], [250, 150]]}]
        sp['folds'] = [{'piece': 'Body', 'line': 'L', 'deg': 60.0, 'end_taper_mm': 10.0}]
        sent = recipe.live_params(sp, ['Body', 'Part'], True)
        self.assertEqual(sent['fold_terminal']['lines']['Body|L']['deg'], 60.0)
        sp['folds'] = [{'piece': 'Body', 'line': 'L', 'deg': 45.0, 'end_taper_mm': 10.0},
                       {'piece': 'Body', 'line': 'gone', 'deg': 30.0, 'end_taper_mm': 10.0}]
        p = recipe.live_params(sp, ['Body', 'Part'], True, last=sent)
        self.assertEqual((p['fold']['Body|L'], p['fold_terminal']), (60.0, sent['fold_terminal']))

    def test_a_mouth_left_untrued_is_named(self):
        sp = self.sewn(200, 20)
        e = D.piece(sp, 'Body')['edges'][2]['id']
        out, _ = dart.add_dart(sp, 'Body', e, 0.5, 30.0, 80.0)
        self.assertEqual(dart.untrued(sp, out), [])
        before = S.dumps(sp)
        kink, dart.CORNER_KINK = dart.CORNER_KINK, -1.0                              # every mouth on a corner
        try:
            self.assertEqual(dart.untrued(sp, out), ['Body'])
        finally:
            dart.CORNER_KINK = kink
        self.assertEqual(S.dumps(sp), before)                                        # asking changes nothing


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NoSilentRules))
if len(args) > 1:
    with open(args[1], 'w', encoding='utf-8') as f:
        json.dump({'ok': result.wasSuccessful(), 'ran': result.testsRun}, f)
if not result.wasSuccessful():
    sys.exit(1)
