"""Clones (0.8.0, core/clones.py): pieces of one shape edited together. Runs without Blender."""
import copy
import unittest

import numpy as np

from ac9_cloth_sim.core import clones as CL, cut as C, draft as D, iline as IL, refs, spec as S


def pattern():
    """A (200 x 100) and its clone, each sewn on its bottom edge to a strip of its own (S1, S2), the seam end at the
    middle of the bottom edge: the points held from outside a clone's outline."""
    sp = S.new_spec('t')
    D.add_polygon(sp, [[0, 0], [200, 0], [200, 100], [0, 100]], name='A')
    D.add_internal(sp, 'A', [[50, 30], [150, 30]], mirror=False)
    made, _ = CL.clone(sp, ['A'])
    b = made['A']
    for k, (n, y) in enumerate((('A', -300), (b, -600)), 1):
        D.add_polygon(sp, [[0, y], [300, y], [300, y + 50], [0, y + 50]], name=f'S{k}')
        e = D.piece(sp, n)['edges'][0]['id']
        se = D.piece(sp, f'S{k}')['edges'][2]['id']
        sp['seams'].append({'id': f'U{k}', 'a': {'piece': n, 'from': [e, 0.0], 'to': [e, 0.5], 'dir': 1},
                            'b': {'piece': f'S{k}', 'from': [se, 0.0], 'to': [se, 0.5], 'dir': 1}, 'source': 'user'})
    return sp, b


def after(sp, edit):
    """The pattern after edit(spec) and the clones' sync, as an editor commit makes it."""
    before = copy.deepcopy(sp)
    edit(sp)
    CL.sync(sp, before, strict=True)
    return sp


def side(sp, sid, key='a'):
    sm = next(x for x in sp['seams'] if x['id'] == sid)
    return sm[key]['from'], sm[key]['to']


class Make(unittest.TestCase):
    def test_a_clone_has_the_same_ids_and_a_group(self):
        sp, b = pattern()
        pa, pb = D.piece(sp, 'A'), D.piece(sp, b)
        self.assertEqual([e['id'] for e in pa['edges']], [e['id'] for e in pb['edges']])
        self.assertEqual([it['id'] for it in pa['internals']], [it['id'] for it in pb['internals']])
        self.assertEqual(CL.siblings(sp, 'A'), [b])
        self.assertIsNotNone(CL.same_shape(pa, pb))
        self.assertEqual(S.check(sp), [])

    def test_a_pair_piece_is_not_cloned_and_a_clone_is_not_mirror_copied(self):
        sp, b = pattern()
        with self.assertRaises(ValueError):
            D.mirror_copy(sp, b)
        D.mirror_copy(sp, 'S1')
        twin = D.twin_of(sp, 'S1')
        with self.assertRaises(ValueError):
            CL.clone(sp, [twin])



