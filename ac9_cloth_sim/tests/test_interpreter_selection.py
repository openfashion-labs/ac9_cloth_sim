"""Interpreter selection preserves owned virtual environments and backend choices."""
import ast
import os
from pathlib import Path
import sys
import types
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PKG = '_interpreter_selection_tests'


class Selection(unittest.TestCase):
    def setUp(self):
        source = ROOT / 'dress.py'
        tree = ast.parse(source.read_text(encoding='utf8'))
        names = {'newton_python', '_python_candidates', 'compute_backend'}
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({n.name for n in functions}, names)
        self.path = os.path.abspath('owned-python.exe')
        self.prefs = NS(newton_python=self.path, portable_python='', simulation_backend='HIP')
        self.session = NS(python=self.path, poisoned=False, process=NS(poll=lambda:None))
        package = types.ModuleType(PKG)
        package.__path__ = [str(ROOT)]
        runtime = types.ModuleType(PKG + '.distribution')
        runtime.worker_blocked = lambda:False
        self.modules = patch.dict(sys.modules, {PKG:package, runtime.__name__:runtime})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.runtime = runtime
        self.g = dict(__package__=PKG, os=os, sys=sys, Path=Path, __file__=str(source),
                      DEFAULT_BACKEND='HIP', addon_prefs=lambda context:self.prefs,
                      bpy=NS(context=object(), path=NS(abspath=os.path.abspath)),
                      solver_path=lambda:None, _LIVE_SESSION=self.session,
                      _session_acquire=NS(development_python=lambda source, backend:'missing-development-python'))
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), self.g)
        self.fn = self.g['newton_python']

    def test_live_exact_interpreter_does_not_probe_filesystem(self):
        with patch.object(os.path, 'exists', side_effect=AssertionError('remote stat')), \
                patch.object(os.path, 'realpath', side_effect=AssertionError('junction lookup')):
            self.assertEqual(self.fn(None), self.path)

    def test_new_preference_is_not_replaced_by_old_worker(self):
        self.prefs.newton_python = os.path.abspath('new-python.exe')
        with patch.object(os.path, 'exists', return_value=True) as check:
            self.assertEqual(self.fn(None), self.prefs.newton_python)
        check.assert_called_once_with(self.prefs.newton_python)

    def test_dead_or_poisoned_worker_does_not_bypass_selection(self):
        for poisoned, exitcode in ((True, None), (False, 0)):
            self.session.poisoned = poisoned
            self.session.process.poll = lambda:exitcode
            with patch.object(os.path, 'exists', return_value=True) as check:
                self.assertEqual(self.fn(None), self.path)
            check.assert_called_once_with(self.path)

    def test_explicit_existing_path_does_not_resolve_development_junction(self):
        self.g['_LIVE_SESSION'] = None
        with patch.object(os.path, 'exists', return_value=True), \
                patch.object(os.path, 'realpath', side_effect=AssertionError('fallback')):
            self.assertEqual(self.fn(None), self.path)

    def test_cpu_uses_portable_environment_before_hip_preference(self):
        self.prefs.simulation_backend = 'CPU'
        self.prefs.portable_python = os.path.abspath('cpu-python')
        with patch.object(os.path, 'exists', return_value=True) as check:
            self.assertEqual(self.fn(None), self.prefs.portable_python)
        check.assert_called_once_with(self.prefs.portable_python)

    def test_vulkan_uses_bundled_interpreter_without_warp_environment_probe(self):
        self.prefs.simulation_backend = 'VULKAN'
        with patch.object(os.path, 'exists', side_effect=AssertionError('runtime probe')):
            self.assertEqual(self.fn(None), sys.executable)

    def test_runtime_repair_blocks_all_backend_starts(self):
        self.runtime.worker_blocked = lambda:True
        for backend in ('HIP', 'CPU', 'CUDA', 'VULKAN'):
            self.prefs.simulation_backend = backend
            self.assertIsNone(self.fn(None))


if __name__ == '__main__':
    unittest.main()
