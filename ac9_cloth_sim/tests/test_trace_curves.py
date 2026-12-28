"""Rebuild as Curves (0.8.0, core/trace.py): runs of read-in points become straight spans and Bezier curves within
TOL_MM; the corners stay, and every seam end, notch, measure point, zipper and stretch on an internal line keeps its
place; a twin and a piece edited symmetrically stay mirror images; pressing it again changes nothing; a BOM piece's
seams, made again from the BOM's edge ids and fractions, are found on the spans its edges became. Blender is not
needed."""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ac9_cloth_sim.core import draft as D, spec as S, iline as IL, line_notch as LN, refs  # noqa: E402
from ac9_cloth_sim.core import trace as T, svg_in, dxf_in, dxf_out, bom_to_spec as BS  # noqa: E402

TOL = T.TOL_MM


def bez(p0, h0, h1, p1, n):
    return D.bezier(p0, h0, h1, p1, n)


def dense_piece(name='A', x0=0.0, step=0.3):
    """A 200 x 300 piece whose top edge is a read-in curve (points every ~step mm) and whose right side has a 12-degree
    kink halfway (11.4 degrees); the rest plain corners."""
    top = bez([200 + x0, 300], [140 + x0, 340], [60 + x0, 340], [0 + x0, 300], 1200)
    top = S.resample(top, int(S.polyline_len(top) / step) + 1)
    right = [[200 + x0, 0], [215 + x0, 150], [200 + x0, 300]]              # 11.4 degrees at the middle
    right = np.vstack([np.linspace(right[0], right[1], 60)[:-1], np.linspace(right[1], right[2], 60)])
    return {'name': name, 'enabled': True, 'edges': [
        {'id': 'E1', 'pts': D._r([[0 + x0, 0], [200 + x0, 0]])},
        {'id': 'E2', 'pts': D._r(right)},
        {'id': 'E3', 'pts': D._r(top)},
        {'id': 'E4', 'pts': D._r([[0 + x0, 300], [0 + x0, 0]])}]}


def spec_with(*pieces):
    sp = S.new_spec('t')
    sp['pieces'] = list(pieces)
    return sp


def outline_points(sp, name):
    ol = S.Outline(D.piece(sp, name))
    return [ol.at(ol.s_of(*get())) for get, _ in D.point_refs(sp, name)]


def line_points(sp, name):
    out = []
    for it in D.piece(sp, name).get('internals', []):
        for sd in refs.line_sides(sp, name, it['id']):
            out += [LN.point(it, float(sd['from'])), LN.point(it, float(sd['to']))]
        out += [LN.point(it, float(n['u'])) for n in LN.notches(it)]
    return out


def dense_line(sp, name, closed=False):
    if closed:
        a = np.linspace(0, 2 * np.pi, 400, endpoint=False)
        P = np.c_[100 + 40 * np.cos(a), 150 + 40 * np.sin(a)]
        return D.add_internal(sp, name, D._r(np.vstack([P, P[:1]])), kind='shape', closed=True, mirror=False)
    P = bez([30, 60], [70, 140], [120, 20], [170, 100], 500)
    return D.add_internal(sp, name, D._r(P), mirror=False)


class Plan(unittest.TestCase):
    def test_one_cubic_comes_back_as_one_span_near_its_handles(self):
        true = ([0, 0], [40, 60], [120, 60], [160, 0])
        P = bez(*true, 300)
        pl = T.plan(P)
        self.assertEqual(len(pl), 1)
        np.testing.assert_allclose(np.asarray(pl[0][2]), [true[1], true[2]], atol=0.2)

    def test_straight_points_become_a_straight_span(self):
        P = np.c_[np.linspace(0, 100, 200), 0.03 * np.sin(np.linspace(0, 30, 200))]
        self.assertEqual(T.plan(P), [(0, 199, None, False)])

    def test_a_kink_stays_a_sharp_corner_and_a_split_is_smooth(self):
        P = np.vstack([np.linspace([0, 0], [50, 0], 100)[:-1], np.linspace([50, 0], [99, 10], 100)])   # 11.5 deg
        pl = T.plan(P)
        self.assertEqual([(a, b) for a, b, _, _ in pl], [(0, 99), (99, 198)])
        self.assertFalse(pl[0][3])
        Q = bez([0, 0], [0, 100], [100, 100], [100, 0], 400)
        Q = np.vstack([Q, bez([100, 0], [100, -100], [200, -100], [200, 0], 400)[1:]])     # an S: two cubics, G1
        pl = T.plan(Q)
        self.assertGreaterEqual(len(pl), 2)
        self.assertTrue(all(sm for _, _, _, sm in pl[:-1]))
        self.assertLessEqual(max(T.span_error(Q[a:b + 1], c) for a, b, c, _ in pl), TOL)

    def test_no_span_shorter_than_the_shortest_edge(self):
        P = np.vstack([np.linspace([0, 0], [50, 0], 50)[:-1], [[50.5, 0.2]], np.linspace([51, 0.4], [100, 30], 50)])
        cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        for a, b, _, _ in T.plan(P):
            self.assertGreaterEqual(cum[b] - cum[a], T.MIN_SPAN - 1e-9)


