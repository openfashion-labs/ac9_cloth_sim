"""core/refs.py: every reference to a piece is in one list (a new kind that names a piece and is not listed fails the
guard here), a group of pieces is taken out of a spec and put into another with its own references only, and a point
edit of an internal line keeps a seam on it between the same vertices (before: the seam kept its fraction of the
whole line and slid along it when a vertex moved)."""
import copy
import sys
import unittest

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ac9_cloth_sim.core import draft as D, refs as R, iline as IL


def square(spec, name, x0):
    return D.add_polygon(spec, [[x0, 0], [x0 + 200, 0], [x0 + 200, 200], [x0, 200]], name=name)


def full_spec():
    """Three pieces and one entry of every kind that names a piece; PieceA and PieceB belong together, PieceC apart."""
    sp = {'version': 1, 'name': 't', 'pieces': [], 'seams': []}
    for n, x in (('PieceA', 0), ('PieceB', 300), ('PieceC', 600)):
        square(sp, n, x)
    ea, eb, ec = (D.piece(sp, n)['edges'][0]['id'] for n in ('PieceA', 'PieceB', 'PieceC'))
    lid = D.add_internal(sp, 'PieceA', [[50, 20], [50, 120], [150, 120]], mirror=False)

    def side(n, e):
        return {'piece': n, 'from': [e, 0.1], 'to': [e, 0.9], 'dir': 1}
    sp['seams'] = [{'id': 'S1', 'a': side('PieceA', ea), 'b': side('PieceB', eb), 'source': 'user'},
                   {'id': 'S2', 'a': side('PieceB', eb), 'b': side('PieceC', ec), 'source': 'user'},
                   {'id': 'S3', 'a': {'piece': 'PieceA', 'line': lid, 'from': 0.0, 'to': 0.5},
                    'b': side('PieceB', eb), 'source': 'user'}]
    sp['folds'] = [{'piece': 'PieceA', 'line': lid, 'deg': 20}, {'seam': 'S1', 'turn': 'PieceB', 'deg': 30},
                   {'seam': 'S2', 'turn': 'PieceC', 'deg': 10}]
    sp['closures'] = [['PieceA', 'PieceB']]
    sp['pairs'] = [['PieceA', 'PieceB']]
    D.piece(sp, 'PieceA')['closes_onto'] = 'PieceB'
    D.piece(sp, 'PieceB')['closes_onto'] = 'PieceA'
    sp['elastic'] = [{'piece': 'PieceA', 'ratio': .8}, {'piece': 'PieceB', 'side': side('PieceB', eb), 'ratio': .7},
                     {'piece': 'PieceA', 'side': {'piece': 'PieceA', 'line': lid, 'from': .2, 'to': .4}, 'ratio': .9}]
    sp['attach'] = [{'id': 'H1', 'side': side('PieceA', ea), 'tape': 'waist', 'enabled': True},
                    {'id': 'H2', 'seam': 'S1', 'tape': 'wrist_L', 'enabled': True},
                    {'id': 'H3', 'seam': 'S2', 'tape': 'wrist_R', 'enabled': True}]
    sp['measure'] = {'pattern': [{'name': 'm1', 'a': {'piece': 'PieceA', 'edge': ea, 't': .2},
                                  'b': {'piece': 'PieceB', 'edge': eb, 't': .3}}]}
    sp['tacks'] = [{'a': 'PieceA', 'b': 'PieceB', 'pa': [10, 10], 'pb': [310, 10]}]
    sp['zippers'] = [{'id': 'Z1', 'a': {'piece': 'PieceA', 'edges': [ea]}, 'b': {'piece': 'PieceB', 'edges': [eb]},
                      'closed': 1.0, 'pitch': 5.0, 'style': 'x'}]
    sp['buttons'] = [{'id': 'B1', 'piece': 'PieceA', 'pt': [20, 20], 'hole': {'piece': 'PieceB', 'pt': [320, 20]},
                      'style': 'x', 'fastened': True},
                     {'id': 'B2', 'piece': 'PieceB', 'pt': [330, 30], 'hole': {'piece': 'PieceC', 'pt': [630, 30]},
                      'style': 'x', 'fastened': True}]
    sp['placement'] = {'PieceA': {'guide': 'torso', 'theta': 0, 'h': 0},
                       'PieceB': {'guide': 'torso', 'theta': 1, 'h': 0, 'born': {'from': 'PieceA'}}}
    return sp, lid


