"""Draft (core/draft_mesh, user 2026-12-21): the draft distance of a finish distance, the pieces' distances while it
is on (small pieces at the finish distance, own distances times the draft's factor) and a build with Draft off left
exactly as before. No Blender (Fable REVIEW_fable_draft_impl must 4)."""
import importlib, sys, types, unittest
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
package = types.ModuleType('_draft_mesh_core')
package.__path__ = [str(ROOT / 'core')]
sys.modules[package.__name__] = package
PB = importlib.import_module(package.__name__ + '.pattern_build')
DM = importlib.import_module(package.__name__ + '.draft_mesh')


def rect(name, x, w, height, own=None):
    q = [[x, 0.], [x + w, 0.], [x + w, height], [x, height]]
    p = {'name': name, 'edges': [{'id': str(i), 'pts': [q[i], q[(i + 1) % 4]]} for i in range(4)]}
    if own:
        p['mesh_mm'] = own
    return p


def spec(small_own=None, big_own=None):
    side = lambda n: {'piece': n, 'from': ['0', 0.], 'to': ['0', 1.], 'dir': 1}
    return {'name': 'draft', 'pieces': [rect('A', 0, 180., 240., big_own), rect('B', 300, 180., 240.),
                                        rect('S', 600, 60., 60., small_own)],
            'seams': [{'id': 's', 'a': side('A'), 'b': side('B'), 'enabled': True}]}


def arrays(pat):
    return {k: v for k, v in pat.items() if isinstance(v, np.ndarray)}


def by_piece(pat):
    hs = pat.get('h_by_piece')
    return dict(zip(pat['names'], [float(v) for v in hs])) if hs is not None else {}


class DraftDistance(unittest.TestCase):
    def tearDown(self):
        DM.FINE[0] = None

    def test_draft_of_a_finish_distance(self):
        self.assertEqual(DM.draft_mm(6.0), 12.0)
        for f in (3.0, 4.0, 5.0, 8.0, 12.0):        # only the measured pair is on (4 and 5 fail to mesh, 12/21)
            self.assertIsNone(DM.draft_mm(f), f)

    def test_sim_mm_sets_the_finish_distance_only_while_on(self):
        self.assertEqual(DM.sim_mm(6.0, True), 12.0)
        self.assertEqual(DM.FINE[0], 6.0)
        self.assertEqual(DM.sim_mm(6.0, False), 6.0)
        self.assertIsNone(DM.FINE[0])
        self.assertEqual(DM.sim_mm(5.0, True), 5.0)  # no draft at 5 mm: the finish distance, no small-piece rule
        self.assertIsNone(DM.FINE[0])

    def test_piece_distance(self):
        big, small = 180. * 240., 60. * 60.
        self.assertEqual(DM.piece_mm(None, 6.0, 12.0, big), 12.0)
        self.assertEqual(DM.piece_mm(5.0, 6.0, 12.0, big), 10.0)     # own 5 at 6 -> 10 at 12
        self.assertEqual(DM.piece_mm(None, 6.0, 12.0, small), 6.0)   # too few points at 12: the finish distance
        self.assertEqual(DM.piece_mm(9.0, 6.0, 12.0, small), 9.0)    # ... or its own when coarser
        self.assertEqual(DM.piece_mm(4.0, 6.0, 12.0, small), 6.0)

    def test_outline_area(self):
        self.assertAlmostEqual(DM.outline_area([[0, 0], [10, 0], [10, 5], [0, 5]]), 50.0)


class DraftBuild(unittest.TestCase):
    def setUp(self):
        PB.CACHE_DIR = None
        PB._INTERIOR.clear()
        DM.FINE[0] = None

    def tearDown(self):
        DM.FINE[0] = None

    def assertSame(self, a, b):
        a, b = arrays(a), arrays(b)
        self.assertEqual(sorted(a), sorted(b))
        for k in a:
            self.assertTrue(np.array_equal(a[k], b[k]), k)

    def test_off_builds_as_before(self):
        before, _ = PB.build(spec(), 6.)
        DM.sim_mm(6.0, True)                         # Draft read on, but this build is at the finish distance
        PB._INTERIOR.clear()
        at_finish, _ = PB.build(spec(), 6.)
        self.assertSame(before, at_finish)

    def test_small_piece_kept_at_the_finish_distance(self):
        DM.sim_mm(6.0, True)
        pat, rep = PB.build(spec(), 12.)
        h = by_piece(pat)
        self.assertEqual(h.get('A'), 12.0)
        self.assertEqual(h.get('S'), 6.0)
        self.assertTrue(any('small pieces kept' in r for r in rep))

    def test_own_distance_scaled(self):
        DM.sim_mm(6.0, True)
        pat, rep = PB.build(spec(big_own=5.0), 12.)
        self.assertEqual(by_piece(pat).get('A'), 10.0)
        self.assertTrue(any('own distances scaled' in r for r in rep))

    def test_without_draft_twelve_is_twelve(self):
        pat, _ = PB.build(spec(), 12.)               # 12 mm asked as the finish distance: no small-piece rule
        self.assertNotIn(6.0, by_piece(pat).values())


class DraftReachesTheChild(unittest.TestCase):
    def test_build_ahead_child_gets_the_finish_distance(self):
        # the preparation child builds with the press's rule (must 1): the request carries FINE and the child sets it
        src = (ROOT / 'ahead_prepare.py').read_text(encoding='utf-8')
        self.assertIn("meta['draft_fine']=DM.FINE[0]", src)
        self.assertIn("DM.FINE[0]=meta.get('draft_fine')", src)


if __name__ == '__main__':
    unittest.main()