def drawn(*segs, flat=0.05):
    """The points of cubics (4 points) and lines (2) drawn end to end, each read at points within flat of it."""
    out = []
    for q in segs:
        q = np.asarray(q, float)
        if len(q) == 2:
            out.append(q)
            continue
        bow = max(np.linalg.norm(q[0] - 2 * q[1] + q[2]), np.linalg.norm(q[1] - 2 * q[2] + q[3]))
        out.append(np.asarray(bez(*q, int(np.ceil(np.sqrt(6 * bow / (8 * flat))))), float))
    return np.vstack([out[0]] + [q[1:] for q in out[1:]])


ARMHOLE = [[207, 42], [180, 110], [178, 218], [245, 235]]
S_LINE = ([[-205, 330], [-150, 280], [-120, 430], [-60, 380]], [[-60, 380], [-30, 355], [0, 400], [30, 470]])
POCKET = ([[165, 190], [165, 270]], [[165, 270], [165, 300], [140, 305], [120, 305]],
          [[120, 305], [100, 305], [75, 300], [75, 270]], [[75, 270], [75, 190]])


class AsDrawn(unittest.TestCase):
    """The fewest spans, split where the drawing was (user 2026-12-25: vertices put in along the way)."""

    def lengths(self, P, pl):
        cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        return [float(cum[j] - cum[i]) for i, j, _, _ in pl]

    def test_a_curve_drawn_as_one_is_one(self):
        for flat in (0.002, 0.05, 0.3):
            P = drawn(ARMHOLE, flat=flat)
            pl = T.plan(P)
            self.assertEqual(len(pl), 1, flat)
            self.assertLess(T.span_error(P, pl[0][2]), 0.02)

    def test_the_splits_of_the_drawing_come_back(self):
        for segs, kinds in ((S_LINE, 'CC'), (POCKET, 'LCCL')):
            P = drawn(*segs)
            pl = T.plan(P)
            self.assertEqual(''.join('L' if c is None else 'C' for _, _, c, _ in pl), kinds)
            self.assertEqual([sm for _, _, _, sm in pl], [True] * (len(pl) - 1) + [False])
            true = [S.polyline_len(drawn(q, flat=0.002)) for q in segs]
            np.testing.assert_allclose(self.lengths(P, pl), true, atol=1.0)
            self.assertLess(max(T.span_error(P[i:j + 1], c) for i, j, c, _ in pl), 0.01)

    def test_one_direction_either_side_of_a_split(self):
        P = drawn(*S_LINE)
        for (i, j, c, sm), (_, _, d, _) in zip(T.plan(P), T.plan(P)[1:]):
            u, v = T._unit(P[j] - np.asarray(c[1])), T._unit(np.asarray(d[0]) - P[j])
            self.assertGreater(float(u @ v), np.cos(np.radians(0.01)))

    def test_uneven_points_make_no_corner_and_no_short_span(self):
        rng = np.random.default_rng(3)
        for segs, n in (((ARMHOLE,), 1), (S_LINE, 2), (POCKET, 4)):
            for flat, noise in ((0.01, 0.01), (0.05, 0.02)):
                P = drawn(*segs, flat=flat)
                P[1:-1] += rng.normal(0, noise, P[1:-1].shape)
                pl = T.plan(P)
                self.assertEqual(len(pl), n, (flat, noise))
                self.assertGreater(min(self.lengths(P, pl)), 40.0)
                self.assertLessEqual(max(T.span_error(P[i:j + 1], c) for i, j, c, _ in pl), TOL)

    def test_the_same_whichever_way_the_points_run(self):
        P = drawn(*S_LINE)
        a = [(i, j) for i, j, _, _ in T.plan(P)]
        b = [(len(P) - 1 - j, len(P) - 1 - i) for i, j, _, _ in T.plan(P[::-1])][::-1]
        self.assertEqual(a, b)

    def test_a_ring_is_smooth_all_round_from_any_start(self):
        rng = np.random.default_rng(3)
        for turn, noise in ((0.0, 0.0), (0.7, 0.01)):
            a = np.linspace(0, 2 * np.pi, 240, endpoint=False) + turn
            P = np.c_[300 + 200 * np.cos(a), 300 + 60 * np.sin(a)] + rng.normal(0, noise + 1e-9, (240, 2))
            P = np.vstack([P, P[:1]])
            pl = T._plan_ring(P, TOL)
            self.assertLessEqual(len(pl), 4)
            self.assertTrue(all(sm for _, _, _, sm in pl[:-1]))
            u, v = T._unit(P[0] - np.asarray(pl[-1][2][1])), T._unit(np.asarray(pl[0][2][0]) - P[0])
            self.assertGreater(float(u @ v), np.cos(np.radians(0.01)))

    def off_the_points(self, P, pl):
        """The farthest the spans go from the line through the points (T.span_error lets a curve bow between two)."""
        A, V, far = P[:-1], np.diff(P, axis=0), 0.0
        for i, j, c, _ in pl:
            C = np.asarray(P[[i, j]] if c is None else bez(P[i], c[0], c[1], P[j], 300), float)
            w = np.clip(((C[:, None] - A) * V).sum(2) / (V * V).sum(1), 0, 1)
            far = max(far, np.linalg.norm(A + w[..., None] * V - C[:, None], axis=2).min(1).max())
        return far

    def line_then_arc(self, length, R, ang, corner, tail=0.0, flat=0.05):
        t = np.radians(corner) + np.linspace(0, ang, max(int(np.ceil(ang / (2 * np.sqrt(2 * flat / R)))), 2) + 1)
        P = [[0.0, 0.0]] + [[length + R * (np.sin(a) - np.sin(t[0])), R * (np.cos(t[0]) - np.cos(a))] for a in t]
        if tail:
            P.append([P[-1][0] + tail * np.cos(t[-1]), P[-1][1] + tail * np.sin(t[-1])])
        return np.array(P)

    def test_a_line_of_two_points_is_not_taken_into_the_curve_beside_it(self):
        for a, kinds in (((300, 8, 1.5, 20), 'LC'), ((300, 200, 0.4, 4, 100), 'LCL'), ((60, 60, 0.4, 0, 100), 'LCL'),
                         ((60, 8, 0.4, 0, 100), 'LCL')):
            P = self.line_then_arc(*a)
            pl = T.plan(P)
            self.assertEqual(''.join('L' if c is None else 'C' for _, _, c, _ in pl), kinds, a)
            self.assertLess(self.off_the_points(P, pl), 0.15, a)

    def test_a_small_rounding_between_two_lines_is_a_curve(self):
        for R, ang in ((5, 0.6), (3, 1.2), (8, 0.4)):
            for flat in (0.05, 0.002):
                P = self.line_then_arc(30, R, ang, 0, 30, flat)
                pl = T.plan(P)
                self.assertEqual([c is None for _, _, c, _ in pl or ()], [True, False, True], (R, ang, flat))
                self.assertLess(self.off_the_points(P, pl), 0.15)

    def test_points_that_only_jitter_stay_points(self):
        P = np.c_[np.arange(200.0), 0.5 * (-1.0) ** np.arange(200)]
        self.assertIsNone(T.plan(P))

    def test_a_corner_no_point_shows_is_no_crushed_handle(self):
        for corner, smooth in ((0, True), (10, False), (15, False)):
            P = self.line_then_arc(100, 30, 1.2, corner)
            pl = T.plan(P)
            self.assertEqual((len(pl), pl[0][3]), (2, smooth), corner)
            self.assertGreater(np.linalg.norm(np.asarray(pl[1][2][0]) - P[1]), 10.0, corner)      # 12.3 when free

    def test_a_blunt_corner_on_the_center_line_is_rebuilt(self):
        half = drawn([[-150, 60], [-120, 10], [-60, 5], [0, 40]])            # climbs to the line: a corner there
        M = lambda X: np.asarray(X, float) * [-1.0, 1.0]
        got = T._self_plan(np.vstack([half[:-1], M(half[:-1])[::-1]]), M, TOL)   # with no point on it
        self.assertIsNotNone(got)
        P, pl = got
        self.assertLessEqual(max(T.span_error(P[i:j + 1], c) for i, j, c, _ in pl), TOL)
        ends = [np.abs(M(a[2][0]) - b[2][1]).max() for a, b in zip(pl, pl[::-1]) if a[2] is not None]
        self.assertLess(max(ends), 1e-9)

    def test_the_corners_of_a_polygon_stay(self):
        for turn in (8, 14):
            for per in (1, 2, 3, 4):
                a = np.radians(turn) * np.arange(12)
                C = np.vstack([[0, 0], np.cumsum(60.0 * np.c_[np.cos(a), np.sin(a)], axis=0)])
                P = np.vstack([C[:1]] + [p + np.outer(np.arange(1, per + 1) / per, q - p) for p, q in zip(C, C[1:])])
                pl = T.plan(P)
                self.assertEqual([(j - i, c) for i, j, c, _ in pl], [(per, None)] * 12, (turn, per))

    def test_a_small_ring_leaves_nothing_shorter_than_an_edge(self):
        a = np.linspace(0, 2 * np.pi, 63)
        P = np.c_[1.6 * np.cos(a), 1.6 * np.sin(a)]                # a buttonhole mark, 10 mm round
        pl = T._plan_ring(P, TOL)
        self.assertIsNotNone(pl)
        self.assertGreaterEqual(min(self.lengths(P, pl)), T.MIN_SPAN)


