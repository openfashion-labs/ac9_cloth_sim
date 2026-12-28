# SPDX-License-Identifier: GPL-3.0-or-later
"""A guide's part, number and side (core/guide_kind.ident, user 2026-12-24, no bpy): what an item preset finds the same
guide of another body by.

- A spec without the attributes reads as before; the six are number 1 of their part and carry nothing.
- Numbers: the first free one of the part and the side (of 'other': of the name); one in use is exchanged, a pair
  together, never one of the six; no two guides are ever the same one.

Run: python tests/test_guide_part.py"""
import importlib.util
import itertools
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location('guide_kind_part', ROOT / 'core' / 'guide_kind.py')
GK = importlib.util.module_from_spec(_s)
_s.loader.exec_module(GK)


def pair(gs, shown, part, no):
    k = [GK.key_of(shown, no, s, gs) for s in 'LR']
    for key, s, other in zip(k, 'LR', reversed(k)):
        gs[key] = GK.labeled({'kind': 'custom', 'side': s, 'mirror': other}, key, shown, part, no)
    return k


def single(gs, shown, part, no, side=''):
    key = GK.key_of(shown, no, side, gs)
    gs[key] = GK.labeled({'kind': 'custom', 'side': side}, key, shown, part, no)
    return key


def apply(gs, name, no):
    new = GK.renumber(gs, name, no)
    GK.relabel(gs, {k: (GK.shown_name(k, gs[k]), GK.part(k, gs[k]), n) for k, n in new.items()})


class Part(unittest.TestCase):
    def unique(self, gs):
        ids = [GK.ident(k, g) for k, g in gs.items()]
        self.assertEqual(len(ids), len(set(ids)), ids)
        for k in gs:
            p = GK.partner(gs, k)
            if p:
                self.assertEqual(GK.partner(gs, p), k)
                self.assertEqual(GK.ident(k, gs[k])[:3], GK.ident(p, gs[p])[:3])

    def test_read_as_before(self):
        self.assertEqual([GK.ident(k) for k in GK.AUTO],
                         [('torso', '', 1, ''), ('neck', '', 1, ''), ('arm', '', 1, 'L'), ('arm', '', 1, 'R'),
                          ('leg', '', 1, 'L'), ('leg', '', 1, 'R')])
        self.assertEqual(GK.ident('Guide.001', {'kind': 'custom'}), ('other', 'Guide.001', 1, ''))
        self.assertEqual(GK.ident('Bag_L', {'kind': 'custom', 'side': 'L'}), ('other', 'Bag', 1, 'L'))
        self.assertEqual(GK.ident('Bag_L', {'kind': 'custom'}), ('other', 'Bag_L', 1, ''))     # a name says no side
        self.assertEqual(GK.ident('x', {'part': 'nose', 'part_no': 'a'}), ('other', 'x', 1, ''))
        g = {'kind': 'custom', 'side': 'L', 'r': 5}
        self.assertEqual(GK.labeled(g, 'Bag_L', 'Bag', 'other', 1), g)      # nothing written for the defaults

    def test_next_number(self):
        gs = {k: {} for k in GK.AUTO}
        self.assertEqual(GK.next_no(gs, 'arm', 'x', ('L', 'R')), 2)
        self.assertEqual(GK.next_no(gs, 'arm', 'x', ('',)), 1)              # no side: counted apart
        pair(gs, 'arm', 'arm', 2)
        pair(gs, 'arm', 'arm', 4)
        self.assertEqual(GK.next_no(gs, 'arm', 'x', ('L', 'R')), 3)
        single(gs, 'Spine', 'other', 1)
        self.assertEqual((GK.next_no(gs, 'other', 'Spine', ('',)), GK.next_no(gs, 'other', 'Bag', ('',))), (2, 1))
        self.assertEqual(GK.key_of('Spine', 2, '', gs), 'Spine_2')
        self.unique(gs)

    def test_exchange(self):
        gs = {k: {} for k in GK.AUTO}
        a = pair(gs, 'Wing', 'wing', 1)[0]
        pair(gs, 'Feather', 'wing', 2)
        gs[a]['mark'] = 1
        apply(gs, a, 2)
        self.unique(gs)
        self.assertEqual(GK.find(gs, ('wing', '', 1, 'L')), 'Feather_L')
        k = GK.find(gs, ['wing', '', 2, 'L'])
        self.assertEqual((k, gs[k]['mark'], gs[k]['mirror']), ('Wing_2_L', 1, 'Wing_2_R'))
        apply(gs, k, 7)                                                     # a free one: only this pair
        self.assertEqual(GK.find(gs, ('wing', '', 7, 'R')), 'Wing_7_R')
        pair(gs, 'arm', 'arm', 2)
        self.assertIsNone(GK.renumber(gs, 'arm_2_L', 1))                    # one of the six stays

    def test_exchange_never_makes_two_the_same(self):
        # singles set apart beside pairs, every one asked for every number
        for sides in itertools.product(('LR', 'L', 'R'), repeat=3):
            gs = {}
            for no, sd in enumerate(sides, 1):
                if sd == 'LR':
                    pair(gs, 'Wing', 'wing', no)
                else:
                    single(gs, 'Wing', 'wing', no, sd)
            single(gs, 'Lone', 'wing', 1, '')
            if sides[0] == 'L':
                single(gs, 'Wing', 'wing', 1, 'R')
            for k0 in list(gs):
                for no in (1, 2, 3, 5):
                    g2 = {k: dict(g) for k, g in gs.items()}
                    g2[k0]['mark'] = 1
                    apply(g2, k0, no)
                    self.unique(g2)
                    got = next(k for k, g in g2.items() if g.get('mark'))
                    self.assertEqual(GK.part_no(got, g2[got]), no)
                    self.assertEqual(len(g2), len(gs))

    def test_same_name_other_part(self):
        # the key is only a key: two of one name and number in different parts are told apart
        gs = {}
        single(gs, 'Guide', 'arm', 1)
        k = single(gs, 'Guide', 'wing', 1)
        self.assertEqual((k, GK.shown_name(k, gs[k])), ('Guide.001', 'Guide'))
        self.unique(gs)

    def test_body_default_and_garment(self):
        # a guide kept on the body that is the same one as the garment's own is left out, with its partner
        kept, mine = {}, {}
        pair(kept, 'Fin', 'wing', 1)
        single(kept, 'Tail', 'tail', 1)
        pair(mine, 'Wing', 'wing', 1)
        self.assertEqual(list(GK.without_same(kept, mine)), ['Tail'])
        one = {}
        single(one, 'Wing', 'wing', 1, 'L')         # one side alone: the kept pair goes whole, no half of it left
        self.assertEqual(list(GK.without_same(kept, one)), ['Tail'])


if __name__ == '__main__':
    unittest.main()