class CenterLine(unittest.TestCase):
    """Clones edited symmetrically: the center line's stored point slides along the line as the shape changes."""
    def group(self):
        sp = S.new_spec('t')
        D.add_polygon(sp, [[0, 0], [100, 0], [100, 150], [0, 150]], name='A')
        D.piece(sp, 'A')['mirror_edit'] = True
        made, _ = CL.clone(sp, ['A'])
        second, _ = CL.clone(sp, [made['A']])             # the clone's clone: one group of three
        return sp, ['A', made['A'], second[made['A']]]

    def edit(self, sp, name, corner, d):
        """As a drag commits it: the pattern itself is asked for the piece's mirror corners first."""
        self.assertIsNotNone(D.symmetric_edit(D.piece(sp, name)))
        new = D.edit_copy(sp, {name})
        D.move_corners(new, name, {corner: d})
        CL.sync(new, sp, strict=True)
        return new

    def test_edits_one_after_another_keep_the_group(self):
        sp, names = self.group()
        for k, (n, c, d) in enumerate(((names[0], 2, (15., 5.)), (names[0], 0, (-8., 4.)), (names[2], 3, (6., 9.)),
                                       (names[1], 1, (5., -7.)), (names[0], 2, (-4., 3.)))):
            with self.subTest(edit=k):
                sp = self.edit(sp, n, c, d)
                self.assertEqual(sp['clones'][0]['members'], names)
                self.assertTrue(all(CL.same_shape(D.piece(sp, names[0]), D.piece(sp, m)) for m in names[1:]))

    def test_a_turned_clone_keeps_the_group(self):
        sp, names = self.group()
        D.move_piece(sp, names[1], deg=30.0, shift=(400.0, 50.0))
        for c, d in ((2, (15., 5.)), (0, (-8., 4.)), (2, (3., 6.))):
            sp = self.edit(sp, names[0], c, d)
            self.assertEqual(sp['clones'][0]['members'], names)

    def test_a_piece_moved_before_its_center_line_was_kept(self):
        sp, names = self.group()
        D.move_piece(sp, names[0], deg=20.0, shift=(30.0, 40.0))
        pc = D.piece(sp, names[0])
        np.testing.assert_allclose(pc['mirror_axis'][:2], D.outline_centroid(pc), atol=1e-3)

    def test_an_edit_that_does_not_ask_for_the_line_keeps_a_turned_clones_slant(self):
        for edit in (lambda s, n: D.scale_piece(s, n, 1.1, 1.0),
                     lambda s, n: D.add_internal(s, n, [[20, 30], [80, 30]], mirror=False)):
            sp, names = self.group()
            D.move_piece(sp, names[0], deg=20.0)
            new = D.edit_copy(sp, {names[1]})
            edit(new, names[1])
            CL.sync(new, sp, strict=True)
            self.assertAlmostEqual(D.axis_angle(D.piece(new, names[0])), 20.0, places=3)
            self.assertIsNotNone(D.self_mirror_map(D.piece(new, names[0])))
            self.assertEqual(new['clones'][0]['members'], names)

    def test_the_center_line_never_decides_whether_two_are_one_shape(self):
        """The aids of editing are passed on, whatever they were: the group lives (2026-12-25)."""
        sp, names = self.group()
        for n in names:
            D.symmetric_edit(D.piece(sp, n))
        D.piece(sp, names[1])['mirror_axis'][0] += 5.0
        D.piece(sp, names[2]).pop('mirror_edit')
        self.assertEqual(CL.apart(sp), [])
        sp = self.edit(sp, names[0], 2, (15., 5.))
        self.assertEqual(sp['clones'][0]['members'], names)
        for m in names[1:]:
            rt = CL.same_shape(D.piece(sp, names[0]), D.piece(sp, m))
            self.assertTrue(CL.same_aids(D.piece(sp, names[0]), D.piece(sp, m), *rt))

    def test_the_symmetric_edit_switch_alone_is_passed_on(self):
        sp, names = self.group()
        D.move_piece(sp, names[2], deg=40.0)
        for on in (False, True):
            new = copy.deepcopy(sp)
            D.piece(new, names[1])['mirror_edit'] = on
            changed, said = CL.sync(new, sp, strict=True)
            self.assertEqual((set(changed), said), ({names[0], names[2]}, []))
            self.assertEqual([bool(D.piece(new, n).get('mirror_edit')) for n in names], [on] * 3)
            sp = new
        self.assertIsNotNone(D.self_mirror_map(D.piece(sp, names[2])))
        new = copy.deepcopy(sp)                           # all three at once, as the button does: no refusal
        for n in names:
            D.piece(new, n).pop('mirror_edit')
        self.assertEqual(CL.sync(new, sp, strict=True), ([], []))

    def test_switched_off_and_on_again_a_turned_clone_keeps_its_slant(self):
        sp, names = self.group()
        D.move_piece(sp, names[2], deg=40.0)
        for n, on in ((names[0], False), (names[2], True)):
            new = copy.deepcopy(sp)
            D.piece(new, n)['mirror_edit'] = on
            CL.sync(new, sp, strict=True)
            sp = new
            self.assertIsNotNone(D.self_mirror_map(D.piece(sp, names[2])))