class Outline(unittest.TestCase):
    def setUp(self):
        self.sp = spec_with(dense_piece('A'), {'name': 'B', 'enabled': True, 'edges': [
            {'id': 'E1', 'pts': [[300, 0], [500, 0]]}, {'id': 'E2', 'pts': [[500, 0], [500, 300]]},
            {'id': 'E3', 'pts': [[500, 300], [300, 300]]}, {'id': 'E4', 'pts': [[300, 300], [300, 0]]}]})
        sp = self.sp
        sp['seams'] = [{'id': 'S1', 'a': {'piece': 'A', 'from': ['E2', 0.3], 'to': ['E3', 0.8], 'dir': 1},
                        'b': {'piece': 'B', 'from': ['E4', 0.0], 'to': ['E4', 1.0], 'dir': -1},
                        'source': 'user', 'enabled': True},
                       {'id': 'S2', 'a': {'piece': 'A', 'from': ['E3', 0.0], 'to': ['E3', 1.0], 'dir': 1},
                        'b': {'piece': 'B', 'from': ['E3', 0.0], 'to': ['E3', 1.0], 'dir': -1},
                        'source': 'user', 'enabled': True}]
        D.add_notch(sp, 'A', 'E3', 0.37)
        sp['measure'] = {'pattern': [{'name': 'm', 'a': {'piece': 'A', 'edge': 'E3', 't': 0.61},
                                      'b': {'piece': 'A', 'edge': 'E1', 't': 0.5}}]}
        sp['zippers'] = [{'id': 'Z1', 'a': {'piece': 'A', 'edges': ['E3']}, 'b': {'piece': 'B', 'edges': ['E2']},
                          'closed': 0.5, 'pitch': 5}]
        self.assertEqual(S.check(sp), [])

    def test_every_held_point_keeps_its_place_and_the_corners_stay(self):
        sp = self.sp
        before = outline_points(sp, 'A')
        corners0 = D.corners(D.piece(sp, 'A'))
        n0 = sum(len(e['pts']) for e in D.piece(sp, 'A')['edges'])
        rep = T.trace_pieces(sp, ['A'])
        pc = D.piece(sp, 'A')
        self.assertLessEqual(rep['error'], TOL)
        self.assertLess(len(pc['edges']), 12)
        self.assertGreater(n0, 800)
        after = outline_points(sp, 'A')
        self.assertLessEqual(max(np.linalg.norm(np.asarray(a) - b) for a, b in zip(after, before)), TOL)
        C = D.corners(pc)
        for c in corners0:                               # the old corners are still corners
            self.assertLess(np.linalg.norm(C - c, axis=1).min(), 1e-6)
        self.assertIn([215.0, 150.0], C.tolist())       # the kink: a new sharp corner
        k = C.tolist().index([215.0, 150.0])
        self.assertFalse(D.is_smooth(pc, k))
        # a seam end on a corner stays on it: the whole edge E3 is still the whole run of edges it became
        s2 = sp['seams'][1]['a']
        self.assertEqual(s2['from'], ['E3', 0.0])
        self.assertEqual(s2['to'][1], 1.0)
        self.assertEqual(sp['zippers'][0]['a']['edges'][0], 'E3')
        ids = [e['id'] for e in pc['edges']]
        z = sp['zippers'][0]['a']['edges']
        self.assertEqual(ids[ids.index('E3'):ids.index('E3') + len(z)], z)
        self.assertEqual(S.check(sp), [])
        self.assertAlmostEqual(S.side_length(sp, sp['seams'][1]['a'], {'A': S.Outline(pc)}),
                               S.polyline_len(np.vstack([e['pts'] for e in pc['edges'][ids.index('E3'):
                                                                                       ids.index('E3') + len(z)]])),
                               delta=0.01)

    def test_pressed_again_changes_nothing(self):
        T.trace_pieces(self.sp, ['A'])
        again = copy.deepcopy(self.sp)
        rep = T.trace_pieces(again, ['A'])
        self.assertEqual(rep['runs'], 0)
        self.assertEqual(again, self.sp)
        self.assertFalse(T.can_trace(D.piece(again, 'A')))

    def test_a_bom_pieces_edge_fractions_are_found_on_its_spans(self):
        """The BOM's seams are made again by the read-in edge's id and a fraction of it: after the edge is split into
        spans (the first keeps the id) the fraction still lands where it was, not on the shorter first span (the
        seam would shrink without a word), and still after a span is split by hand."""
        pc = D.piece(self.sp, 'A')
        pc['bom'] = {'idx': 0}
        self.assertTrue(T.can_trace(pc))
        P0 = np.asarray(next(e['pts'] for e in pc['edges'] if e['id'] == 'E2'), float)
        cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P0, axis=0), axis=1))]

        def was(t):
            return np.array([np.interp(t * cum[-1], cum, P0[:, 0]), np.interp(t * cum[-1], cum, P0[:, 1])])

        def found(t):
            pc = D.piece(self.sp, 'A')
            ol = S.Outline(pc)
            return ol.at(ol.s_of(*BS.bom_edge_t(pc, ol, 'E2', t)))
        T.trace_pieces(self.sp, ['A'])
        pc = D.piece(self.sp, 'A')
        self.assertGreater(len(pc['edges']), 4)                             # E2 split at its kink
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            self.assertLess(np.linalg.norm(found(t) - was(t)), 0.15, t)
        ol = S.Outline(pc)
        side = BS.on_spec({'piece': 'A', 'from': ['E2', 0.2], 'to': ['E2', 0.8], 'dir': 1}, pc, ol)
        self.assertAlmostEqual(ol.span(side), 0.6 * cum[-1], delta=0.2)
        self.assertLess(S.polyline_len(next(e['pts'] for e in pc['edges'] if e['id'] == 'E2')), 0.6 * cum[-1])
        D.split_edge(self.sp, 'A', 'E2', 0.5, twins=False)
        for t in (0.1, 0.4, 0.9):
            self.assertLess(np.linalg.norm(found(t) - was(t)), 0.15, t)
        again = copy.deepcopy(self.sp)
        T.trace_pieces(again, ['A'])
        self.assertEqual(again, self.sp)

    def test_a_bom_edge_gone_is_not_found_elsewhere(self):
        """A cut that takes an end of a rebuilt BOM edge to the other half, and a corner moved onto the next that
        deletes the edge: its BOM seams are left out (None), never laid on what is left (Fable review 12/19 M1, M2)."""
        from ac9_cloth_sim.core import cut
        base = spec_with(dense_piece('A'))
        D.piece(base, 'A')['bom'] = {'idx': 0}
        T.trace_pieces(base, ['A'])
        sp = copy.deepcopy(base)
        lid = D.add_internal(sp, 'A', [[0, 100], [210, 100]], mirror=False)
        cut.cut(sp, 'A', lid, twins=False)
        pc = D.piece(sp, 'A')
        self.assertIsNone(BS.bom_edge_t(pc, S.Outline(pc), 'E2', 0.5))
        D.symmetrize(sp, 'A')                                               # no KeyError on the gone end
        sp = copy.deepcopy(base)
        D.move_corners(sp, 'A', {3: (-200.0, 0.0)}, twins=False, merge=True)
        pc = D.piece(sp, 'A')
        ol = S.Outline(pc)
        for t in (0.0, 0.5, 1.0):
            self.assertIsNone(BS.bom_edge_t(pc, ol, 'E3', t), t)
        self.assertEqual(BS.on_spec({'piece': 'A', 'from': ['E3', 0.1], 'to': ['E3', 0.9], 'dir': 1}, pc, ol)['from'][0],
                         '')


