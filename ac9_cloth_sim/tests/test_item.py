# SPDX-License-Identifier: GPL-3.0-or-later
"""core/item.py: a way in adds an AC9 Item to the pattern that is there (DECISIONS cloth-sim-one-pattern-per-scene).
The same BOM added twice keeps both pairs; what the pieces already there read (fabric, look, pair, items) does not
change; each BOM source updates its own seams under the BOM's piece names (Fable review 2026-12-17).

Run: python -m unittest ac9_cloth_sim.tests.test_item
"""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ac9_cloth_sim.core import bom_drape as BD, bom_to_spec as B2S, draft as D, fabric as FA, item as I  # noqa: E402
from ac9_cloth_sim.core import look as LK, spec as S  # noqa: E402
from ac9_cloth_sim.tests import test_bom_drape as TB  # noqa: E402


def bom_spec(xml, pair=True):
    sp, _ = B2S.convert(xml)
    B2S.rebuild_seams(sp, None, xml)
    if pair:                                                 # A and B as a mirrored pair (not as the BOM says)
        for pc, m in zip(sp['pieces'][:2], (False, True)):
            pc['family'], pc['mirrored'] = 'FAM', m
    return sp


def drawn(name='Drawn'):
    sp = S.new_spec(name)
    D.add_polygon(sp, [[0, 0], [200, 0], [200, 200], [0, 200]], name='Square')
    return sp


def reads(spec, names):
    """What the pieces names read from the pattern as a whole."""
    return {n: (FA.piece_fabric(spec, n) or FA.default_fabric(spec))['weight_gsm'] for n in names}, \
        {n: LK.resolved(spec, n) for n in names}, [t for t in S.twins(spec) if set(t) <= set(names)]


class Listed(unittest.TestCase):
    """Lists > Items: by item, then by the name shown, its numbers as numbers."""
    def test_by_item_then_by_name(self):
        sp = drawn()
        for _ in range(4):
            D.add_polygon(sp, [[0, 0], [9, 0], [9, 9]], name='x')
        for pc, label in zip(sp['pieces'], ('Side 10', 'side 2', 'Back', 'Rect.001', 'Rect')):
            pc['label'] = label
        n = [pc['name'] for pc in sp['pieces']]
        self.assertEqual(I.listed(sp), [(None, [n[2], n[4], n[3], n[1], n[0]])])     # saved with no item: no head
        I.normalize(sp)
        self.assertEqual(I.listed(sp), [(sp['garments'][0]['id'], [n[2], n[4], n[3], n[1], n[0]])])      # one: its head
        gid = I.new_item(sp, 'Skirt')
        first = sp['pieces'][0]['garment']
        self.assertEqual(I.listed(sp), [(first, [n[2], n[4], n[3], n[1], n[0]]), (gid, [])])
        I.move_to(sp, {n[3], n[0]}, gid)
        self.assertEqual(I.listed(sp), [(first, [n[2], n[4], n[1]]), (gid, [n[3], n[0]])])
        with self.assertRaises(ValueError):
            I.remove_empty(sp, gid)
        self.assertEqual([pc['name'] for pc in sp['pieces']], n)                     # the pattern's order is kept
        empty = I.normalize(S.new_spec('Item'))                                      # New with no pattern yet
        self.assertEqual(I.listed(empty), [(empty['garments'][0]['id'], [])])


