"""Notches on internal lines (0.8.0, core/line_notch.py): put, moved and removed with their mirror images; kept on the
same stretch of cloth by every edit of the line, also with no seam on it (Fable design check 2026-12-19); carried by
a join, made outline notches by a cut along the line. Blender is not needed."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ac9_cloth_sim.core import draft as D, spec as S, spread as SP, iline as IL, line_notch as LN  # noqa: E402

TOL = 0.01      # mm


def pattern(pts=((50, 50), (100, 60), (300, 250)), u=0.5, mirror=False):
    sp = S.new_spec('t')
    D.add_polygon(sp, [[0, 0], [400, 0], [400, 400], [0, 400]], name='A')
    lid = D.add_internal(sp, 'A', [list(p) for p in pts], mirror=mirror)
    LN.add(sp, 'A', lid, u)
    return sp, lid


def marks(sp, name='A', lid=None):
    out = []
    for it in D.piece(sp, name).get('internals', []):
        if lid is None or it['id'] == lid:
            out += [LN.point(it, n['u']) for n in LN.notches(it)]
    return np.array(out).reshape(-1, 2)


class Put(unittest.TestCase):
    def test_on_an_open_line_not_at_its_ends_nor_on_a_grain_line(self):
        sp, lid = pattern()
        self.assertEqual(len(marks(sp)), 1)
        for u in (0.0, 0.001, 1.0):
            with self.assertRaises(ValueError):
                LN.add(sp, 'A', lid, u)
        g = D.add_internal(sp, 'A', [[10, 300], [200, 300]], kind='baseline', mirror=False)
        with self.assertRaises(ValueError):
            LN.add(sp, 'A', g, 0.5)
        self.assertEqual(S.check(sp), [])

    def test_ids_shared_with_the_outline(self):
        sp, lid = pattern()
        D.add_notch(sp, 'A', D.piece(sp, 'A')['edges'][0]['id'], 0.5)
        LN.add(sp, 'A', lid, 0.3)
        self.assertEqual(len(LN.all_ids(D.piece(sp, 'A'))), 3)
        self.assertEqual(S.check(sp), [])

    def test_closed_line_anywhere_and_round_the_start(self):
        sp = S.new_spec('t')
        D.add_polygon(sp, [[0, 0], [400, 0], [400, 400], [0, 400]], name='A')
        lid = D.add_internal(sp, 'A', [[100, 100], [200, 100], [200, 200], [100, 200]], kind='shape', closed=True,
                             mirror=False)
        LN.add(sp, 'A', lid, 0.0)
        LN.add(sp, 'A', lid, 0.99)
        np.testing.assert_allclose(marks(sp)[0], [100, 100], atol=TOL)
        it = D.internal(D.piece(sp, 'A'), lid)
        n = LN.notches(it)[0]
        LN.move(sp, 'A', lid, n['id'], 1.0)
        self.assertEqual(LN.notches(it)[0]['u'], 0.0)


class HeldByEveryEdit(unittest.TestCase):
    def assertSame(self, a, b):
        self.assertLess(float(np.abs(np.asarray(a) - np.asarray(b)).max()), TOL)

    def test_scale(self):
        sp, _ = pattern()
        m0 = marks(sp)
        D.scale_piece(sp, 'A', 2.0, 1.0)
        self.assertSame((m0 - [200, 200]) * [2, 1] + [200, 200], marks(sp))

    def test_group_transform(self):
        sp, lid = pattern()
        m0 = marks(sp)
        f = D.group_map(0, (2.0, 1.0), (0, 0), D.group_center(sp, [], [('A', lid)]))
        D.transform_group(sp, [], [('A', lid)], k=(2.0, 1.0))
        self.assertSame(f(m0), marks(sp))

    def test_move(self):
        sp, lid = pattern()
        m0 = marks(sp)
        D.move_internal(sp, 'A', lid, 'all', (10, 5))
        self.assertSame(m0 + [10, 5], marks(sp))

    def test_point_added_and_removed(self):
        sp, lid = pattern(u=0.8)
        m0 = marks(sp)
        IL.insert_node(sp, 'A', lid, (75, 55))
        self.assertSame(m0, marks(sp))
        IL.delete_node(sp, 'A', lid, 1)
        self.assertSame(m0, marks(sp))          # on the last span (removed vertex before it): at the same place

    def test_point_moved_keeps_its_share_of_the_span(self):
        sp, lid = pattern(u=0.8)
        P0 = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        s0 = np.linalg.norm(marks(sp)[0] - P0[1]) / np.linalg.norm(P0[2] - P0[1])
        IL.move_node(sp, 'A', lid, 1, (0.0, 40.0))
        P1 = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        s1 = np.linalg.norm(marks(sp)[0] - P1[1]) / np.linalg.norm(P1[2] - P1[1])
        self.assertAlmostEqual(float(s0), float(s1), places=4)

    def test_corner_moved_with_a_line_point_on_it(self):
        sp, lid = pattern(((50, 50), (0, 0), (300, 250)), u=0.8)
        P0 = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        s0 = np.linalg.norm(marks(sp)[0] - P0[1]) / np.linalg.norm(P0[2] - P0[1])
        k = int(np.linalg.norm(D.corners(D.piece(sp, 'A')) - [0, 0], axis=1).argmin())
        D.move_corners(sp, 'A', {k: (60.0, 40.0)})
        P1 = np.asarray(D.internal(D.piece(sp, 'A'), lid)['pts'], float)
        if np.abs(P1 - P0).max() < 1e-6:
            self.skipTest('the line did not follow the corner')
        s1 = np.linalg.norm(marks(sp)[0] - P1[1]) / np.linalg.norm(P1[2] - P1[1])
        self.assertAlmostEqual(float(s0), float(s1), places=4)

    def test_join_keeps_both_lines_notches(self):
        for other_pts in ([[300, 250], [350, 350]], [[350, 350], [300, 250]], [[20, 300], [50, 50]]):
            sp, lid = pattern()
            other = D.add_internal(sp, 'A', other_pts, mirror=False)
            LN.add(sp, 'A', other, 0.5)
            m0 = marks(sp)
            D.join_lines(sp, 'A', lid, [other])
            self.assertEqual(len(D.piece(sp, 'A')['internals']), 1)
            self.assertSame(sorted(map(tuple, m0)), sorted(map(tuple, marks(sp))))
            self.assertEqual(S.check(sp), [])

    def test_a_slash_beside_and_across_the_line(self):
        sp, _ = pattern(((50, 50), (100, 60), (150, 250)))
        cut = D.add_internal(sp, 'A', [[250, 0], [250, 400]], mirror=False)
        m0 = marks(sp)
        SP.spread(sp, 'A', cut, 40)
        self.assertSame(m0, marks(sp))
        for u in (0.2, 0.9):                     # across: each mark keeps its length from its own end
            sp, lid = pattern(((50, 50), (100, 60), (350, 250)), u=u)
            cut = D.add_internal(sp, 'A', [[250, 0], [250, 400]], mirror=False)
            L0 = S.polyline_len(D.internal(D.piece(sp, 'A'), lid)['pts'])
            SP.spread(sp, 'A', cut, 40)
            L1 = S.polyline_len(D.internal(D.piece(sp, 'A'), lid)['pts'])
            u1 = LN.notches(D.internal(D.piece(sp, 'A'), lid))[0]['u']
            self.assertLess(abs(u1 * L1 - u * L0) if u < 0.5 else abs((1 - u1) * L1 - (1 - u) * L0), TOL)

    def test_mirror_copy_takes_them(self):
        sp, lid = pattern()
        D.mirror_copy(sp, 'A')
        self.assertEqual(sum(len(marks(sp, p['name'])) for p in sp['pieces']), 2)


class Mirrors(unittest.TestCase):
    def test_twin(self):
        sp = S.new_spec('t')
        D.add_polygon(sp, [[0, 0], [400, 0], [400, 400], [0, 400]], name='A')
        D.mirror_copy(sp, 'A')
        lid = D.add_internal(sp, 'A', [[50, 50], [300, 250]])
        tw = next(p['name'] for p in sp['pieces'] if p['name'] != 'A')
        nid = LN.add(sp, 'A', lid, 0.3)[('A', lid)]
        self.assertEqual(len(marks(sp, tw)), 1)
        tl = D.twin_line(sp, 'A', lid)
        LN.move(sp, 'A', lid, nid, 0.6)
        it, jt = D.internal(D.piece(sp, 'A'), lid), D.internal(D.piece(sp, tl[0]), tl[1])
        M = D.mirror_fn(D.piece(sp, 'A'), D.piece(sp, tw))
        np.testing.assert_allclose(M(marks(sp, 'A'))[0], marks(sp, tw)[0], atol=0.01)
        LN.remove(sp, 'A', lid, nid)
        self.assertEqual(len(marks(sp, tw)) + len(marks(sp, 'A')), 0)
        self.assertTrue(it and jt)

    def test_symmetric_piece_other_line_and_own_mirror_line(self):
        sp = S.new_spec('t')
        D.add_polygon(sp, [[0, 0], [400, 0], [400, 400], [0, 400]], name='A')
        D.piece(sp, 'A')['mirror_edit'] = True
        lid = D.add_internal(sp, 'A', [[50, 50], [150, 250]])                 # its mirror image: another line
        n = len(D.piece(sp, 'A')['internals'])
        nid = LN.add(sp, 'A', lid, 0.3)[('A', lid)]
        self.assertEqual(len(marks(sp)), 2 if n == 2 else 1)
        LN.remove(sp, 'A', lid, nid)
        self.assertEqual(len(marks(sp)), 0)
        across = D.add_internal(sp, 'A', [[100, 300], [300, 300]])           # its own mirror image
        if D.self_mirror_line(D.piece(sp, 'A'), across)[0] != across:
            self.skipTest('not its own mirror image here')
        nid = LN.add(sp, 'A', across, 0.25)[('A', across)]
        self.assertEqual(len(marks(sp, lid=across)), 2)
        LN.add(sp, 'A', across, 0.5)                                          # on the center line: one
        self.assertEqual(len(marks(sp, lid=across)), 3)
        # the pair dragged onto the center and off again stays a pair (Fable 12/19: it came apart)
        it = D.internal(D.piece(sp, 'A'), across)
        LN.remove(sp, 'A', across, next(n['id'] for n in LN.notches(it) if abs(n['u'] - 0.5) < 1e-6))
        LN.move(sp, 'A', across, nid, 0.5)
        LN.move(sp, 'A', across, nid, 0.3)
        self.assertEqual(sorted(round(float(LN.point(it, n['u'])[0]), 2) for n in LN.notches(it)), [160.0, 240.0])
        LN.remove(sp, 'A', across, nid)
        self.assertEqual(LN.notches(it), [])

    def test_a_drag_past_an_end_stops_inside(self):
        sp = S.new_spec('t')
        D.add_polygon(sp, [[0, 0], [400, 0], [400, 400], [0, 400]], name='A')
        lid = D.add_internal(sp, 'A', [[50, 50], [300, 50]], mirror=False)
        nid = LN.add(sp, 'A', lid, 0.5)[('A', lid)]
        it = D.internal(D.piece(sp, 'A'), lid)
        for q in ((51, 50), (299, 50), (320, 60), (10, 40)):
            LN.move(sp, 'A', lid, nid, LN.inside(it, LN.nearest_u(it, q)[0]))
            x = float(LN.point(it, LN.notches(it)[0]['u'])[0])
            self.assertTrue(52.0 <= x <= 298.0, x)


class Cut(unittest.TestCase):
    def test_the_cut_lines_notches_go_on_both_halves(self):
        sp = S.new_spec('t')
        D.add_polygon(sp, [[0, 0], [400, 0], [400, 400], [0, 400]], name='A')
        lid = D.add_internal(sp, 'A', [[200, 0], [200, 400]], mirror=False)
        LN.add(sp, 'A', lid, 0.25)
        LN.add(sp, 'A', lid, 0.6)
        from ac9_cloth_sim.core import cut as C
        C.cut(sp, 'A', lid)
        self.assertEqual(len(sp['pieces']), 2)
        for pc in sp['pieces']:
            ol = S.Outline(pc)
            P = sorted(tuple(np.round(ol.at(ol.s_of(n['edge'], n['t'])), 3)) for n in pc.get('notches') or [])
            self.assertEqual(P, [(200.0, 100.0), (200.0, 240.0)])
        self.assertEqual(S.check(sp), [])


def sewn(line_notch=True, edge_notch=True, reverse=False):
    """A line of 200 mm on A sewn to an edge of 220 mm on B; notches at the middle of the line (100 mm) and 120 mm along
    the edge: paired (0.5 and 0.545 of the sides), the seam is sewn notch to notch."""
    sp = S.new_spec('t')
    D.add_polygon(sp, [[0, 0], [300, 0], [300, 300], [0, 300]], name='A')
    D.add_polygon(sp, [[500, 0], [720, 0], [720, 300], [500, 300]], name='B')
    lid = D.add_internal(sp, 'A', [[100, 50], [100, 250]] if not reverse else [[100, 250], [100, 50]], mirror=False)
    eb = D.piece(sp, 'B')['edges'][0]['id']
    sp['seams'] = [{'id': 'S1', 'a': {'piece': 'A', 'line': lid, 'from': 1.0 if reverse else 0.0,
                                      'to': 0.0 if reverse else 1.0},
                    'b': {'piece': 'B', 'from': [eb, 0], 'to': [eb, 1], 'dir': 1}, 'source': 'user'}]
    if line_notch:
        LN.add(sp, 'A', lid, 0.5)
    if edge_notch:
        D.add_notch(sp, 'B', eb, 120 / 220)
    return sp


class Sewing(unittest.TestCase):
    """A seam along an internal line is sewn notch to notch as an outline seam is (Fable 12/19: B)."""

    def test_the_walk_pairs_a_line_notch(self):
        from ac9_cloth_sim.core import walk as W
        for rev in (False, True):
            sp = sewn(reverse=rev)
            brk = W.seam_breaks(sp, sp['seams'][0])
            self.assertEqual(len(brk), 1)
            np.testing.assert_allclose(brk[0], (100.0, 120.0), atol=0.01)
            self.assertEqual(len(W.walk(sp, sp['seams'][0])['segments']), 2)

    def test_the_build_sews_segment_by_segment(self):
        from ac9_cloth_sim.core import pattern_build as PB
        import json
        for rev in (False, True):
            pat, _ = PB.build(sewn(reverse=rev), h=10.0)
            seg = [e for e in json.loads(str(pat['ease_json'])) if 'ratio_seg' in e and e['piece'] == 'B']
            self.assertTrue(seg, 'no seam sewn notch to notch')
            r = np.asarray(seg[0]['ratio_seg'])
            self.assertAlmostEqual(float(r.max()), 1.2, places=2)        # 120 / 100 before the notches
            self.assertAlmostEqual(float(r.min()), 1.0, places=2)        # 100 / 100 after

    def test_a_closed_line_side_round_its_start(self):
        from ac9_cloth_sim.core import walk as W, pattern_build as PB
        sp = S.new_spec('t')
        D.add_polygon(sp, [[0, 0], [300, 0], [300, 300], [0, 300]], name='A')
        D.add_polygon(sp, [[500, 0], [720, 0], [720, 300], [500, 300]], name='B')
        lid = D.add_internal(sp, 'A', [[100, 100], [200, 100], [200, 200], [100, 200]], kind='shape', closed=True,
                             mirror=False)
        eb = D.piece(sp, 'B')['edges'][0]['id']
        sp['seams'] = [{'id': 'S1', 'a': {'piece': 'A', 'line': lid, 'from': 0.75, 'to': 0.25, 'wrap': 1},
                        'b': {'piece': 'B', 'from': [eb, 0], 'to': [eb, 1], 'dir': 1}, 'source': 'user'}]
        LN.add(sp, 'A', lid, 0.0)                               # 100 mm into the side, round the line's start
        D.add_notch(sp, 'B', eb, 120 / 220)
        brk = W.seam_breaks(sp, sp['seams'][0])
        np.testing.assert_allclose(brk, [(100.0, 120.0)], atol=0.01)
        pat, _ = PB.build(sp, h=10.0)
        self.assertTrue(len(pat['names']))

    def test_a_notch_on_one_side_only_builds_as_none(self):
        from ac9_cloth_sim.core import pattern_build as PB
        a, _ = PB.build(sewn(line_notch=True, edge_notch=False), h=10.0)
        b, _ = PB.build(sewn(line_notch=False, edge_notch=False), h=10.0)
        for k in a:
            if isinstance(a[k], np.ndarray) and a[k].dtype != object:
                np.testing.assert_array_equal(a[k], b[k], err_msg=k)


class Dxf(unittest.TestCase):
    def test_round_trip_keeps_id_kind_line_and_place(self):
        import os
        import tempfile
        from ac9_cloth_sim.core import dxf_out as DO, dxf_in as DI
        sp, lid = pattern()
        D.add_notch(sp, 'A', D.piece(sp, 'A')['edges'][0]['id'], 0.5)
        closed = D.add_internal(sp, 'A', [[100, 250], [200, 250], [200, 350], [100, 350]], kind='shape', closed=True,
                                mirror=False)
        LN.add(sp, 'A', closed, 0.1, kind='v')
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'a.dxf')
            DO.write(sp, path)
            back = DI.read(path)
        back = back[0] if isinstance(back, tuple) else back
        pc0, pc1 = D.piece(sp, 'A'), back['pieces'][0]
        self.assertEqual(len(pc1.get('notches') or []), 1)
        for it0 in pc0['internals']:
            it1 = next(x for x in pc1['internals'] if x['id'] == it0['id'])
            self.assertEqual([(n['id'], n['kind']) for n in LN.notches(it0)],
                             [(n['id'], n['kind']) for n in LN.notches(it1)])
            for a, b in zip(LN.notches(it0), LN.notches(it1)):
                self.assertLess(float(np.linalg.norm(LN.point(it0, a['u']) - LN.point(it1, b['u']))), 0.05)
        self.assertEqual(S.check(back), [])

    def test_two_notches_at_one_point_come_back_on_their_own_lines(self):
        import os
        import tempfile
        from ac9_cloth_sim.core import dxf_out as DO, dxf_in as DI
        sp = S.new_spec('t')
        D.add_polygon(sp, [[0, 0], [400, 0], [400, 400], [0, 400]], name='A')
        a = D.add_internal(sp, 'A', [[100, 200], [300, 200]], mirror=False)
        b = D.add_internal(sp, 'A', [[200, 100], [200, 300]], mirror=False)
        LN.add(sp, 'A', a, 0.5)
        LN.add(sp, 'A', b, 0.5)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'a.dxf')
            DO.write(sp, path)
            back = DI.read(path)
        back = back[0] if isinstance(back, tuple) else back
        pc1 = back['pieces'][0]
        for lid in (a, b):
            self.assertEqual(len(LN.notches(next(x for x in pc1['internals'] if x['id'] == lid))), 1, lid)
        self.assertEqual(S.check(back), [])


if __name__ == '__main__':
    unittest.main()