class Follow(unittest.TestCase):
    def test_a_corner_moved_on_one_moves_on_the_other_and_its_seam_end_follows(self):
        sp, b = pattern()
        c = 1                                            # the corner at (200, 0): the bottom edge's end
        after(sp, lambda s: D.move_corners(s, 'A', {c: (60.0, 0.0)}))
        P = np.asarray(D.piece(sp, b)['edges'][1]['pts'][0], float) - np.asarray(D.piece(sp, b)['edges'][0]['pts'][0])
        np.testing.assert_allclose(P, [260.0, 0.0], atol=1e-3)
        self.assertEqual(side(sp, 'U1'), side(sp, 'U2'))      # the same rule on both: 100 mm kept from the fixed end
        self.assertIsNotNone(CL.same_shape(D.piece(sp, 'A'), D.piece(sp, b)))

    def test_either_member_can_be_edited(self):
        sp, b = pattern()
        c = 2
        after(sp, lambda s: D.move_corners(s, b, {c: (0.0, 40.0)}))
        self.assertIsNotNone(CL.same_shape(D.piece(sp, 'A'), D.piece(sp, b)))
        self.assertAlmostEqual(float(np.asarray(D.piece(sp, 'A')['edges'][2]['pts'][0])[1]), 140.0, places=3)

    def test_a_split_edge_comes_with_its_new_id_and_the_seam_ends_restated(self):
        sp, b = pattern()
        e = D.piece(sp, 'A')['edges'][0]['id']
        after(sp, lambda s: D.split_edge(s, 'A', e, 0.25))
        self.assertEqual([x['id'] for x in D.piece(sp, 'A')['edges']], [x['id'] for x in D.piece(sp, b)['edges']])
        self.assertEqual(side(sp, 'U1'), side(sp, 'U2'))

    def test_moving_or_turning_a_member_is_not_an_edit(self):
        sp, b = pattern()
        before = S.dumps(sp)
        after(sp, lambda s: D.move_piece(s, b, deg=37.0, shift=(120.0, -40.0)))
        self.assertEqual(S.dumps(sp).replace(' ', '').count('"A"'), before.replace(' ', '').count('"A"'))
        self.assertEqual(D.piece(sp, 'A'), D.piece(S.loads(before), 'A'))
        # and an edit after the turn reaches the other turned the same way
        c = 1
        after(sp, lambda s: D.move_corners(s, 'A', {c: (60.0, 0.0)}))
        self.assertIsNotNone(CL.same_shape(D.piece(sp, 'A'), D.piece(sp, b)))

    def test_internal_lines_follow(self):
        sp, b = pattern()
        lid = D.piece(sp, 'A')['internals'][0]['id']
        after(sp, lambda s: D.move_internal(s, 'A', lid, 'all', (0.0, 20.0)))
        self.assertIsNotNone(CL.same_shape(D.piece(sp, 'A'), D.piece(sp, b)))
        self.assertAlmostEqual(float(np.asarray(D.internal(D.piece(sp, b), lid)['pts'])[0][1]
                                     - np.asarray(D.piece(sp, b)['edges'][0]['pts'][0])[1]), 50.0, places=3)

    def test_sync_twice_changes_nothing(self):
        sp, b = pattern()
        c = 1
        after(sp, lambda s: D.move_corners(s, 'A', {c: (13.0, 7.0)}))
        once = S.dumps(sp)
        CL.sync(sp, copy.deepcopy(sp))
        CL.sync(sp, S.loads(once))
        self.assertEqual(S.dumps(sp), once)

    def test_many_edits_do_not_drift(self):
        sp, b = pattern()
        D.move_piece(sp, b, deg=23.0)
        c = 2
        for k in range(60):
            after(sp, lambda s: D.move_corners(s, 'A', {c: (0.5 if k % 2 else -0.5, 0.25)}))
        pa, pb = D.piece(sp, 'A'), D.piece(sp, b)
        self.assertIsNotNone(CL.same_shape(pa, pb))
        A, B = CL._frame(pa)[1], CL._frame(pb)[1]
        self.assertLess(CL.fit(A, B)[2], 1e-3)

    def test_the_same_edit_on_the_clone_directly_gives_the_same_ends(self):
        """Fable 12/19 (completion 1): the original edited and synced against the clone unlinked and edited itself."""
        for edit in ('corner', 'split', 'edge'):
            sp, b = pattern()
            lone = copy.deepcopy(sp)
            CL.unlink(lone, b)
            ea, eb = (D.piece(x, n)['edges'][0]['id'] for x, n in ((sp, 'A'), (lone, b)))
            ca = 1

            def run(s, n):
                if edit == 'corner':
                    D.move_corners(s, n, {ca: (35.0, 10.0)})
                elif edit == 'split':
                    D.split_edge(s, n, ea, 0.7)
                else:
                    D.move_edge(s, n, ea, (0.0, -15.0))
            after(sp, lambda s: run(s, 'A'))
            run(lone, b)
            for x, y in zip(side(sp, 'U2'), side(lone, 'U2')):
                self.assertEqual(x[0], y[0], edit)
                self.assertAlmostEqual(x[1], y[1], places=5, msg=edit)