class Lines(unittest.TestCase):
    def test_open_line_keeps_its_seam_stretch_and_notch(self):
        sp = spec_with(dense_piece('A'))
        lid = dense_line(sp, 'A')
        sp['seams'] = [{'id': 'S1', 'a': {'piece': 'A', 'line': lid, 'from': 0.25, 'to': 0.75},
                        'b': {'piece': 'A', 'from': ['E1', 0.2], 'to': ['E1', 0.8], 'dir': 1},
                        'source': 'user', 'enabled': True}]
        LN.add(sp, 'A', lid, 0.4)
        before = line_points(sp, 'A')
        rep = T.trace_pieces(sp, ['A'])
        it = D.internal(D.piece(sp, 'A'), lid)
        self.assertTrue(IL.shape(it)[3])                 # vertices of its own now: editable
        self.assertLessEqual(len(IL.shape(it)[0]), 4)
        self.assertLessEqual(rep['error'], TOL)
        after = line_points(sp, 'A')
        self.assertLessEqual(max(np.linalg.norm(np.asarray(a) - b) for a, b in zip(after, before)), TOL)
        self.assertEqual(S.check(sp), [])

    def test_a_linked_vertex_stays_a_vertex(self):
        sp = spec_with(dense_piece('A'))
        lid = dense_line(sp, 'A')
        it = D.internal(D.piece(sp, 'A'), lid)
        q = np.asarray(it['pts'], float)[250]
        it['boundary_nodes'] = {'250': False}
        T.trace_pieces(sp, ['A'])
        it = D.internal(D.piece(sp, 'A'), lid)
        (k, v), = it['boundary_nodes'].items()
        self.assertIs(v, False)
        self.assertLess(np.linalg.norm(IL.shape(it)[0][int(k)] - q), 1e-3)
        self.assertIn(int(k), IL.smooth_nodes(it))

    def test_closed_line_keeps_its_notch(self):
        sp = spec_with(dense_piece('A'))
        lid = dense_line(sp, 'A', closed=True)
        LN.add(sp, 'A', lid, 0.3)
        before = line_points(sp, 'A')
        T.trace_pieces(sp, ['A'])
        it = D.internal(D.piece(sp, 'A'), lid)
        self.assertTrue(it.get('closed'))
        self.assertLessEqual(len(IL.shape(it)[0]), 8)
        self.assertEqual(IL.smooth_nodes(it), set(range(len(IL.shape(it)[0]))))   # a circle: smooth all round
        self.assertLessEqual(np.linalg.norm(np.asarray(line_points(sp, 'A')[0]) - before[0]), TOL)
        self.assertEqual(S.check(sp), [])


