"""Arrays (0.8.0, core/arrays.py): a clone group laid out by a rule. Runs without Blender."""
import copy
import unittest

import numpy as np

from ac9_cloth_sim.core import arrays as AR, clones as CL, draft as D, refs, spec as S


def rect(sp, name, x, y, w=100, h=50):
    D.add_polygon(sp, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], name=name)


def centers(sp, g):
    return {c[0]: D.piece_center(D.piece(sp, c[0])) for c in g['array']['cells']}


def based():
    """Scale S (100 x 50) sewn by its bottom edge to line I on body B (600 x 400)."""
    sp = S.new_spec('t')
    rect(sp, 'B', 0, 0, 600, 400)
    lid = D.add_internal(sp, 'B', [[50, 300], [150, 300]], mirror=False)
    rect(sp, 'S', 50, 500)
    e = D.piece(sp, 'S')['edges'][0]['id']
    sp['seams'].append({'id': 'U1', 'a': {'piece': 'S', 'from': [e, 0.0], 'to': [e, 1.0], 'dir': 1},
                        'b': {'piece': 'B', 'line': lid, 'from': 0.0, 'to': 1.0, 'dir': 1}, 'source': 'user'})
    return sp, lid


class Make(unittest.TestCase):
    def test_cells_lie_by_the_rule_and_are_one_shape(self):
        sp = S.new_spec('t')
        rect(sp, 'S', 0, 0)
        made, _ = AR.make(sp, 'S', (3, 2), ((120, 0), (60, 80)))
        self.assertEqual(len(made), 5)
        g = AR.group(sp, 'S')
        c = centers(sp, g)
        for m, i, j in g['array']['cells']:
            want = c['S'] + i * np.array([120, 0]) + j * np.array([60, 80])
            self.assertLess(np.abs(c[m] - want).max(), 1e-3)
            self.assertIsNotNone(CL.same_shape(D.piece(sp, 'S'), D.piece(sp, m)))
        self.assertEqual(S.check(sp), [])

    def test_a_pair_or_a_clone_is_refused(self):
        sp = S.new_spec('t')
        rect(sp, 'S', 0, 0)
        CL.clone(sp, ['S'])
        self.assertTrue(AR.can_make(sp, 'S'))
        with self.assertRaises(ValueError):
            AR.make(sp, 'S')