class Group(unittest.TestCase):
    def test_delete_rename_unlink_and_cut(self):
        sp, b = pattern()
        refs.rename_pieces(sp, {b: 'Copy'})
        self.assertEqual(CL.siblings(sp, 'A'), ['Copy'])
        D.delete_piece(sp, 'Copy')
        self.assertNotIn('clones', sp)
        sp, b = pattern()
        CL.unlink(sp, b)
        self.assertNotIn('clones', sp)
        sp, b = pattern()
        from ac9_cloth_sim.core import cut as C
        lid = D.add_internal(sp, 'A', [[180, 0], [180, 100]], mirror=False)
        C.cut(sp, 'A', lid)
        self.assertNotIn('clones', sp)

    def test_an_edit_of_a_group_of_different_shapes_is_refused_and_the_link_stays(self):
        sp, b = pattern()
        D.piece(sp, b)['edges'][1]['pts'][0][0] += 30.0      # edited by an older version: no group knows
        self.assertEqual(CL.apart(sp), [(b, 'A')])
        for n in ('A', b):
            new = copy.deepcopy(sp)
            D.move_corners(new, n, {2: (5.0, 5.0)})
            with self.assertRaises(CL.Refused):
                CL.sync(new, sp, strict=True)
        shape = copy.deepcopy(D.piece(new, 'A')['edges'])     # the last net: left as they are, said, still linked
        changed, said = CL.sync(new, sp)
        self.assertEqual((changed, len(said)), ([], 1))
        self.assertEqual((new['clones'][0]['members'], D.piece(new, 'A')['edges']), (['A', b], shape))
        new = copy.deepcopy(sp)                               # moving one, another piece edited: not in the way
        D.move_piece(new, b, shift=(10.0, 0.0))
        D.move_corners(new, 'S1', {2: (5.0, 5.0)})
        self.assertEqual(CL.sync(new, sp, strict=True), ([], []))
        CL.unlink(new, b)
        self.assertNotIn('clones', new)

    def test_a_deleted_member_leaves(self):
        sp, b = pattern()
        sp['clones'][0]['members'].append('Nobody')
        CL.sync(sp, copy.deepcopy(sp))
        self.assertEqual(sp['clones'][0]['members'], ['A', b])

    def test_a_dart_a_slash_and_an_extension_refuse(self):
        sp, b = pattern()
        from ac9_cloth_sim.core import dart as DT, spread as SPR
        e = D.piece(sp, 'A')['edges'][2]['id']
        with self.assertRaises(ValueError):
            DT.add_dart(sp, 'A', e, 0.5)
        lid = D.piece(sp, b)['internals'][0]['id']
        with self.assertRaises(ValueError):
            SPR.spread(sp, b, lid, 10.0)

    def test_a_duplicate_of_a_clone_is_no_clone(self):
        sp, b = pattern()
        made, _ = D.duplicate_group(sp, ['A'])
        self.assertIsNone(CL.group_of(sp, made['A']))
        self.assertEqual(len(sp['clones']), 1)


def with_line_seams():
    """pattern(), each member's internal line sewn (0.2 .. 0.8 of its length) to its strip."""
    sp, b = pattern()
    for n, sid in (('A', 'L1'), (b, 'L2')):
        lid = D.piece(sp, n)['internals'][0]['id']
        se = D.piece(sp, 'S' + sid[-1])['edges'][0]['id']
        sp['seams'].append({'id': sid, 'a': {'piece': n, 'line': lid, 'from': 0.2, 'to': 0.8, 'dir': 1},
                            'b': {'piece': 'S' + sid[-1], 'from': [se, 0.0], 'to': [se, 0.5], 'dir': 1},
                            'source': 'user'})
    return sp, b