class Mirrors(unittest.TestCase):
    def test_a_twin_stays_a_twin(self):
        sp = spec_with(dense_piece('A'))
        D.mirror_copy(sp, 'A')
        tw = D.twin_of(sp, 'A')
        self.assertIsNotNone(D.twin_corner_map(sp, 'A')[1])
        rep = T.trace_pieces(sp, ['A'])
        self.assertIn(tw, rep['pieces'])
        self.assertEqual(len(D.piece(sp, 'A')['edges']), len(D.piece(sp, tw)['edges']))
        self.assertIsNotNone(D.twin_corner_map(sp, 'A')[1])
        self.assertLessEqual(rep['error'], TOL)
        self.assertEqual(S.check(sp), [])

    def test_a_piece_edited_symmetrically_stays_symmetric(self):
        top = bez([200, 300], [150, 380], [50, 380], [0, 300], 900)
        top = S.resample(top, 700)
        pc = {'name': 'F', 'enabled': True, 'mirror_edit': True, 'edges': [
            {'id': 'E1', 'pts': [[0, 0], [200, 0]]}, {'id': 'E2', 'pts': [[200, 0], [200, 300]]},
            {'id': 'E3', 'pts': D._r(top)}, {'id': 'E4', 'pts': [[0, 300], [0, 0]]}]}
        sp = spec_with(pc)
        self.assertIsNotNone(D.symmetric_edit(pc))
        rep = T.trace_pieces(sp, ['F'])
        pc = D.piece(sp, 'F')
        self.assertEqual(len(pc['edges']), 4)            # one cubic across the center line: one span, not split
        e3 = pc['edges'][2]
        M = D.self_reflect(pc)
        h = np.asarray(e3['ctrl'], float)
        np.testing.assert_allclose(np.asarray(M(h[:1]))[0], h[1], atol=0.01)   # its handles mirror each other
        self.assertIsNotNone(D.symmetric_edit(pc))
        self.assertLessEqual(rep['error'], TOL)
        self.assertEqual(S.check(sp), [])

    def _sym(self, top):
        pc = {'name': 'F', 'enabled': True, 'mirror_edit': True, 'edges': [
            {'id': 'E1', 'pts': [[0, 0], [200, 0]]}, {'id': 'E2', 'pts': [[200, 0], [200, 300]]},
            {'id': 'E3', 'pts': D._r(top)}, {'id': 'E4', 'pts': [[0, 300], [0, 0]]}]}
        sp = spec_with(pc)
        self.assertIsNotNone(D.symmetric_edit(pc))
        return sp

    def test_a_sharp_middle_on_the_center_line_stays_sharp(self):
        a = S.resample(np.array([[200, 300], [100, 330]]), 300)      # a V: 33 degrees at the middle
        top = np.vstack([a, a[-2::-1] * [-1, 1] + [200, 0]])
        sp = self._sym(top)
        rep = T.trace_pieces(sp, ['F'])
        pc = D.piece(sp, 'F')
        self.assertIsNotNone(D.symmetric_edit(pc))
        self.assertEqual(len(pc['edges']), 5)            # split at the middle, both straight
        self.assertFalse(any(e.get('smooth') for e in pc['edges']))
        self.assertLessEqual(rep['error'], TOL)

    def test_a_curve_across_the_center_line_too_long_for_one_span_stays_symmetric(self):
        x = np.linspace(200, 0, 2001)
        top = np.c_[x, 300 + 20 * np.sin((x - 100) / 100 * 2 * np.pi) ** 2]
        sp = self._sym(top)
        rep = T.trace_pieces(sp, ['F'])
        pc = D.piece(sp, 'F')
        self.assertGreater(len(pc['edges']), 4)
        self.assertIsNotNone(D.symmetric_edit(pc))
        self.assertLessEqual(rep['error'], TOL)
        self.assertEqual(S.check(sp), [])

    def test_a_twin_read_at_other_points_stays_a_twin(self):
        sp = spec_with(dense_piece('A'))
        D.mirror_copy(sp, 'A')
        tw = D.twin_of(sp, 'A')
        pb = D.piece(sp, tw)
        k = max(range(len(pb['edges'])), key=lambda i: len(pb['edges'][i]['pts']))
        pts = pb['edges'][k]['pts']
        pb['edges'][k]['pts'] = pts[:1] + pts[1:-1][::2] + pts[-1:]      # every other point
        self.assertIsNotNone(D.twin_corner_map(sp, 'A')[1])
        rep = T.trace_pieces(sp, ['A'])
        self.assertIsNotNone(D.twin_corner_map(sp, 'A')[1])
        self.assertEqual(len(D.piece(sp, 'A')['edges']), len(D.piece(sp, tw)['edges']))
        self.assertLessEqual(rep['error'], TOL)