def strings(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            out.append(k)
            strings(v, out)
    elif isinstance(node, list):
        for v in node:
            strings(v, out)
    elif isinstance(node, str):
        out.append(node)
    return out


class Guard(unittest.TestCase):
    def test_every_piece_name_is_listed(self):
        sp, _ = full_spec()
        names = [p['name'] for p in sp['pieces']]
        R.rename_pieces(sp, {n: n + '#' for n in names})
        left = [s for s in strings(sp, []) if s in names]
        self.assertEqual(left, [], 'a piece name held where core/refs.piece_slots does not look')
        self.assertTrue(all(s + '#' in strings(sp, []) for s in names))


class Fragment(unittest.TestCase):
    def test_round_trip_into_an_empty_spec_is_the_same(self):
        sp, _ = full_spec()
        frag = R.extract(sp, [p['name'] for p in sp['pieces']])
        self.assertEqual(frag['dropped'], {})
        new = {'version': 1, 'name': 'n', 'pieces': [], 'seams': []}
        names, seams = R.insert(new, frag)
        self.assertEqual(names, {n: n for n in names})
        self.assertEqual(seams, {s: s for s in seams})
        for k in ('pieces',) + R.ENTRY_KINDS:
            if k == 'measure':
                self.assertEqual(new['measure'], sp['measure'])
            else:
                self.assertEqual(new.get(k, []), sp.get(k, []), k)

    def test_a_group_takes_only_its_own_references(self):
        sp, lid = full_spec()
        before = copy.deepcopy(sp)
        frag = R.extract(sp, ['PieceA', 'PieceB'])
        self.assertEqual(sp, before)
        self.assertEqual(frag['dropped'], {'seams': 1, 'folds': 1, 'attach': 1, 'button_holes': 1})
        names, seams = R.insert(sp, frag, dx=1000)
        self.assertEqual(names, {'PieceA': 'PieceA.001', 'PieceB': 'PieceB.001'})
        self.assertEqual(seams, {'S1': 'S1c', 'S3': 'S3c'})
        self.assertEqual(sp['pieces'][:3], before['pieces'])
        new = set(names.values())
        for kind in R.ENTRY_KINDS:
            old_rows = R._entries(before, kind)
            rows = R._entries(sp, kind)
            self.assertEqual(rows[:len(old_rows)], old_rows, kind)
            for e in rows[len(old_rows):]:
                self.assertTrue(R.owners(kind, e) <= new, (kind, e))
        self.assertEqual([f for f in sp['folds'][3:]], [{'piece': 'PieceA.001', 'line': lid, 'deg': 20},
                                                        {'seam': 'S1c', 'turn': 'PieceB.001', 'deg': 30}])
        self.assertEqual(sp['attach'][3:][-1]['seam'], 'S1c')
        self.assertEqual(D.piece(sp, 'PieceA.001')['closes_onto'], 'PieceB.001')
        self.assertEqual(sp['buttons'][2]['hole']['piece'], 'PieceB.001')
        self.assertEqual(sp['buttons'][2]['pt'], [1020.0, 20.0])
        self.assertEqual({z['id'] for z in sp['zippers']}, {'Z1', 'Z1c'})
        self.assertEqual([m['name'] for m in sp['measure']['pattern']], ['m1', 'm1.001'])
        self.assertNotIn('PieceA.001', sp['placement'])      # a fragment brings no placement

    def test_a_fold_on_a_seam_without_a_turning_piece_comes_with_its_seam(self):
        sp, _ = full_spec()
        sp['folds'].append({'seam': 'S1', 'deg': 90})       # older specs: a seam fold names no turning piece
        frag = R.extract(sp, ['PieceA', 'PieceB'])
        self.assertIn({'seam': 'S1', 'deg': 90}, frag['folds'])

    def test_a_renamed_piece_keeps_its_material_region_and_a_copy_does_not(self):
        sp, _ = full_spec()
        D.piece(sp, 'PieceA')['material_frame'] = {'regions': [['PieceA', 'r1'], ['Old', None]]}
        frag = R.extract(sp, ['PieceA'])
        R.insert(sp, frag, dx=1000)
        self.assertEqual(D.piece(sp, 'PieceA.001')['material_frame']['regions'][0], ['PieceA', 'r1'])
        R.rename_pieces(sp, {'PieceA': 'Front'})
        self.assertEqual(D.piece(sp, 'Front')['material_frame']['regions'], [['Front', 'r1'], ['Old', None]])

    def test_a_button_whose_hole_is_outside_comes_unfastened(self):
        sp, _ = full_spec()
        frag = R.extract(sp, ['PieceB'], kinds=('buttons',))
        self.assertEqual(frag['buttons'][0]['hole'], None)
        self.assertFalse(frag['buttons'][0]['fastened'])
        self.assertEqual(frag['dropped'], {'button_holes': 1, 'buttons': 1})

    def test_duplicate_takes_what_the_group_holds(self):
        sp, _ = full_spec()
        made, ids = D.duplicate_group(sp, ['PieceA', 'PieceB'])
        self.assertEqual(ids, ['S1c', 'S3c'])
        self.assertEqual([b['id'] for b in sp['buttons']], ['B1', 'B2', 'B1c', 'B2c'])   # user 2026-12-17
        self.assertEqual(sp['buttons'][3]['hole'], None)        # its hole was on PieceC, outside the group
        self.assertEqual(len(sp['zippers']), 2)
        self.assertEqual(D.piece(sp, made['PieceA'])['closes_onto'], made['PieceB'])
        self.assertTrue(all(s['source'] == 'user' and 'bom' not in s for s in sp['seams'][3:]))
        self.assertTrue(all('family' not in D.piece(sp, n) for n in made.values()))


class LineEdit(unittest.TestCase):
    def spec(self):
        sp = {'version': 1, 'name': 't', 'pieces': [], 'seams': []}
        square(sp, 'A', 0)
        D.add_polygon(sp, [[300, 0], [500, 0], [500, 200], [300, 200]], name='B')
        lid = D.add_internal(sp, 'A', [[20, 20], [120, 20], [120, 120]], mirror=False)
        eb = D.piece(sp, 'B')['edges'][0]['id']
        sp['seams'] = [{'id': 'S', 'a': {'piece': 'A', 'line': lid, 'from': 0.0, 'to': 0.5},
                        'b': {'piece': 'B', 'from': [eb, 0], 'to': [eb, 0.5], 'dir': 1}, 'source': 'user'}]
        return sp, lid

    def test_moving_a_vertex_keeps_the_seam_at_that_vertex(self):
        sp, lid = self.spec()                                 # the seam ends at the middle vertex (100 mm of 200)
        IL.move_node(sp, 'A', lid, 2, [0, 200])                # the last span grows to 300 mm
        self.assertAlmostEqual(sp['seams'][0]['a']['to'], 0.25, places=6)   # before this change: 0.5 (slid 100 mm)

    def test_adding_a_vertex_leaves_the_seam_where_it_was(self):
        sp, lid = self.spec()
        IL.insert_node(sp, 'A', lid, [70, 20])
        self.assertAlmostEqual(sp['seams'][0]['a']['to'], 0.5, places=6)

    def test_removing_a_vertex_keeps_the_ends(self):
        sp, lid = self.spec()
        sp['seams'][0]['a']['to'] = 1.0
        IL.delete_node(sp, 'A', lid, 1)
        self.assertEqual((sp['seams'][0]['a']['from'], sp['seams'][0]['a']['to']), (0.0, 1.0))

    def _point(self, sp, lid, t):
        import numpy as np
        P = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        return [round(float(np.interp(t * cum[-1], cum, P[:, j])), 3) for j in range(2)]

    def test_a_closed_line_losing_its_first_vertex_keeps_its_stretches(self):
        loop = [[20, 20], [120, 20], [120, 120], [20, 120], [20, 20]]
        for f, t, where in ((0.0, 1.0, 'whole'), (0.3, 0.6, 'kept'), (0.05, 0.2, 'gone')):
            sp, _ = self.spec()
            lid = D.add_internal(sp, 'A', loop, kind='shape', closed=True, mirror=False)
            sd = sp['seams'][0]['a']
            sd.update(line=lid, **{'from': f, 'to': t})
            before = (self._point(sp, lid, f), self._point(sp, lid, t))
            IL.delete_node(sp, 'A', lid, 0)
            if where == 'whole':
                self.assertEqual((sd['from'], sd['to']), (0.0, 1.0))
            elif where == 'kept':                       # both ends between kept vertices: the same places
                self.assertEqual((self._point(sp, lid, sd['from']), self._point(sp, lid, sd['to'])), before)
            else:                                       # on the side that went: on the side that replaced it
                self.assertLess(sd['from'], sd['to'])   # before Fable's review 2026-12-17: 0 and 0

    def _length(self, sp, sd):
        import numpy as np
        from ac9_cloth_sim.core import spec as S
        P = np.asarray(S.side_polyline(sp, sd), float)
        return float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())

    def test_a_closed_line_keeps_each_stretch_s_way_round(self):
        loop = [[20, 20], [120, 20], [120, 120], [20, 120], [20, 20]]
        cases = ((lambda sp, l: IL.insert_node(sp, 'A', l, [70, 20]), (1.0, 0.9, {}), 40, 40),   # from 1.0: not 0
                 (lambda sp, l: IL.delete_node(sp, 'A', l, 0), (0.1, 0.4, {}), 80, 130),      # over the new start
                 (lambda sp, l: IL.delete_node(sp, 'A', l, 0), (0.9, 0.1, {'wrap': 1}), 40, 80))
        for edit, (f, t, w), lo, hi in cases:
            sp, _ = self.spec()
            lid = D.add_internal(sp, 'A', loop, kind='shape', closed=True, mirror=False)
            sd = sp['seams'][0]['a']
            sd.update(line=lid, **{'from': f, 'to': t}, **w)
            edit(sp, lid)
            self.assertTrue(lo - 1e-3 <= self._length(sp, sd) <= hi + 1e-3, (f, t, w, sd, self._length(sp, sd)))

    def test_a_line_drawn_back_to_its_start_keeps_its_last_vertex(self):
        sp, _ = self.spec()
        lid = D.add_internal(sp, 'A', [[20, 20], [120, 20], [120, 120], [20, 120], [20, 20]], mirror=False)
        sd = sp['seams'][0]['a']
        sd.update(line=lid, **{'from': 0.8, 'to': 0.95})
        before = (self._point(sp, lid, 0.8), self._point(sp, lid, 0.95))
        IL.move_node(sp, 'A', lid, 1, [120, 0])
        self.assertEqual((self._point(sp, lid, sd['from']), self._point(sp, lid, sd['to'])), before)


if __name__ == '__main__':
    unittest.main()
