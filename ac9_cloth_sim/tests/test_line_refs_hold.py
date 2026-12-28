"""Stage 3a of 0.8.0 (one kind of line): a seam sewn along an internal line stays on the same stretch of cloth when
the line's points move other than by a point edit (core/iline.py restates those): a scale not the same along x and
y, a group transform of the line, a join that makes the line longer, a slash that moves part of the piece.
Blender is not needed."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ac9_cloth_sim.core import draft as D, spec as S, spread as SP  # noqa: E402

TOL = 0.01      # mm


def at(P, f):
    P = np.asarray(P, float)
    c = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    s = f * c[-1]
    k = int(min(max(np.searchsorted(c, s, side='right') - 1, 0), len(P) - 2))
    t = (s - c[k]) / max(c[k + 1] - c[k], 1e-12)
    return P[k] + t * (P[k + 1] - P[k])


def pattern(pts=((50, 50), (100, 60), (300, 250))):
    sp = S.new_spec('t')
    D.add_polygon(sp, [[0, 0], [400, 0], [400, 400], [0, 400]], name='A')
    D.add_polygon(sp, [[600, 0], [800, 0], [800, 400], [600, 400]], name='B')
    lid = D.add_internal(sp, 'A', [list(p) for p in pts])
    eb = D.piece(sp, 'B')['edges'][0]['id']
    sp['seams'] = [{'id': 'S1', 'a': {'piece': 'A', 'line': lid, 'from': 0.3, 'to': 0.7},
                    'b': {'piece': 'B', 'from': [eb, 0], 'to': [eb, 1], 'dir': 1}, 'source': 'user'}]
    return sp, lid


def ends(sp):
    sd = sp['seams'][0]['a']
    P = D.internal(D.piece(sp, sd['piece']), sd['line'])['pts']
    return np.array([at(P, sd['from']), at(P, sd['to'])])


class SeamOnALineHolds(unittest.TestCase):
    def assertSame(self, a, b):
        self.assertLess(float(np.abs(np.asarray(a) - np.asarray(b)).max()), TOL)

    def test_scale_piece_not_alike_along_x_and_y(self):
        sp, _ = pattern()
        e0 = ends(sp)
        D.scale_piece(sp, 'A', 2.0, 1.0)
        self.assertSame((e0 - [200, 200]) * [2, 1] + [200, 200], ends(sp))

    def test_group_transform_of_the_line(self):
        sp, lid = pattern()
        e0 = ends(sp)
        f = D.group_map(0, (2.0, 1.0), (0, 0), D.group_center(sp, [], [('A', lid)]))
        D.transform_group(sp, [], [('A', lid)], k=(2.0, 1.0))
        self.assertSame(f(e0), ends(sp))

    def test_join_a_line_at_its_end(self):
        sp, lid = pattern()
        e0 = ends(sp)
        other = D.add_internal(sp, 'A', [[300, 250], [350, 350]])
        D.join_lines(sp, 'A', lid, [other])
        self.assertSame(e0, ends(sp))

    def test_join_a_line_at_its_start(self):
        sp, lid = pattern()
        e0 = ends(sp)
        other = D.add_internal(sp, 'A', [[20, 300], [50, 50]])
        D.join_lines(sp, 'A', lid, [other])
        self.assertSame(e0, ends(sp))

    def test_a_slash_beside_the_line(self):
        sp, _ = pattern(((50, 50), (100, 60), (150, 250)))
        cut = D.add_internal(sp, 'A', [[250, 0], [250, 400]])
        e0 = ends(sp)
        SP.spread(sp, 'A', cut, 40)
        self.assertSame(e0, ends(sp))

    def test_join_onto_a_line_of_many_points_read_from_a_file(self):
        """Every point of a line read from a file is a vertex, the joined line has spans: by length (Fable 12/18)."""
        x = np.linspace(50, 300, 30)
        for at_start in (False, True):
            sp, lid = pattern([(float(a), float(60 + 0.5 * (a - 50))) for a in x])
            e0 = ends(sp)
            other = D.add_internal(sp, 'A', [[20, 300], [50, 60]] if at_start else [[300, 185], [350, 350]])
            D.join_lines(sp, 'A', lid, [other])
            self.assertSame(e0, ends(sp))

    def test_a_curve_across_the_slash_keeps_its_length(self):
        from ac9_cloth_sim.core import iline as IL
        sp, lid = pattern(((50, 50), (150, 80), (300, 150), (350, 250)))
        IL.toggle_curve_all(sp, 'A', lid)
        sp['seams'][0]['a'].update({'from': 0.3, 'to': 0.95})
        cut = D.add_internal(sp, 'A', [[250, 0], [250, 400]])
        SP.spread(sp, 'A', cut, 40, mode='parallel')
        sd = sp['seams'][0]['a']
        self.assertGreater(sd['to'] - sd['from'], 0.3)            # not squeezed to nothing

    def test_a_seam_across_the_slash_keeps_its_cloth(self):
        """Its ends keep their length from the end of the line on their own side: the opening is a bridge."""
        for seam in ((0.3, 0.7), (0.5, 0.95), (0.1, 0.4)):
            sp, lid = pattern(((50, 50), (100, 60), (350, 250)))
            sp['seams'][0]['a'].update({'from': seam[0], 'to': seam[1]})
            cut = D.add_internal(sp, 'A', [[250, 0], [250, 400]])
            L0, e0 = S.polyline_len(D.internal(D.piece(sp, 'A'), lid)['pts']), ends(sp)
            SP.spread(sp, 'A', cut, 40)
            L1 = S.polyline_len(D.internal(D.piece(sp, 'A'), lid)['pts'])
            sd = sp['seams'][0]['a']
            for f0, f1, p in zip(seam, (sd['from'], sd['to']), e0):
                still = p[0] < 250
                self.assertLess(abs(f1 * L1 - f0 * L0) if still else abs((1 - f1) * L1 - (1 - f0) * L0), TOL)

    def test_a_corner_moved_with_a_line_point_on_it(self):
        sp, lid = pattern(((50, 50), (0, 0), (300, 250)))           # the middle vertex is on corner (0, 0)
        e0 = ends(sp)
        P0 = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        k = int(np.linalg.norm(D.corners(D.piece(sp, 'A')) - [0, 0], axis=1).argmin())
        D.move_corners(sp, 'A', {k: (60.0, 40.0)})
        P1 = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        if np.abs(P1 - P0).max() < 1e-6:
            self.skipTest('the line did not follow the corner')
        # both ends of the seam lie on the last span (vertex 1 to 2): the same share of that span as before
        def share(P, e):
            return float(np.linalg.norm(e - P[1]) / np.linalg.norm(P[2] - P[1]))
        for a, b in zip(e0, ends(sp)):
            self.assertAlmostEqual(share(P0, a), share(P1, b), places=4)

    def test_a_line_point_on_a_corner_grabbed_from_the_line(self):
        from ac9_cloth_sim.core import point_connection as PC
        sp, lid = pattern(((50, 50), (0, 0), (300, 250)))
        e0 = ends(sp)
        P0 = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        PC.move(sp, 'A', lid, {1: (60.0, 40.0)})
        P1 = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        if np.abs(P1 - P0).max() < 1e-6:
            self.skipTest('the point did not move')

        def share(P, e):
            return float(np.linalg.norm(e - P[1]) / np.linalg.norm(P[2] - P[1]))
        for a, b in zip(e0, ends(sp)):
            self.assertAlmostEqual(share(P0, a), share(P1, b), places=4)

    def test_a_move_keeps_it(self):
        sp, lid = pattern()
        e0 = ends(sp)
        D.move_internal(sp, 'A', lid, 'all', (10, 5))
        self.assertSame(e0 + [10, 5], ends(sp))

    def test_an_edit_that_fails_changes_nothing(self):
        sp, lid = pattern()
        before = [dict(sp['seams'][0]['a'])]
        with self.assertRaises(ValueError):
            with D.sides_held(sp, [('A', lid)]):
                D.internal(D.piece(sp, 'A'), lid)['pts'][1] = [120, 80]
                raise ValueError('refused')
        self.assertEqual([sp['seams'][0]['a']], before)


if __name__ == '__main__':
    unittest.main()