class Uneven(unittest.TestCase):
    def test_a_curve_read_at_sparse_points_comes_back_as_curves(self):
        for step in (2.0, 6.0, 8.0, 10.0):
            a = np.linspace(0, np.pi, int(np.pi * 100 / step) + 1)        # half an ellipse 200 wide, 60 high
            P = np.c_[100 + 100 * np.cos(a), 60 * np.sin(a)]
            pl = T.plan(P)
            self.assertIsNotNone(pl, step)
            self.assertLessEqual(len(pl), 6, step)
            self.assertTrue(all(c is not None for _, _, c, _ in pl), step)

    def test_a_chamfer_is_straight_with_sharp_corners(self):
        P = np.array([[0, 0], [40, 0], [44.7, 1.7], [49.4, 3.4], [89.4, 3.4]])
        P = np.vstack([S.resample(P[:2], 80), S.resample(P[1:4], 10)[1:], S.resample(P[3:], 80)[1:]])
        pl = T.plan(P)
        self.assertEqual([c for _, _, c, _ in pl], [None] * len(pl))
        self.assertFalse(any(sm for _, _, _, sm in pl))

    def test_straight_runs_beside_an_arc_stay_straight(self):
        a = np.linspace(-np.pi / 2, 0, 80)
        arc = np.c_[100 + 30 * np.cos(a), 30 + 30 * np.sin(a)]           # tangent to both lines
        P = np.vstack([np.c_[np.linspace(0, 100, 200), np.zeros(200)][:-1], arc,
                       np.c_[np.full(200, 130.0), np.linspace(30, 130, 200)][1:]])
        pl = T.plan(P)
        kinds = [c is None for _, _, c, _ in pl]
        self.assertTrue(kinds[0] and kinds[-1], pl)
        self.assertLessEqual(max(T.span_error(P[i0:i1 + 1], c) for i0, i1, c, _ in pl), TOL)

    """Points no span keeps within tol, and corners read from few points."""

    def test_a_coarse_polygon_line_keeps_its_corners_and_a_second_press_changes_nothing(self):
        sp = spec_with(dense_piece('A'))
        P = [[40, 40], [160, 40], [160, 120], [100, 150], [40, 120], [40, 70], [55, 60], [70, 70],
             [70, 90], [90, 100], [110, 90], [120, 60], [140, 50], [150, 52]]   # 14 points, every one a corner
        D.add_internal(sp, 'A', D._r(P), mirror=False)
        T.trace_pieces(sp, ['A'])
        it = D.piece(sp, 'A')['internals'][0]
        N, C, _, _ = IL.shape(it)
        self.assertEqual(len(N), len(P))
        self.assertEqual(IL.smooth_nodes(it), set())
        once = copy.deepcopy(sp)
        rep = T.trace_pieces(sp, ['A'])
        self.assertEqual(rep['runs'], 0)
        self.assertEqual(sp, once)

    def test_a_small_turn_between_straight_runs_is_a_corner(self):
        a = np.c_[np.linspace(0, 100, 200), np.zeros(200)]
        d = np.array([np.cos(np.radians(7)), np.sin(np.radians(7))])
        b = a[-1] + np.outer(np.linspace(0, 100, 200), d)
        pl = T.plan(np.vstack([a, b[1:]]))
        self.assertEqual([c for _, _, c, _ in pl], [None, None])

    def test_uneven_points_are_left_as_they_are_and_reported(self):
        rng = np.random.default_rng(1)
        x = np.linspace(0, 300, 1500)
        P = np.c_[x, 40 * np.sin(x / 60) + rng.uniform(-0.2, 0.2, len(x))]
        self.assertIsNone(T.plan(P))
        step = np.array([[0, 0], [10, 0], [10.1, 0.75], [10.2, 1.5], [20, 1.5]])
        step = np.vstack([S.resample(step[:2], 40), S.resample(step[1:4], 10)[1:], S.resample(step[3:], 40)[1:]])
        pl = T.plan(step)
        if pl is not None:
            self.assertLessEqual(max(T.span_error(step[a:b + 1], c) for a, b, c, _ in pl), TOL)

    def test_an_uneven_edge_is_counted_and_left(self):
        pc = dense_piece('A')
        rng = np.random.default_rng(2)
        P = np.asarray(pc['edges'][2]['pts'], float)
        P[1:-1] += rng.uniform(-0.25, 0.25, P[1:-1].shape)
        pc['edges'][2]['pts'] = D._r(P)
        sp = spec_with(pc)
        before = copy.deepcopy(pc['edges'][2])
        rep = T.trace_pieces(sp, ['A'])
        self.assertGreaterEqual(rep['kept'], 1)
        self.assertIn(before, D.piece(sp, 'A')['edges'])