class Add(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.xml = TB.write_bom(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_same_bom_twice_keeps_both_pairs(self):
        sp = bom_spec(self.xml)
        names, items = I.add(sp, bom_spec(self.xml))
        self.assertEqual(names, {'A': 'A.001', 'B': 'B.001', 'C': 'C.001', 'D': 'D.001'})
        self.assertEqual(S.twins(sp), [('A', 'B'), ('A.001', 'B.001')])     # before: four of one family, none
        self.assertEqual(len(items), 3)
        self.assertEqual(len({g['id'] for g in sp['garments']}), 6)
        self.assertEqual(set(sp['sources']), {'src1', 'src2'})
        self.assertEqual({pc['bom']['src'] for pc in sp['pieces'] if pc['name'].endswith('.001')}, {'src2'})
        self.assertEqual(S.check(sp), [])

    def test_added_to_the_right(self):
        sp = bom_spec(self.xml)
        right = max(p[0] for pc in sp['pieces'] for e in pc['edges'] for p in e['pts'])
        names, _ = I.add(sp, drawn())
        left = min(p[0] for e in D.piece(sp, names['Square'])['edges'] for p in e['pts'])
        self.assertAlmostEqual(left, right + I.GAP_MM)

    def test_what_the_pieces_there_read_does_not_change(self):
        sp = drawn('Mine')
        sp['default_look'] = {'material': 'Blue', 'uid': 'u1'}
        before = reads(sp, ['Square'])
        other = bom_spec(self.xml)
        other['fabrics'][0]['weight_gsm'] = 333.0                 # its own default, heavier
        other['default_look'] = {'material': 'Red', 'uid': 'u2'}
        names, _ = I.add(sp, other)
        self.assertEqual(reads(sp, ['Square']), before)
        self.assertEqual(LK.resolved(sp, names['A'])['material'], 'Red')     # the added keep their own look
        self.assertEqual(FA.piece_fabric(sp, names['A'])['weight_gsm'], 333.0)  # and their own fabric
        self.assertEqual(sp['default_look']['material'], 'Blue')

    def test_default_item_names_follow_the_new_ids(self):
        sp = bom_spec(self.xml)
        I.add(sp, bom_spec(self.xml))
        named = {g['id']: g['name'] for g in sp['garments']}
        self.assertEqual(named['G1'], 'Item 1')
        self.assertEqual(named['G4'], 'Item 4')

    def test_a_drawn_pattern_becomes_one_item(self):
        sp = drawn()
        I.add(sp, drawn('Other'))
        self.assertEqual([g['name'] for g in sp['garments']], ['Drawn', 'Other'])
        self.assertEqual([pc['garment'] for pc in sp['pieces']], ['G1', 'G2'])

    def test_one_item_s_declared_closure_keeps_the_other_s_guess(self):
        from ac9_cloth_sim.core import roles as RO

        def shirt(name):
            sp = S.new_spec(name)
            for n, x in (('L', 0), ('R', 300)):
                D.add_polygon(sp, [[x, 0], [x + 50, 0], [x + 50, 300], [x, 300]], name=n)
                D.piece(sp, n)['role'] = 'placket'
            ea, eb = (D.piece(sp, n)['edges'][0]['id'] for n in 'LR')
            sp['seams'] = [{'id': 'S1', 'a': {'piece': 'L', 'from': [ea, 0], 'to': [ea, 1], 'dir': 1},
                            'b': {'piece': 'R', 'from': [eb, 0], 'to': [eb, 1], 'dir': -1}, 'source': 'user'}]
            return sp
        sp = shirt('Guessed')
        self.assertEqual(RO.closures(sp, ['L', 'R']), [['L', 'R']])
        other = shirt('Declared')
        other['closures'] = [['L', 'R']]
        names, _ = I.add(sp, other)
        everyone = [pc['name'] for pc in sp['pieces']]
        self.assertEqual(sorted(sorted(c) for c in RO.closures(sp, everyone)),
                         [['L', 'R'], sorted([names['L'], names['R']])])

    def test_a_piece_drawn_after_joins_the_last_drawn_item(self):
        sp = drawn()
        I.add(sp, drawn('Other'))
        n = D.add_polygon(sp, [[0, 500], [50, 500], [50, 550]])
        self.assertEqual(D.piece(sp, n)['garment'], 'G2')
        gid = I.new_item(sp, 'Bag')
        n = D.add_polygon(sp, [[0, 600], [50, 600], [50, 650]])
        self.assertEqual(D.piece(sp, n)['garment'], gid)
        sp2 = bom_spec(self.xml)
        I.add(sp2, bom_spec(self.xml))
        n = D.add_polygon(sp2, [[0, 600], [50, 600], [50, 650]])
        self.assertNotIn('garment', D.piece(sp2, n))         # after a BOM's items: unsorted

    def test_a_pattern_never_added_to_draws_as_before(self):
        sp = drawn()
        n = D.add_polygon(sp, [[0, 500], [50, 500], [50, 550]])
        self.assertNotIn('garment', D.piece(sp, n))

    def test_move_to_changes_membership_only(self):
        sp = drawn()
        I.add(sp, drawn('Other'))
        gid = I.new_item(sp, 'Bag')
        before = copy.deepcopy(sp)
        moved = [pc['name'] for pc in sp['pieces'] if pc.get('garment') == 'G2']
        changed = I.move_to(sp, moved, gid)
        self.assertEqual(changed, {gid})                       # G2 was a person's item: it stays, empty
        self.assertEqual([g['id'] for g in sp['garments']], [g['id'] for g in before['garments']])
        for a, b in zip(before['pieces'], sp['pieces']):
            a = dict(a, garment=b.get('garment'))
            self.assertEqual(a, b)                              # nothing but the item changed
        self.assertEqual({k: v for k, v in sp.items() if k not in ('pieces',)},
                         {k: v for k, v in before.items() if k not in ('pieces',)})

    def test_move_to_drops_a_bom_item_it_empties(self):
        sp = bom_spec(self.xml, pair=False)
        I.add(sp, drawn())
        gid = I.new_item(sp, 'Mine')
        g0 = sp['pieces'][0]['garment']
        names = [pc['name'] for pc in sp['pieces'] if pc.get('garment') == g0]
        I.move_to(sp, names, gid)
        self.assertNotIn(g0, [g['id'] for g in sp['garments']])

    def test_emptied_bom_row_goes_in_a_spec_never_added_to(self):
        sp = bom_spec(self.xml, pair=False)
        self.assertNotIn('sources', sp)
        rows = [g for g in sp['garments'] if g.get('source') == 'bom']
        a, b = rows[0]['id'], rows[1]['id']
        names = [pc['name'] for pc in sp['pieces'] if pc.get('garment') == a]
        I.move_to(sp, names, b)
        self.assertNotIn(a, [g['id'] for g in sp['garments']])

    def test_groups_put_a_bom_single_alone_and_keep_an_empty_hand_made_item(self):
        sp = bom_spec(self.xml, pair=False)
        I.add(sp, drawn())
        gid = I.new_item(sp, 'Empty')
        rows, alone = I.groups(sp)
        ids = [g for g, _ in rows]
        self.assertIn(gid, ids)
        self.assertEqual(dict(rows)[gid], [])
        single = {ns[0] for g, ns in B2S.garment_pieces(sp).items()
                  if len(ns) == 1 and not I.made_by_hand(sp, next(x for x in sp['garments'] if x['id'] == g))}
        self.assertTrue(single)
        self.assertEqual(set(alone), single)
        self.assertFalse(set(alone) & {n for _, ns in rows for n in ns})


class OneSourceAtATime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.xml = TB.write_bom(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def twice(self):
        sp = bom_spec(self.xml, pair=False)
        I.add(sp, bom_spec(self.xml, pair=False))
        return sp

    def test_update_seams_of_the_second_copy(self):
        sp = self.twice()
        first = [s for s in sp['seams'] if not s['a']['piece'].endswith('.001')]
        out, rep = I.on_source(sp, 'src2', B2S.refresh_seams)      # its pieces read under the BOM's names
        self.assertTrue(rep and 'BOM seams' in rep[0], rep)
        self.assertEqual([s for s in out['seams'] if not s['a']['piece'].endswith('.001')], first)
        self.assertEqual(sorted((s['a']['piece'], s['b']['piece']) for s in out['seams']
                                if s['a']['piece'].endswith('.001')),
                         [('A.001', 'B.001'), ('D.001', 'D.001'), ('D.001', 'D.001')])
        self.assertEqual(len({s['id'] for s in out['seams']}), len(out['seams']))
        self.assertEqual(S.check(out), [])

    def test_a_drape_reaches_its_own_source_only(self):
        sp = self.twice()
        fresh, _ = B2S.convert(self.xml)
        drape, _ = BD.resolve(fresh, [TB.drape_mesh()], 'drape.fbx')
        out, _ = I.on_source(sp, 'src2', lambda v: B2S.apply_drape(v, drape))
        self.assertTrue(out['sources']['src2'].get('drape'))
        self.assertFalse(out['sources']['src1'].get('drape'))
        self.assertFalse(out['source'].get('drape'))               # the first source as an older add-on reads it
        self.assertEqual(S.check(out), [])

    def test_the_first_source_writes_back_to_source(self):
        sp = self.twice()
        fresh, _ = B2S.convert(self.xml)
        drape, _ = BD.resolve(fresh, [TB.drape_mesh()], 'drape.fbx')
        out, _ = I.on_source(sp, 'src1', lambda v: B2S.apply_drape(v, drape))
        self.assertTrue(out['source'].get('drape'))
        self.assertEqual(out['source'], out['sources']['src1'])

    def test_a_drape_takes_bom_pieces_out_of_a_hand_made_item_and_says_so(self):
        """Add FBX (apply_drape) regroups the pieces the drape holds, also ones a person moved into an item of their
        own: the item says so, and its row stays even when it is left empty (a hand-made row is kept empty)."""
        sp = self.twice()
        gid = I.new_item(sp, 'Mine')
        moved = I.source_pieces(sp, 'src2')
        I.move_to(sp, moved, gid)
        fresh, _ = B2S.convert(self.xml)
        drape, _ = BD.resolve(fresh, [TB.drape_mesh()], 'drape.fbx')
        out, rep = I.on_source(sp, 'src2', lambda v: B2S.apply_drape(v, drape))
        self.assertIn(gid, [g['id'] for g in out['garments']])
        left = [pc['name'] for pc in out['pieces'] if pc.get('garment') == gid]
        self.assertLess(len(left), len(moved))                  # the drape took some back
        self.assertTrue(any(gid in line for line in rep or []), rep)
        self.assertEqual({pc['name'] for pc in out['pieces']}, {pc['name'] for pc in sp['pieces']})
        self.assertEqual(S.check(out), [])

    def test_an_emptied_hand_made_item_stays_after_update_seams(self):
        sp = self.twice()
        gid = I.new_item(sp, 'Mine')
        held = [pc['name'] for pc in sp['pieces'] if pc.get('bom', {}).get('src') == 'src2'
                and pc['bom']['idx'] in (0, 1, 2)]                    # the pieces the test drape holds
        I.move_to(sp, held, gid)
        out, _ = I.on_source(sp, 'src2', lambda v: B2S.apply_drape(v, BD.resolve(
            B2S.convert(self.xml)[0], [TB.drape_mesh()], 'drape.fbx')[0]))
        self.assertEqual([pc for pc in out['pieces'] if pc.get('garment') == gid], [])     # emptied
        self.assertIn(gid, [g['id'] for g in out['garments']])
        out2, _ = I.on_source(out, 'src2', B2S.refresh_seams)
        self.assertIn(gid, [g['id'] for g in out2['garments']])

    def test_input_is_not_changed(self):
        sp = self.twice()
        before = copy.deepcopy(sp)
        I.on_source(sp, 'src2', B2S.refresh_seams)
        self.assertEqual(sp, before)

    def test_rows_keep_their_order_and_drawn_pieces_their_item(self):
        sp = self.twice()
        gid = I.new_item(sp, 'Bag')
        out, _ = I.on_source(sp, 'src2', B2S.refresh_seams)
        self.assertEqual([g['id'] for g in out['garments']], [g['id'] for g in sp['garments']])
        self.assertEqual(D.drawn_item(out), gid)
        self.assertIsNone(D.drawn_item(self.twice()))      # after a BOM's items: unsorted

    def test_a_button_holed_on_another_source_stays(self):
        sp = self.twice()
        n = D.add_polygon(sp, [[0, -500], [100, -500], [100, -400], [0, -400]], name='Hand')
        a = next(pc['name'] for pc in sp['pieces'] if pc.get('bom', {}).get('src') == 'src2')
        btn = {'id': 'B1', 'piece': a, 'at': [0.5, 0.5], 'hole': {'piece': n, 'at': [0.5, 0.5]}, 'fastened': True}
        sp['buttons'] = [btn]
        out, _ = I.on_source(sp, 'src2', B2S.refresh_seams)
        self.assertEqual(out['buttons'], [btn])

    def test_an_old_bom_split_on_add_keeps_its_seams_on_a_partial_rebuild(self):
        sp, _ = B2S.convert(self.xml)
        sp['seams'], _ = B2S.seams_from_bom(sp, self.xml)          # read before items: no bom.garment
        sp.pop('garments', None)
        for pc in sp['pieces']:
            pc.pop('garment', None)
        n = len(sp['seams'])
        I.add(sp, drawn())
        bom = [sm for sm in sp['seams'] if sm.get('source') == 'bom']
        self.assertEqual(len(bom), n)
        self.assertTrue(all((sm.get('bom') or {}).get('garment') for sm in bom))
        gid = sp['pieces'][0]['garment']
        out, _ = I.on_source(sp, 'src1', lambda v: B2S.rebuild_seams(v, [gid], self.xml))
        self.assertEqual(len([sm for sm in out['seams'] if sm.get('source') == 'bom']), n)

    def test_declared_no_closure_stays_declared_after_add(self):
        from ac9_cloth_sim.core import roles as RO
        sp = S.new_spec('Declared none')
        for nm, x in (('L', 0), ('R', 300)):
            D.add_polygon(sp, [[x, 0], [x + 50, 0], [x + 50, 300], [x, 300]], name=nm)
            D.piece(sp, nm)['role'] = 'placket'
        ea, eb = (D.piece(sp, nm)['edges'][0]['id'] for nm in 'LR')
        sp['seams'] = [{'id': 'S1', 'a': {'piece': 'L', 'from': [ea, 0], 'to': [ea, 1], 'dir': 1},
                        'b': {'piece': 'R', 'from': [eb, 0], 'to': [eb, 1], 'dir': -1}, 'source': 'user'}]
        sp['closures'] = []
        self.assertEqual(RO.closures(sp, ['L', 'R']), [])
        I.add(sp, drawn())
        self.assertEqual(RO.closures(sp, ['L', 'R']), [])


if __name__ == '__main__':
    unittest.main()
