"""Item presets (0.8.0, core/preset.py): save chosen pieces, add them back. Runs without Blender."""
import copy
import json
import unittest

from ac9_cloth_sim.core import arrays as AR, clones as CL, draft as D, item as IT, preset as P, spec as S


def rect(sp, name, x, y, w=100, h=50):
    D.add_polygon(sp, [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], name=name)


def pattern():
    """Front with its mirrored twin, a cuff and its clone, a scale arrayed 3x, and Back sewn to Front."""
    sp = S.new_spec('t')
    rect(sp, 'Front', 0, 0, 200, 300)
    D.mirror_copy(sp, 'Front')
    rect(sp, 'Back', 600, 0, 200, 300)
    rect(sp, 'Cuff', 0, 400)
    CL.clone(sp, ['Cuff'])
    rect(sp, 'Scale', 0, 600, 40, 30)
    AR.make(sp, 'Scale', (3, 1), ((60, 0), (0, 0)))
    ef, eb = D.piece(sp, 'Front')['edges'][1]['id'], D.piece(sp, 'Back')['edges'][3]['id']
    sp['seams'].append({'id': 'U1', 'a': {'piece': 'Front', 'from': [ef, 0.0], 'to': [ef, 1.0], 'dir': 1},
                        'b': {'piece': 'Back', 'from': [eb, 0.0], 'to': [eb, 1.0], 'dir': -1}, 'source': 'user'})
    sp['source'] = {'kind': 'bom', 'path': 'C:/somewhere/x.xml', 'drape': {'path': 'C:/somewhere/drape.fbx'}}
    sp['placement'] = {'Front': {'guide': 'torso', 'anchor': [0, 0]}, 'Cuff': {'guide': S.FLAT, 'anchor': [0, 0]}}
    sp['body'] = {'object': 'Body'}
    return IT.normalize(sp)                     # as a saved pattern is (0.8.0 items)


class Save(unittest.TestCase):
    def test_a_preset_is_the_spec_with_the_rest_deleted(self):
        sp = pattern()
        was = S.dumps(sp)
        keep = [p['name'] for p in sp['pieces'] if p['name'] != 'Back']
        pre, dropped = P.make(sp, keep)
        self.assertEqual(S.dumps(sp), was)                       # the pattern is not changed
        self.assertEqual(dropped.get('seams'), 1)                # the seam to Back stays behind
        lone = copy.deepcopy(sp)
        D.delete_piece(lone, 'Back')
        self.assertEqual(pre['pieces'], lone['pieces'])
        self.assertEqual(pre['seams'], lone['seams'])
        self.assertEqual(pre['clones'], lone['clones'])
        self.assertNotIn('body', pre)
        self.assertNotIn('C:/', P.dumps(pre))                    # no file path goes with it

    def test_text_round_trip_and_refusals(self):
        pre, _ = P.make(pattern(), ['Cuff'])
        back = P.loads(P.dumps(pre, '0.8.0'))
        self.assertEqual(back['pieces'], pre['pieces'])
        for bad in ('not json', json.dumps({'x': 1}), json.dumps({'ac9_preset': 99, 'spec': pre})):
            with self.assertRaises(ValueError):
                P.loads(bad)


class Start(unittest.TestCase):
    def test_starting_a_pattern_places_what_the_body_has_guides_for(self):
        pre, _ = P.make(pattern(), ['Front', 'Cuff'])
        rows = copy.deepcopy(pre['placement'])
        self.assertEqual(P.to_guides(rows, [], None, {}), (1, []))
        self.assertEqual(list(rows), ['Cuff'])                  # laid flat needs no guide
        self.assertEqual(P.to_guides(pre['placement'], [], None, {'torso': {}}), (0, []))
        self.assertEqual(pre['placement']['Front']['guide'], 'torso')


def four_arms(second, part='arm', name=None):
    """The six guides and a second pair, its keys second_L / second_R."""
    gs = {k: {} for k in ('torso', 'neck', 'arm_L', 'arm_R', 'leg_L', 'leg_R')}
    for sd, o in (('L', 'R'), ('R', 'L')):
        gs[f'{second}_{sd}'] = {'kind': 'custom', 'side': sd, 'mirror': f'{second}_{o}', 'part': part, 'part_no': 2,
                                'name': name or second}
    return gs