class ReadIn(unittest.TestCase):
    def test_svg_curves_come_back(self):
        d = ("M 0 0 L 200 0 L 205 150 L 190 250 C 170 250 150 270 140 300 C 135 315 130 330 128 345 "
             "L 70 360 C 60 330 30 320 0 320 Z")
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="300mm" height="400mm" viewBox="0 0 300 400">'
               f'<path d="{d}" fill="none" stroke="black"/>'
               '<path d="M 40 60 C 80 120 120 120 160 60" fill="none" stroke="black"/></svg>')
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 't.svg')
            with open(p, 'w') as f:
                f.write(svg)
            sp = svg_in.read(p)[0]
        name = sp['pieces'][0]['name']
        n0 = len(D.piece(sp, name)['edges'])
        rep = T.trace_pieces(sp, [name])
        pc = D.piece(sp, name)
        self.assertLessEqual(rep['error'], TOL)
        it = pc['internals'][0]
        N, C, _, _ = IL.shape(it)
        self.assertEqual(len(C), 1)                     # one cubic in the file, one span again
        np.testing.assert_allclose(np.asarray(C[0]), [[80, -120], [120, -120]], atol=0.5)
        self.assertEqual(len(pc['edges']), n0 + 1 + 1)   # the side's kink (10.4 deg) and the armhole's two curves
        self.assertEqual(S.check(sp), [])

    def test_dxf_round_trip(self):
        sp = spec_with(dense_piece('A'))
        T.trace_pieces(sp, ['A'])
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, 't.dxf')
            dxf_out.write(sp, p)
            back = dxf_in.read(p)[0]
        name = back['pieces'][0]['name']
        self.assertTrue(T.can_trace(D.piece(back, name)))
        rep = T.trace_pieces(back, [name])
        self.assertLessEqual(rep['error'], TOL)
        self.assertLessEqual(len(D.piece(back, name)['edges']), len(D.piece(sp, 'A')['edges']) + 2)
        self.assertEqual(S.check(back), [])


if __name__ == '__main__':
    unittest.main()