class Count(unittest.TestCase):
    def test_resize_uses_the_final_spacing_and_a_surviving_reference(self):
        sp, _ = based()
        made, _ = AR.make(sp, 'S', (2, 1), ((400, 0), (0, 0)))
        before = copy.deepcopy(sp)
        grown, _, _, _ = AR.resize(sp, made[0], 5, 1, ((95, 0), (0, 0)))
        self.assertEqual(sp, before)
        tail = AR.group(grown, 'S')['array']['cells'][-1][0]
        head_result = AR.resize(grown, 'S', 3, 1, ((110, 0), (0, 0)))
        tail_result = AR.resize(grown, tail, 3, 1, ((110, 0), (0, 0)))
        self.assertEqual(head_result, tail_result)
        result = tail_result[0]
        c = centers(result, AR.group(result, 'S'))
        self.assertEqual(sorted(round(float(v[0] - c['S'][0])) for v in c.values()), [0, 110, 220])
        self.assertEqual(S.check(result), [])

    def test_zero_row_spacing_is_allowed_for_an_existing_row_but_not_for_new_rows(self):
        sp = S.new_spec('t')
        rect(sp, 'S', 0, 0)
        AR.make(sp, 'S', (2, 1), ((120, 0), (0, 0)))
        before = copy.deepcopy(sp)
        with self.assertRaises(ValueError):
            AR.resize(sp, 'S', 2, 2, ((120, 0), (0, 0)))
        self.assertEqual(sp, before)
        result, made, _, _ = AR.resize(sp, 'S', 2, 2, ((120, 0), (10, 80)))
        self.assertEqual(len(made), 2)
        c = centers(result, AR.group(result, 'S'))
        np.testing.assert_allclose(c[made[0]] - c['S'], [10, 80])

    def test_up_down_up_keeps_what_stays(self):
        sp = S.new_spec('t')
        rect(sp, 'S', 0, 0)
        AR.make(sp, 'S', (3, 1), ((120, 0), (0, 0)))
        g = AR.group(sp, 'S')
        m1 = next(c[0] for c in g['array']['cells'] if c[1] == 1)
        D.transform_piece(sp, m1, shift=(0, 30))          # moved by hand
        kept = D.piece_center(D.piece(sp, m1)).copy()
        lone = copy.deepcopy(sp)
        m2 = next(c[0] for c in g['array']['cells'] if c[1] == 2)
        D.delete_piece(lone, m2)
        AR.set_count(sp, 'S', 2, 1)
        self.assertEqual(sorted(p['name'] for p in sp['pieces']), sorted(p['name'] for p in lone['pieces']))
        self.assertEqual(sp['seams'], lone['seams'])
        AR.set_count(sp, 'S', 4, 1)
        g = AR.group(sp, 'S')
        self.assertEqual(len(g['array']['cells']), 4)
        self.assertLess(np.abs(D.piece_center(D.piece(sp, m1)) - kept).max(), 1e-6)
        AR.set_count(sp, 'S', 1, 1)
        self.assertNotIn('clones', sp)

    def test_an_unlinked_cell_is_not_filled_again(self):
        sp = S.new_spec('t')
        rect(sp, 'S', 0, 0)
        AR.make(sp, 'S', (3, 1), ((120, 0), (0, 0)))
        m1 = next(c[0] for c in AR.group(sp, 'S')['array']['cells'] if c[1] == 1)
        CL.unlink(sp, m1)
        AR.set_count(sp, 'S', 4, 1)
        cells = sorted(c[1] for c in AR.group(sp, 'S')['array']['cells'])
        self.assertEqual(cells, [0, 2, 3])


class Step(unittest.TestCase):
    def test_a_new_step_lays_all_again_twice_the_same(self):
        sp = S.new_spec('t')
        rect(sp, 'S', 0, 0)
        AR.make(sp, 'S', (3, 1), ((120, 0), (0, 0)))
        AR.set_step(sp, 'S', ((150, 10), (0, 0)))
        once = copy.deepcopy(sp)
        AR.set_step(sp, 'S', ((150, 10), (0, 0)))
        self.assertEqual(sp, once)
        g = AR.group(sp, 'S')
        c = centers(sp, g)
        for m, i, j in g['array']['cells']:
            self.assertLess(np.abs(c[m] - c['S'] - i * np.array([150, 10])).max(), 1e-3)