class Review(unittest.TestCase):
    """The six the implementation review found (2026-12-19)."""

    def test_two_members_edited_in_one_edit_are_refused(self):
        sp, b = pattern()
        before = copy.deepcopy(sp)
        D.move_corners(sp, 'A', {1: (60.0, 0.0)})
        D.move_corners(sp, b, {1: (60.0, 0.0)})
        with self.assertRaises(CL.Refused):
            CL.sync(sp, before, strict=True)

    def test_a_cut_leaves_the_clone_and_its_seams_alone(self):
        for x in (50, 180):
            sp, b = pattern()
            want = side(sp, 'U2')
            o = np.asarray(D.piece(sp, 'A')['edges'][0]['pts'][0], float)
            lid = D.add_internal(sp, 'A', (o + [[x, 0], [x, 100]]).tolist(), mirror=False)
            if x == 50:
                D.delete_internal(sp, 'A', D.piece(sp, 'A')['internals'][0]['id'])
            after(sp, lambda s: C.cut(s, 'A', lid))
            self.assertEqual(side(sp, 'U2'), want, x)
            self.assertNotIn('clones', sp)
            self.assertEqual(S.check(sp), [], x)

    def test_a_line_a_clone_holds_a_seam_on_is_not_reshaped_or_removed(self):
        for edit in (lambda s: D.delete_internal(s, 'A', D.piece(s, 'A')['internals'][0]['id']),
                     lambda s: IL.move_node(s, 'A', D.piece(s, 'A')['internals'][0]['id'], 1, (60.0, 0.0))):
            sp, b = with_line_seams()
            before = copy.deepcopy(sp)
            edit(sp)
            with self.assertRaises(CL.Refused):
                CL.sync(sp, before, strict=True)

    def test_a_clones_zipper_and_button_follow(self):
        sp, b = pattern()
        eb = [e['id'] for e in D.piece(sp, b)['edges']]
        es = [e['id'] for e in D.piece(sp, 'S2')['edges']]
        sp['zippers'] = [{'id': 'Z1', 'a': {'piece': b, 'edges': [eb[1]]}, 'b': {'piece': 'S2', 'edges': [es[0]]},
                          'closed': 1.0, 'pitch': 5.0, 'style': ''}]
        with self.assertRaises(ValueError):            # as the clone itself refuses it
            D.join_at_corner(copy.deepcopy(sp), 'A', 1)
        sp['zippers'][0]['a']['edges'] = [eb[0]]
        after(sp, lambda s: D.split_edge(s, 'A', D.piece(s, 'A')['edges'][0]['id'], 0.5))
        self.assertEqual(len(sp['zippers'][0]['a']['edges']), 2)
        sp, b = pattern()
        c = np.asarray(D.piece(sp, b)['edges'][0]['pts'][0], float)
        sp['buttons'] = [{'id': 'B1', 'piece': b, 'pt': (c + [190, 50]).tolist()}]
        after(sp, lambda s: D.scale_piece(s, 'A', 0.5))
        P = np.asarray(D.corners(D.piece(sp, b)), float)
        q = np.asarray(sp['buttons'][0]['pt'], float)
        self.assertTrue((q >= P.min(0) - 1e-6).all() and (q <= P.max(0) + 1e-6).all(), (q, P.min(0), P.max(0)))

    def test_the_spec_before_the_edit_is_not_written(self):
        sp, b = pattern()
        old = copy.deepcopy(D.piece(sp, b))
        work = D.edit_copy(sp, ['A'])
        D.move_corners(work, 'A', {1: (60.0, 0.0)})
        CL.sync(work, sp, strict=True)
        self.assertEqual(D.piece(sp, b), old)
        self.assertIsNotNone(CL.same_shape(D.piece(work, 'A'), D.piece(work, b)))

    def test_whichever_member_moves_to_another_item_the_others_stay_linked(self):
        for k in range(3):
            sp, b = pattern()
            names = ['A', b, CL.clone(sp, ['A'])[0]['A']]
            new = copy.deepcopy(sp)
            D.piece(new, names[k])['garment'] = 'other'
            changed, said = CL.sync(new, sp, strict=True)
            rest = [n for n in names if n != names[k]]
            self.assertEqual((changed, len(said), new['clones'][0]['members']), ([], 1, rest))
            self.assertIn(names[k] + ':', str(said[0]))
        for k in range(3):                                    # a drawn pattern's first split: all get an item
            new = copy.deepcopy(sp)
            for n in names:
                D.piece(new, n)['garment'] = 'G2' if n == names[k] else 'G1'
            CL.sync(new, sp, strict=True)
            self.assertEqual(new['clones'][0]['members'], [n for n in names if n != names[k]])
        new = copy.deepcopy(sp)                               # all of them moved together: still linked
        for n in names:
            D.piece(new, n)['garment'] = 'other'
        self.assertEqual((CL.sync(new, sp, strict=True), new['clones'][0]['members']), (([], []), names))

    def test_a_member_moved_to_another_item_leaves_before_taking_a_shape(self):
        sp, b = pattern()
        D.piece(sp, b)['garment'] = 'other'
        old = copy.deepcopy(D.piece(sp, b)['edges'])
        after(sp, lambda s: D.move_corners(s, 'A', {1: (60.0, 0.0)}))
        self.assertEqual(D.piece(sp, b)['edges'], old)
        self.assertNotIn('clones', sp)


if __name__ == '__main__':
    unittest.main()
