"""solver/resident_runner._strings_with (the ready build's walk for the globals that hold its folder) gives exactly the
places _strings_with_ref gives, in the same order: random nests of containers, objects, numbers, numpy values and
strings, shared containers at two depths, the limit hit or not; AC9_VERIFY_READY_WALK=1 fails on a difference."""
import os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'solver'))
import numpy as np
import resident_runner as R

NEEDLE = os.path.normcase('d:/w/job')


class _O:
    pass


def _make(rng, d=0):
    k = rng.random()
    if d > 3 or k < 0.3:
        return rng.choice([1, 2.5, True, None, b'x', 'abc', 'D:/w/job/out/x', 'D:/W/JOB/out', np.zeros(3), np.float64(1),
                           np.int64(3), np.int32(2), np.str_('D:/w/job/q'), np.bytes_(b'x'), len, (1, 2),
                           (np.int32(1), 3), ('D:/w/job/t', 1)])
    if k < 0.5:
        return [_make(rng, d + 1) for _ in range(rng.randint(0, 12))]
    if k < 0.6:
        return tuple(_make(rng, d + 1) for _ in range(rng.randint(0, 5)))
    if k < 0.62:
        return {(rng.randint(0, 9), rng.randint(0, 9)) for _ in range(6)}
    if k < 0.65:
        return {rng.choice(['a', 'b', 'D:/w/job/out/k']) + str(i) for i in range(5)}
    if k < 0.85:
        return {('k%d' % i if rng.random() < 0.9 else i): _make(rng, d + 1) for i in range(rng.randint(0, 8))}
    o = _O()
    for i in range(rng.randint(0, 4)):
        setattr(o, 'a%d' % i, _make(rng, d + 1))
    return o


class ReadyWalk(unittest.TestCase):
    def test_same_places(self):
        rng = random.Random(1)
        for _ in range(300):
            shared = _make(rng)
            g = {'g%d' % i: _make(rng) for i in range(6)}
            g.update(s1=shared, s2=[shared, shared], deep=[[[[shared]]]], big=list(range(5000)) + ['D:/w/job/out/z'])
            for limit in (0, 3, 100000):
                self.assertEqual(R._strings_with(g, NEEDLE, limit=limit), R._strings_with_ref(g, NEEDLE, limit=limit))

    def test_verify_flag(self):
        os.environ['AC9_VERIFY_READY_WALK'] = '1'
        try:
            self.assertEqual(R._strings_with({'a': ['D:/w/job/x']}, NEEDLE, limit=10), ['a[0]'])
        finally:
            del os.environ['AC9_VERIFY_READY_WALK']

    def test_skipped_roots(self):
        g = {'SEAM_TRI': {1: {(0, 1)}}, 'ring': [{1, 2}], 'out': 'D:/w/job/x', '__builtins__': {'p': 'D:/w/job'}}
        self.assertEqual(R.ready_holders(g, NEEDLE), ['out'])
        os.environ['AC9_VERIFY_READY_WALK'] = '1'
        try:
            self.assertEqual(R.ready_holders(g, NEEDLE), ['out'])
            g['efilter'] = {3: ['D:/w/job/y']}            # a skipped root that holds the folder: the check fails
            with self.assertRaises(AssertionError):
                R.ready_holders(g, NEEDLE)
        finally:
            del os.environ['AC9_VERIFY_READY_WALK']


if __name__ == '__main__':
    unittest.main()
