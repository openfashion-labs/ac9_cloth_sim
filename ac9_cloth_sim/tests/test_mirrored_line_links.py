# SPDX-License-Identifier: GPL-3.0-or-later
"""An internal line that ends on outline corners, on a piece with a mirrored pair (2026-12-28). The copy's outline runs
backwards, so the id of the edge starting at a corner is another one there; the links ('boundary_nodes') were copied as
they were and held the copy's lines to other corners: a move, a turn or a scale of the piece then tore both pieces.
Files saved with such links open unchanged and work: a link away from its corner is read as the corner the point is on.
Blender is not needed."""
import copy
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ac9_cloth_sim.core import (boundary_connection as BC, draft as D, iline as IL, point_connection as PC,  # noqa: E402
                                spec as S)

OUTLINE = [[0, 0], [200, 0], [260, 90], [200, 200], [100, 240], [0, 200], [-60, 90]]      # symmetric about x = 100
LINES = ([[0, 0], [200, 200]], [[200, 0], [0, 200]], [[-60, 90], [260, 90]])
OPS = (dict(shift=(17.0, 9.0)), dict(deg=30.0), dict(deg=-90.0), dict(k=(1.3, 1.3)), dict(k=(0.7, 0.7)),
       dict(k=(1.3, 1.0)), dict(k=(1.0, 1.3)))


def pattern(symmetric, plane, curved=False, lines=LINES):
    sp = S.new_spec('t')
    D.add_polygon(sp, OUTLINE, name='P')
    pc = D.piece(sp, 'P')
    for pts in lines:
        lid = D.add_internal(sp, 'P', pts, mirror=False)
        for k in (0, 1):
            assert PC.bind(pc, lid, k)
        if curved:
            IL.toggle_curve(sp, 'P', lid, np.mean(pts, 0))
    pc['mirror_edit'] = symmetric
    return sp, D.mirror_group(sp, ['P'], plane=plane)[0]['P']


def shape(pc):
    """The outline's corners, and every internal line's points and handles."""
    out = []
    for it in pc['internals']:
        N, C, _, _ = IL.shape(it)
        out += [np.asarray(N, float)] + [np.asarray(c, float) for c in C if c is not None]
    return D.corners(pc), np.vstack(out)


def link_gap(pc):
    """The farthest any saved link lies from its corner (mm)."""
    at = {e['id']: np.asarray(e['pts'][0], float) for e in pc['edges']}
    return max(float(np.linalg.norm(at[e] - IL.shape(it)[0][int(k)]))
               for it in pc['internals'] for k, e in it['boundary_nodes'].items() if e)


def as_old_file(sp, copy_name):
    """The links as 0.7.0 saved them: the copy's the same as the piece's."""
    for a, b in zip(D.piece(sp, 'P')['internals'], D.piece(sp, copy_name)['internals']):
        b['boundary_nodes'] = copy.deepcopy(a['boundary_nodes'])
    return S.loads(S.dumps(sp))