class Guides(unittest.TestCase):
    """A guide is found by its part, number and side (user 2026-12-24)."""
    def saved(self, gs, on):
        sp = pattern()
        sp['guides'] = gs
        sp['placement']['Front'] = {'guide': on, 'anchor': [0, 0], 'h': 5.0}
        sp['placement']['Back'] = {'guide': 'arm_L', 'anchor': [0, 0]}
        sp['seams'][0]['path'] = {'guide': on, 'side': 'under'}
        pre = P.loads(P.dumps(P.make(sp, ['Front', 'Back', 'Cuff'])[0]))
        return pre, pre.pop(P.IDS)

    def test_a_fourth_arm_of_another_name(self):
        pre, ids = self.saved(four_arms('Lower'), 'Lower_L')
        self.assertEqual(ids['Lower_L'], ['arm', '', 2, 'L'])
        there = four_arms('Extra')
        there['Lower_L'] = {'kind': 'custom', 'part': 'tail', 'name': 'Lower_L'}      # the same key, another guide
        self.assertEqual(P.to_guides(pre['placement'], pre['seams'], ids, there), (0, []))
        pl = pre['placement']
        self.assertEqual((pl['Front']['guide'], pl['Front']['h'], pl['Back']['guide'], pl['Cuff']['guide']),
                         ('Extra_L', 5.0, 'arm_L', S.FLAT))
        self.assertEqual(pre['seams'][0]['path'], {'guide': 'Extra_L', 'side': 'under'})

    def test_no_such_guide_is_told_and_nothing_near_is_taken(self):
        pre, ids = self.saved(four_arms('Lower'), 'Lower_L')
        six = {k: {} for k in ('torso', 'neck', 'arm_L', 'arm_R', 'leg_L', 'leg_R')}
        self.assertEqual(P.to_guides(pre['placement'], pre['seams'], ids, six), (1, [['arm', '', 2, 'L']]))
        self.assertEqual(sorted(pre['placement']), ['Back', 'Cuff'])
        self.assertEqual(pre['seams'][0]['path'], {'side': 'under'})

    def test_other_goes_by_its_name(self):
        pre, ids = self.saved(four_arms('k', 'other', 'Spine'), 'k_L')
        self.assertEqual(ids['k_L'], ['other', 'Spine', 2, 'L'])
        for name, left in (('Spine', 0), ('Bag', 1)):
            rows = copy.deepcopy(pre['placement'])
            self.assertEqual(P.to_guides(rows, [], ids, four_arms('m', 'other', name))[0], left)

    def test_a_preset_with_no_parts_goes_by_the_name(self):
        pre, _ids = self.saved(four_arms('Lower'), 'Lower_L')
        rows = copy.deepcopy(pre['placement'])
        self.assertEqual(P.to_guides(rows, [], None, four_arms('Lower')), (0, []))
        self.assertEqual(P.to_guides(rows, [], None, four_arms('Extra')), (1, []))


class Add(unittest.TestCase):
    def test_twice_into_a_pattern_keeps_it_and_keeps_them_apart(self):
        sp = pattern()
        names = [p['name'] for p in sp['pieces'] if p['name'] != 'Back']
        text = P.dumps(P.make(sp, names)[0])
        target = pattern()
        before = copy.deepcopy(target)
        for _ in range(2):
            P.add(target, P.loads(text))
        for pc in before['pieces']:                              # what was there stays as it was
            self.assertEqual(D.piece(target, pc['name']), pc)
        self.assertEqual(target['seams'][:len(before['seams'])], before['seams'])
        self.assertEqual(len(CL.groups(target)), 6)              # cuffs and scales: 3 times each
        self.assertEqual(len({g['id'] for g in CL.groups(target)}), 6)
        self.assertEqual(CL.apart(target), [])
        self.assertEqual(S.check(target), [])
        self.assertEqual(len(S.pair_relations(target)), 3)
        arrays = [g for g in CL.groups(target) if g.get('array')]
        self.assertEqual(len(arrays), 3)
        a1 = arrays[1]['array']['cells'][0][0]
        a2 = arrays[2]['array']['cells'][0][0]
        n2 = len(arrays[2]['members'])
        AR.set_count(target, a1, 5, 1)
        self.assertEqual(len(AR.group(target, a2)['members']), n2)
        self.assertEqual(S.check(target), [])

    def test_into_an_empty_pattern(self):
        sp = pattern()
        pre, _ = P.make(sp, [p['name'] for p in sp['pieces']])
        target = S.new_spec('empty')
        P.add(target, pre)
        self.assertEqual(sorted(p['name'] for p in target['pieces']), sorted(p['name'] for p in sp['pieces']))
        self.assertEqual(S.check(target), [])
        self.assertEqual(CL.apart(target), [])


if __name__ == '__main__':
    unittest.main()
