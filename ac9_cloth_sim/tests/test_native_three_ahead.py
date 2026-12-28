"""The batch plan made ahead from a garment's structure (solver/native_three_ahead.py), CPU only, no GPU context:
the plan is the one the press's build makes from the same index arrays, it lands in the plan store under the press's
key, and the gate turns away a last result whose logged key or seam hinge rows its structure does not give."""
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np


class Array:
    def __init__(self, values, **kwargs):
        self.values = np.asarray(values, dtype=np.int32).copy()

    def numpy(self):
        return self.values.copy()

    @property
    def size(self):
        return self.values.size


def grid(n, offset):
    """An n x n vertex grid's triangles, indices from offset."""
    tris = []
    for r in range(n - 1):
        for c in range(n - 1):
            a = offset + r * n + c
            tris += [[a, a + 1, a + n], [a + 1, a + n + 1, a + n]]
    return tris


def structure(n=5):
    """Two n x n pieces, the right edge of the first stitched to the left edge of the second."""
    F = np.array(grid(n, 0) + grid(n, n * n), np.int32)
    E = np.array([[r * n + n - 1, n * n + r * n] for r in range(n)], np.int32)
    flat = np.zeros((2 * n * n, 2), np.float32)
    return dict(F=F, E_st=E, flat=flat, offs=np.array([0, n * n]))


class PlanAheadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        solver = str(Path(__file__).resolve().parents[1] / 'solver')
        if solver not in sys.path:
            sys.path.insert(0, solver)
        cls.modules = patch.dict(sys.modules, {'warp': NS(array=Array)})
        cls.modules.start()
        for name in ('native_experimental_coloring', 'native_three_automatic', 'native_three_ahead'):
            sys.modules.pop(name, None)
        cls.A = importlib.import_module('native_three_ahead')
        cls.C = importlib.import_module('native_three_cache')

    @classmethod
    def tearDownClass(cls):
        cls.modules.stop()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ac9_plan_ahead_test_')
        self.root = Path(self.temp.name).resolve()
        self.env = patch.dict(os.environ, {'AC9_NATIVE_PLAN_CACHE_DIR': str(self.root / 'plans'),
                                           'AC9_LIFECYCLE_DIR': '0'})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _job(self, s, key=None, rows=None, cfg=None, name='job'):
        """A last result folder whose run logged key and hinge rows (by default what its structure gives)."""
        job = self.root / name
        (job / 's1').mkdir(parents=True, exist_ok=True)
        np.savez(job / 'scene.idx.npz', Xinit=np.zeros((len(s['flat']), 3)), **s)
        with np.load(job / 'scene.idx.npz') as z:
            m, n_rows = self.A.structure_model(z)
        log = dict(native_three=dict(cache=dict(key=key or self.C.input_key(m, None))),
                   seam_bend=dict(hstar_rows=n_rows if rows is None else rows))
        (job / 's1' / 'run_log.json').write_text(json.dumps(log), encoding='utf-8')
        (job / 's1' / 'config.json').write_text(json.dumps(cfg or dict(native_three=True, hstar_rows=True)),
                                                 encoding='utf-8')
        return str(job)

    def _run(self, s, job, name='out'):
        path = self.root / f'{name}.npz'
        np.savez(path, **s)
        return self.A.main(str(path), job, str(self.root / f'{name}.json'))

    def test_plan_made_kept_and_the_same_as_from_the_model(self):
        s = structure()
        job = self._job(s)
        edited = structure(6)                               # the edit: another mesh, the same kind of garment
        res = self._run(edited, job)
        self.assertEqual(res.get('status'), 'made', res)
        self.assertTrue(res['saved'])
        self.assertGreater(res['hstar_rows'], 0)            # the seam's hinge rows are in the plan's rows
        m, _ = self.A.structure_model(_Z(edited))
        kept = self.C.load(res['key'], m.particle_count)
        self.assertIsNotNone(kept)
        # the same functions on the same arrays as the press's build: the same membership
        from native_experimental_coloring import ColoringPlan
        from native_stencil_arrays import model_stencils
        from native_three_automatic import find_three
        proper = ColoringPlan(m, None, array_neighbors=True, reduce_steps=2000, compact_budget=2000,
                              compact_stop_at_budget=True)
        st, _ = model_stencils(m, None, proper.colors >= 0, unique=True)
        colors, search = find_three(st, proper.colors)
        self.assertTrue(np.array_equal(colors, kept))
        self.assertEqual(search['membership_sha256'], res['membership_sha256'])
        again = self._run(edited, job, 'again')
        self.assertEqual(again.get('status'), 'kept', again)

    def test_gate_turns_away_what_the_structure_does_not_give(self):
        s = structure()
        for kw, why in ((dict(key='0' * 64), 'key differs'), (dict(rows=999), 'hinge rows'),
                        (dict(cfg=dict(native_three=True, hstar_rows=False)), 'not Native 3')):
            with self.subTest(why=why):
                res = self._run(structure(6), self._job(s, name=why.replace(' ', '_'), **kw), why.replace(' ', '_'))
                self.assertIn(why, res.get('skip', ''), res)
                self.assertNotIn('key', res)

    def test_no_run_log_is_a_skip_not_an_error(self):
        res = self._run(structure(), str(self.root / 'missing'))
        self.assertEqual(res.get('skip'), 'no run log')
        self.assertTrue((self.root / 'out.json').exists())


    def test_kept_process_makes_the_latest_and_ends_with_stdin(self):
        import subprocess
        job = self._job(structure())
        reqs = []
        for i, n in enumerate((6, 7)):
            path = self.root / f'serve{i}.npz'
            np.savez(path, **structure(n))
            reqs.append([str(path), job, str(self.root / f'serve{i}.json')])
        script = str(Path(__file__).resolve().parents[1] / 'solver' / 'native_three_ahead.py')
        p = subprocess.Popen([sys.executable, script, '--serve'], stdin=subprocess.PIPE, env=dict(os.environ))
        try:
            p.stdin.write(json.dumps(reqs[0]).encode() + b'\n')
            p.stdin.flush()
            import time
            deadline = time.monotonic() + 120
            while not (self.root / 'serve0.json').exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            p.stdin.write(json.dumps(reqs[1]).encode() + b'\n')
            p.stdin.close()                             # the process makes the last one, then ends
            self.assertEqual(p.wait(timeout=120), 0)
        finally:
            if p.poll() is None:
                p.kill()
        for i in (0, 1):
            res = json.loads((self.root / f'serve{i}.json').read_text(encoding='utf-8'))
            self.assertEqual(res.get('status'), 'made', res)


class _Z(dict):
    @property
    def files(self):
        return list(self)


if __name__ == '__main__':
    unittest.main()