class MirroredLineLinks(unittest.TestCase):
    def assertWhole(self, before, after, say):
        """Every piece went as one: its lines by the very map its outline's corners took."""
        for a, b in zip(before['pieces'], after['pieces']):
            (A, La), (B, Lb) = shape(a), shape(b)
            T = np.linalg.lstsq(np.c_[A, np.ones(len(A))], B, rcond=None)[0]
            for P, Q in ((A, B), (La, Lb)):
                self.assertLess(float(np.abs(np.c_[P, np.ones(len(P))] @ T - Q).max()), 0.01, (say, a['name']))

    def test_the_copy_links_its_own_corners(self):
        for plane in 'xy':
            sp, c = pattern(False, plane)
            for n in ('P', c):
                self.assertLess(link_gap(D.piece(sp, n)), 1e-3, (plane, n))

    def test_whole_piece_moves_turns_and_scales_with_its_lines(self):
        for old in (False, True):
            for symmetric in (False, True):
                for plane in 'xy':
                    for curved in (False, True):
                        sp, c = pattern(symmetric, plane, curved)
                        if old:
                            sp = as_old_file(sp, c)
                            self.assertGreater(link_gap(D.piece(sp, c)), 10.0)
                        for picked in (['P'], [c], ['P', c]):
                            for op in OPS:
                                say = (old, symmetric, plane, curved, picked, op)
                                after = copy.deepcopy(sp)
                                D.transform_group(after, picked, (), **op)
                                self.assertWhole(sp, after, say)
                                c0 = D.group_center(sp, picked)
                                f = D.group_map(op.get('deg', 0.0), op.get('k', (1.0, 1.0)), op.get('shift', (0.0, 0.0)), c0)
                                for n in picked:       # and by the map asked for
                                    for P, Q in zip(shape(D.piece(sp, n)), shape(D.piece(after, n))):
                                        self.assertLess(float(np.abs(f(P) - Q).max()), 0.01, say)

    def test_reading_an_old_link_does_not_write_the_pattern(self):
        sp, c = pattern(True, 'x')
        sp = as_old_file(sp, c)
        text = S.dumps(sp)
        for it in D.piece(sp, c)['internals']:
            for k in (0, 1):
                j = PC.corner(D.piece(sp, c), it, k)
                np.testing.assert_allclose(D.corners(D.piece(sp, c))[j], IL.shape(it)[0][k], atol=1e-3)
        BC.snapshot(sp)
        self.assertEqual(S.dumps(sp), text)

    def test_a_detached_end_stays_detached_on_the_copy(self):
        sp = S.new_spec('t')
        D.add_polygon(sp, OUTLINE, name='P')
        lid = D.add_internal(sp, 'P', LINES[0], mirror=False)
        PC.detach(D.piece(sp, 'P'), lid, 0)
        c = D.mirror_group(sp, ['P'])[0]['P']
        self.assertIsNone(PC.corner(D.piece(sp, c), D.internal(D.piece(sp, c), lid), 0))

    def test_links_of_a_line_of_many_points_and_of_a_closed_line(self):
        dense = np.linspace([0, 0], [200, 200], 13).tolist()
        for old in (False, True):
            for closed in (False, True):
                sp = S.new_spec('t')
                D.add_polygon(sp, OUTLINE, name='P')
                pts = [[0, 0], [90, 60], [60, 120]] if closed else dense
                lid = D.add_internal(sp, 'P', pts, closed=closed, mirror=False)
                self.assertTrue(PC.bind(D.piece(sp, 'P'), lid, 0))
                c = D.mirror_group(sp, ['P'])[0]['P']
                sp = as_old_file(sp, c) if old else sp
                for n in ('P', c):
                    pc = D.piece(sp, n)
                    it = D.internal(pc, lid)
                    j = PC.corner(pc, it, 0)
                    self.assertIsNotNone(j, (old, closed, n))
                    self.assertLess(float(np.linalg.norm(D.corners(pc)[j] - IL.shape(it)[0][0])), 1e-3)
                    self.assertTrue(BC.groups(pc))
                for op in OPS:
                    after = copy.deepcopy(sp)
                    D.transform_group(after, ['P'], (), **op)
                    self.assertWhole(sp, after, (old, closed, op))

    def test_an_old_link_a_rounding_away_or_between_two_corners(self):
        sp, c = pattern(False, 'x', lines=LINES[:1])
        sp = as_old_file(sp, c)
        pc = D.piece(sp, c)
        it = pc['internals'][0]
        right = PC.corner(pc, it, 0)
        it['pts'][0][0] += 1e-4
        self.assertEqual(PC.corner(pc, it, 0), right)
        k = (right + 1) % len(pc['edges'])                      # two corners at one place: neither is chosen
        pc['edges'][k]['pts'][0] = list(pc['edges'][right]['pts'][0])
        self.assertIsNone(PC.corner(pc, it, 0))

    def test_a_corner_drag_takes_the_line_on_both_pieces(self):
        for old in (False, True):
            sp, c = pattern(False, 'x')
            sp = as_old_file(sp, c) if old else sp
            D.move_corners(sp, 'P', {0: (-10.0, -15.0)})
            for n in ('P', c):
                pc = D.piece(sp, n)
                N = IL.shape(pc['internals'][0])[0]
                self.assertLess(float(np.linalg.norm(D.corners(pc) - N[0], axis=1).min()), 1e-3, (old, n))
                self.assertLess(float(np.linalg.norm(D.corners(pc) - N[1], axis=1).min()), 1e-3, (old, n))

    def test_match_twin_and_symmetrize_leave_no_link_to_another_corner(self):
        sp, c = pattern(False, 'x')
        D.move_corners(sp, 'P', {3: (12.0, 5.0)}, twins=False)
        D.match_twin(sp, 'P')
        self.assertLess(link_gap(D.piece(sp, c)), 1e-3)
        for keep in ('LEFT', 'RIGHT'):
            sp, c = pattern(False, 'x')
            D.symmetrize(sp, 'P', keep=keep)
            for n in ('P', c):
                self.assertLess(link_gap(D.piece(sp, n)), 1e-3, (keep, n))


if __name__ == '__main__':
    unittest.main()