class Foundation(unittest.TestCase):
    def test_resize_preserves_a_hand_authored_mirror_match(self):
        sp, _ = based()
        pc = D.piece(sp, 'B')
        pc['mirror_edit'] = True
        hand = D.add_internal(sp, 'B', [[330, 300], [430, 300]], mirror=False)
        made, _ = AR.make(sp, 'S', (3, 1), ((60, 0), (0, 70)))
        line = next(iter(AR.lines_of(sp, made[-1])))[1]
        self.assertIn(('B', hand), [(piece, lid) for piece, lid, _ in D.mirror_lines(sp, 'B', line)])
        AR.set_count(sp, 'S', 2, 1)
        self.assertEqual(D.internal(pc, hand)['pts'], [[330.0, 300.0], [430.0, 300.0]])
        self.assertNotIn(line, [line['id'] for line in pc['internals']])

    def test_resize_preserves_a_hand_authored_line(self):
        sp, _ = based()
        made, _ = AR.make(sp, 'S', (3, 1), ((120, 0), (0, 70)))
        last = made[-1]
        old_seam = next(sm for sm in sp['seams'] if sm['a']['piece'] == last)
        hand = D.add_internal(sp, 'B', [[333, 280], [433, 280]], mirror=False)
        old_seam['b']['line'] = hand
        old_seam.pop('array_foundation')
        coordinates = copy.deepcopy(D.internal(D.piece(sp, 'B'), hand)['pts'])
        AR.set_step(sp, 'S', ((130, 0), (0, 70)))
        self.assertEqual(D.internal(D.piece(sp, 'B'), hand)['pts'], coordinates)
        AR.set_count(sp, 'S', 2, 1)
        self.assertEqual(D.internal(D.piece(sp, 'B'), hand)['pts'], coordinates)
        self.assertFalse(any(sm['a']['piece'] == last for sm in sp['seams']))

    def test_each_member_sewn_to_a_line_of_its_own(self):
        sp, lid = based()
        before = copy.deepcopy(sp)
        made, lines = AR.make(sp, 'S', (3, 1), ((120, 0), (0, 0)))
        self.assertEqual(len(lines), 2)
        for (B, l), m in zip(lines, made):
            P = np.asarray(D.internal(D.piece(sp, B), l)['pts'], float)
            k = next(c[1] for c in AR.group(sp, 'S')['array']['cells'] if c[0] == m)
            self.assertLess(np.abs(P - (np.array([[50, 300], [150, 300]]) + [120 * k, 0])).max(), 1e-3)
            sm = next(x for x in sp['seams'] if x['a']['piece'] == m)
            self.assertEqual(sm['b']['line'], l)
            self.assertEqual(sm['a']['from'][1:], [0.0])
        self.assertEqual(S.check(sp), [])
        AR.set_count(sp, 'S', 1, 1)
        self.assertEqual(D.piece(sp, 'B'), D.piece(before, 'B'))
        self.assertEqual(sp['seams'], before['seams'])

    def test_a_line_leaving_its_foundation_is_refused(self):
        sp, lid = based()
        with self.assertRaises(ValueError):
            AR.make(sp, 'S', (8, 1), ((120, 0), (0, 0)))


class Refs(unittest.TestCase):
    def test_a_rename_renames_the_cell(self):
        sp = S.new_spec('t')
        rect(sp, 'S', 0, 0)
        made, _ = AR.make(sp, 'S', (2, 1), ((120, 0), (0, 0)))
        refs.rename_pieces(sp, {made[0]: 'Z'})
        self.assertIn('Z', [c[0] for c in AR.group(sp, 'S')['array']['cells']])


