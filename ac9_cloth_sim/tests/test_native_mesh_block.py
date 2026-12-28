"""The Rust relax block (core/native_mesh.py, the development switch AC9_NATIVE_MESH_DLL): install checks it against
the Python steps on a small input and leaves it out when they differ; through the block the mesher's relax gives the
Python bits for whole and short blocks, no points and no steps; a refusal in the middle starts again from the input,
never from what a block wrote. Skipped without a DLL (the release has none)."""
import importlib, os, sys, types, unittest
from pathlib import Path
import numpy as np

DLL = os.environ.get('AC9_NATIVE_MESH_DLL', '')
KERNELS = ('lay', 'polygon', 'pairs', 'relax', 'segments')

package = types.ModuleType('_native_mesh_block_core')
package.__path__ = [str(Path(__file__).resolve().parents[1] / 'core')]
sys.modules[package.__name__] = package
_saved = os.environ.pop('AC9_NATIVE_MESH_DLL', None)       # the module itself on the Python steps
try:
    PB = importlib.import_module(package.__name__ + '.pattern_build')
finally:
    if _saved is not None:
        os.environ['AC9_NATIVE_MESH_DLL'] = _saved
NM = importlib.import_module(package.__name__ + '.native_mesh')


@unittest.skipUnless(DLL and os.path.isfile(DLL), 'no native mesher DLL (AC9_NATIVE_MESH_DLL)')
class RelaxBlock(unittest.TestCase):
    def setUp(self):
        self.python_relax = PB._relax
        self.restore, self.events = NM.install(PB, DLL, kernels=KERNELS)

    def tearDown(self):
        self.restore()

    def blocks(self):
        return [e for e in self.events if e.get('kind') == 'relax_block']

    def test_install_checks_the_block(self):
        check = [e for e in self.events if e.get('kind') == 'relax_block_check']
        self.assertEqual(check[-1].get('same'), True)
        self.assertTrue([e for e in self.events if e.get('kind') == 'install'][-1]['block'])

    def test_same_bits_as_python(self):
        fixed, inner, h, feat = NM.self_check_input()
        for iters in (1, 7, 8, 9, 16, 21):
            before = len(self.blocks())
            a = PB._relax(fixed, inner.copy(), h, feat, iters=iters)
            self.assertGreater(len(self.blocks()), before, iters)
            self.restore()
            b = PB._relax(fixed, inner.copy(), h, feat, iters=iters)
            self.restore, self.events = NM.install(PB, DLL, kernels=KERNELS)
            self.assertEqual(np.asarray(a).tobytes(), np.asarray(b).tobytes(), iters)

    def test_no_points_and_no_steps(self):
        fixed, inner, h, feat = NM.self_check_input()
        self.assertEqual(len(PB._relax(fixed, inner[:0].copy(), h, feat)), 0)
        same = PB._relax(fixed, inner.copy(), h, feat, iters=0)
        self.assertEqual(np.asarray(same).tobytes(), inner.tobytes())

    def test_refusal_in_the_middle_starts_from_the_input(self):
        fixed, inner, h, feat = NM.self_check_input()
        self.restore()
        want = PB._relax(fixed, inner.copy(), h, feat, iters=24)
        self.restore, self.events = NM.install(PB, DLL, kernels=KERNELS)
        native_pairs, calls = PB._pairs, [0]

        def refuse_third(P, r):
            calls[0] += 1
            if calls[0] == 3:                      # two blocks have written into the working copy by now
                raise NM.NativeRejected('test refusal')
            return native_pairs(P, r)
        PB._pairs = refuse_third
        given = inner.copy()
        got = PB._relax(fixed, given, h, feat, iters=24)
        self.assertEqual(calls[0] >= 3, True)
        self.assertEqual(given.tobytes(), inner.tobytes())          # the caller's array untouched
        self.assertTrue([e for e in self.events if e.get('kind') == 'relax' and e.get('fallback')])
        self.assertEqual(np.asarray(got).tobytes(), np.asarray(want).tobytes())

    def test_a_block_that_refuses_is_left_out(self):
        self.restore()
        real = NM.block_self_check

        def refusing(relax, fallback):
            pairs = PB._pairs
            PB._pairs = lambda P, r: (_ for _ in ()).throw(NM.NativeRejected('test'))
            try:
                return real(relax, fallback)          # the same bits, through the Python fallback
            finally:
                PB._pairs = pairs
        NM.block_self_check = refusing
        try:
            self.restore, self.events = NM.install(PB, DLL, kernels=KERNELS)
        finally:
            NM.block_self_check = real
        self.assertFalse([e for e in self.events if e.get('kind') == 'install'][-1]['block'])

    def test_a_differing_block_is_left_out(self):
        self.restore()
        real = NM.block_self_check
        NM.block_self_check = lambda relax, fallback: False
        try:
            self.restore, self.events = NM.install(PB, DLL, kernels=KERNELS)
        finally:
            NM.block_self_check = real
        self.assertFalse([e for e in self.events if e.get('kind') == 'install'][-1]['block'])
        fixed, inner, h, feat = NM.self_check_input()
        PB._relax(fixed, inner.copy(), h, feat, iters=16)
        self.assertEqual(self.blocks(), [])


if __name__ == '__main__':
    unittest.main()
