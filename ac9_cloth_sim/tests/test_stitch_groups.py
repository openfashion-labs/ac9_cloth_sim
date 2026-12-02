"""Several layers sewn on one line: the pairs that stitches pull together without a stitch between them."""
from pathlib import Path
import sys
import unittest
SOLVER = Path(__file__).resolve().parents[1] / 'solver'
sys.path.insert(0, str(SOLVER))
from stitch_groups import stitch_group_pairs


class StitchGroups(unittest.TestCase):
    def test_two_layers_add_nothing(self):
        # a plain seam: every point is in one stitch only
        pairs, info = stitch_group_pairs([(0, 10), (1, 11), (2, 12)])
        self.assertEqual(pairs, [])
        self.assertEqual(info['groups_3plus'], 0)

    def test_three_layers_on_one_line(self):
        # band point 0 sewn to placket A point 10 and placket B point 20: A and B are pulled together, not stitched
        pairs, info = stitch_group_pairs([(0, 10), (0, 20), (1, 11), (1, 21)])
        self.assertEqual(pairs, [(10, 20), (11, 21)])
        self.assertEqual(info, {'groups_3plus': 2, 'pairs_added': 2, 'largest': 3, 'too_big': 0})

    def test_four_layers_and_corner(self):
        # 4 layers on one point (chain through a third piece), and a corner where 4 pieces meet in a ring
        pairs, _ = stitch_group_pairs([(0, 10), (10, 20), (20, 30)])
        self.assertEqual(pairs, [(0, 20), (0, 30), (10, 30)])
        pairs, _ = stitch_group_pairs([(1, 2), (2, 3), (3, 4), (4, 1)])
        self.assertEqual(pairs, [(1, 3), (2, 4)])

    def test_reversed_direct_stitch_is_direct(self):
        pairs, _ = stitch_group_pairs([(10, 0), (0, 20), (20, 10)])
        self.assertEqual(pairs, [])

    def test_skipped_stitch_does_not_join(self):
        # a skipped stitch (the solver's bound-local pairs) neither joins groups nor gets a pair; it still counts as direct
        skip = lambda a, b: {a, b} == {0, 20}
        pairs, _ = stitch_group_pairs([(0, 10), (0, 20)], skip)
        self.assertEqual(pairs, [])
        pairs, _ = stitch_group_pairs([(0, 10), (10, 20), (0, 20)], skip)
        self.assertEqual(pairs, [])

    def test_too_big_group_left_alone(self):
        pairs, info = stitch_group_pairs([(0, i) for i in range(1, 10)], max_group=5)
        self.assertEqual(pairs, [])
        self.assertEqual((info['largest'], info['too_big']), (10, 1))

    def test_resident_rebuilds_when_switched(self):
        # Keep the Live Model reuses the filters only while the structure key is the same; switching the grouping
        # (or its rings) on a kept model must change the key so the filters are made again, as for filter_rings
        import resident_runner as RR
        saved = RR._digest
        RR._digest = lambda *a, **k: 'x'
        try:
            base = {'filter_rings': 2}
            keys = [RR.structure_key('i', 'a', dict(base, **c)) for c in
                    ({}, {'stitch_group_filter': False}, {'stitch_group_rings': 2}, {'filter_rings': 1})]
        finally:
            RR._digest = saved
        self.assertEqual(len(set(keys)), 4)

    def test_solver_uses_the_pairs(self):
        # the added pairs reach all three filters: point-triangle, edge-edge and the guard's seam crossings
        src = (SOLVER / 'newton_vbd.py').read_text(encoding='utf-8')
        self.assertIn('from stitch_groups import stitch_group_pairs', src)
        self.assertIn('for a, b in _GRP_EXTRA:', src)
        self.assertEqual(src.count('enumerate(E_FILT)'), 2)
        self.assertIn("cfg.get('stitch_group_filter', True)", src)


if __name__ == '__main__':
    unittest.main()