class Review(unittest.TestCase):
    """What the implementation review found (Fable 2026-12-19)."""

    def test_a_sewn_pocket_makes_an_array_one_line_each(self):
        sp = S.new_spec('t')
        rect(sp, 'B', 0, 0, 600, 400)
        lid = D.add_internal(sp, 'B', [[50, 100], [110, 100], [110, 160], [50, 160]], closed=True, mirror=False)
        P = D.clone_shapes(sp, 'B', lid, sew=True)[('B', lid)]
        n0 = len(D.piece(sp, 'B')['internals'])
        made, lines = AR.make(sp, P, (3, 1), ((100, 0), (0, 0)))
        self.assertEqual(len(lines), 2)
        self.assertEqual(len(D.piece(sp, 'B')['internals']), n0 + 2)
        for (B, l), m in zip(lines, made):
            k = AR.cell(AR.group(sp, P), m)[0]
            Q = np.asarray(D.internal(D.piece(sp, B), l)['pts'], float)
            want = np.asarray(D.internal(D.piece(sp, B), lid)['pts'], float) + [100 * k, 0]
            self.assertLess(np.abs(Q - want).max(), 1e-3)
            self.assertEqual(len([x for x in sp['seams'] if x['a']['piece'] == m or x['b']['piece'] == m]),
                             len([x for x in sp['seams'] if P in (x['a']['piece'], x['b']['piece'])]))
        self.assertEqual(S.check(sp), [])

    def test_two_seams_on_one_line_copy_the_line_once(self):
        sp, lid = based()
        e1 = D.piece(sp, 'S')['edges'][2]['id']
        sp['seams'][0]['b'].update({'from': 0.0, 'to': 0.5})
        sp['seams'].append({'id': 'U2', 'a': {'piece': 'S', 'from': [e1, 0.0], 'to': [e1, 1.0], 'dir': -1},
                            'b': {'piece': 'B', 'line': lid, 'from': 0.5, 'to': 1.0, 'dir': 1}, 'source': 'user'})
        n0 = len(D.piece(sp, 'B')['internals'])
        AR.make(sp, 'S', (2, 1), ((120, 0), (0, 0)))
        self.assertEqual(len(D.piece(sp, 'B')['internals']), n0 + 1)
        AR.set_count(sp, 'S', 1, 1)
        self.assertEqual(len(D.piece(sp, 'B')['internals']), n0)

    def test_the_same_step_keeps_hand_moved_members_and_their_lines(self):
        sp, lid = based()
        AR.make(sp, 'S', (3, 1), ((120, 0), (0, 0)))
        g = AR.group(sp, 'S')
        m1 = next(c[0] for c in g['array']['cells'] if c[1] == 1)
        l1 = next(iter(AR.lines_of(sp, m1)))[1]
        line = copy.deepcopy(D.internal(D.piece(sp, 'B'), l1)['pts'])
        D.transform_piece(sp, m1, shift=(0, 30))
        AR.set_step(sp, 'S', g['array']['step'])
        self.assertEqual(D.internal(D.piece(sp, 'B'), l1)['pts'], line)    # the line was not moved by hand

    def test_a_member_turned_against_its_line_is_not_born(self):
        sp, lid = based()
        D.transform_piece(sp, 'S', deg=90.0)
        made, lines = AR.make(sp, 'S', (2, 1), ((120, 0), (0, 0)))
        b, turned = AR.births(sp, 'S', made, lines)
        self.assertEqual(b, {})
        self.assertEqual(turned, made)
        sp, lid = based()
        made, lines = AR.make(sp, 'S', (2, 1), ((120, 0), (0, 0)))
        b, turned = AR.births(sp, 'S', made, lines)
        self.assertEqual(list(b), made)
        self.assertEqual(b[made[0]]['from'], 'B')

    def test_a_curved_foundation_line_stays_curved(self):
        from ac9_cloth_sim.core import iline as IL
        for C in ([np.array([[60, 315.0], [85, 322.0]]), None],
                  [np.array([[60, 315.0], [85, 322.0]]), np.array([[115, 322.0], [140, 315.0]])]):
            sp, lid = based()
            it = D.internal(D.piece(sp, 'B'), lid)
            IL.set_shape(it, np.array([[50, 300], [100, 320], [150, 300.0]]), C)
            N0, C0, _, _ = IL.shape(it)
            made, lines = AR.make(sp, 'S', (2, 1), ((120, 0), (0, 0)))
            new = D.internal(D.piece(sp, 'B'), lines[0][1])
            N1, C1, _, own = IL.shape(new)
            self.assertTrue(own)
            np.testing.assert_allclose(np.asarray(N1), np.asarray(N0) + [120, 0], atol=1e-3)
            for a, b in zip(C0, C1):
                self.assertEqual(a is None, b is None)
                if a is not None:
                    np.testing.assert_allclose(np.asarray(b), np.asarray(a) + [120, 0], atol=1e-3)
            self.assertEqual(S.check(sp), [])
            AR.set_step(sp, 'S', ((150, 0), (0, 0)))
            N2 = IL.shape(D.internal(D.piece(sp, 'B'), lines[0][1]))[0]
            np.testing.assert_allclose(np.asarray(N2), np.asarray(N0) + [150, 0], atol=1e-3)
            self.assertEqual(S.check(sp), [])


if __name__ == '__main__':
    unittest.main()
