"""CPU-only boundaries for the experimental Windows HIP build."""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import test_hip_runtime_policy as policy
import test_interpreter_selection as selection
from test_hip_runtime_policy import functions

ADDON = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NativeReduction(unittest.TestCase):
    def test_windows_cuda_native_bodies_keep_their_existing_cache_keys(self):
        # SHA256 of the real native strings in development master 4f6c8491.
        expected = {2:'927f5750642d1b808224264cd9ae7fa40c7cb17734ba7cdd96ec7cbd8cb59655',
                    4:'126ae69ff577359d8905534a87d8592f51b59d0b0f8626851361cfb7c4b48f2e',
                    8:'6cf2d212ad76cc1196744412365b28ec7729e4889c63368b83e09b7d2e69df75',
                    16:'b6e4f0650fc60ec1e647b9149a484e9a2eaa09a8f728925c441a1eec7deb7e23'}
        module = load('_hip_native_test', ADDON/'solver/native_tile_reduce.py')
        warp = types.SimpleNamespace(get_device=lambda:types.SimpleNamespace(is_hip=False))
        with patch.dict(sys.modules, warp=warp), patch.object(sys, 'platform', 'win32'):
            for width, digest in expected.items():
                self.assertEqual(hashlib.sha256(module.sum_lanes(width).encode()).hexdigest(), digest)

    def test_windows_hip_uses_the_same_reduction_without_an_environment_flag(self):
        module = load('_hip_native_test', ADDON/'solver/native_tile_reduce.py')
        warp = types.SimpleNamespace(get_device=lambda:types.SimpleNamespace(is_hip=True))
        with patch.dict(sys.modules, warp=warp), patch.dict(os.environ, {}, clear=True):
            for width in (2,4,8,16):
                with patch.object(sys, 'platform', 'linux'):
                    linux = module.sum_lanes(width)
                with patch.object(sys, 'platform', 'win32'):
                    windows = module.sum_lanes(width)
                self.assertEqual(windows, linux)
                self.assertIn('wp::warp_shuffle_down', windows)


class WindowsPolicy(unittest.TestCase):
    setUp = policy.HipRuntimePolicy.setUp
    caller_environments = policy.HipRuntimePolicy.caller_environments
    def test_marker_v2_is_platform_specific(self):
        marker = self.root/'hip_runtime.json'
        marker.write_text(json.dumps(dict(version=2,backend='hip',platform='win32')),encoding='utf-8')
        self.system.platform = 'win32'
        self.assertTrue(self.ns['hip_runtime_required']())
        self.system.platform = 'linux'
        with self.assertRaises(ValueError):
            self.ns['hip_runtime_required']()

    def test_windows_hip_sets_cold_and_warm_requirement(self):
        for env in self.caller_environments(True, platform='win32'):
            self.assertEqual(env['AC9_REQUIRE_HIP'], '1')

    def test_hip_guard_also_rejects_a_windows_cuda_or_cpu_device(self):
        self.system.platform = 'win32'
        policy.HipRuntimePolicy.test_hip_device_failure_still_stops_before_standby(self)

    def test_warm_hip_has_no_implicit_python_fallback(self):
        namespace = dict(os=os, sys=types.SimpleNamespace(platform='win32'))
        functions(ADDON/'core/session_acquire.py', ['warm_args'], namespace)
        for runtime, environment in (({'require_hip':True}, {}), (None, {'AC9_REQUIRE_HIP':'1'})):
            snapshot = dict(modules=[], pythons=[], runtime=runtime, environment=environment)
            self.assertIsNone(namespace['warm_args'](snapshot))


class WindowsSelection(unittest.TestCase):
    setUp = selection.Selection.setUp
    def test_cold_hip_has_no_implicit_python_fallback(self):
        self.prefs.newton_python = ''
        package = sys.modules[self.g['__package__']]
        package.distribution.hip_runtime_active = lambda:True
        with patch.dict(os.environ, AC9_CLOTH_SIM_PYTHON=''), patch.object(sys, 'platform', 'win32'), \
                patch.object(os.path, 'exists', side_effect=AssertionError('implicit fallback')):
            self.assertIsNone(self.fn(None))


class RuntimeBuild(unittest.TestCase):
    def test_missing_sdk_is_reported_before_any_subprocess_or_write(self):
        module = load('_hip_build_test', ADDON/'tools/hip/build_windows_runtime.py')
        with tempfile.TemporaryDirectory() as directory, patch.object(module.subprocess, 'run', side_effect=AssertionError('spawn')):
            root = Path(directory)
            before = list(root.iterdir())
            report = module.prerequisites(root, Path(sys.executable), 'gfx1100', system='nt')
            self.assertFalse(report['ok'])
            self.assertFalse(report['gpu_tested'])
            self.assertIn('Missing SDK file: include/hip/hip_runtime.h', report['errors'])
            self.assertIn('Missing SDK runtime DLL: bin/amdhip64_*.dll', report['errors'])
            self.assertEqual(before, list(root.iterdir()))

    def test_build_refuses_an_existing_nonempty_environment(self):
        module = load('_hip_build_test', ADDON/'tools/hip/build_windows_runtime.py')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            keep = root/'existing.txt'
            keep.write_text('keep', encoding='utf-8')
            with patch.object(module.subprocess, 'check_output', side_effect=AssertionError('spawn')):
                with self.assertRaisesRegex(ValueError, 'empty'):
                    module.build(types.SimpleNamespace(work_dir=root))
            self.assertEqual(keep.read_text(), 'keep')

    def test_hip_warning_does_not_query_nvidia(self):
        module = load('_hip_driver_test', ADDON/'core/driver_check.py')
        with patch.object(sys, 'platform', 'win32'), patch.object(module, 'warning', side_effect=AssertionError('NVIDIA query')):
            self.assertIsNone(module.bundled_warning(hip=True))

    def test_dll_probe_rejects_cpu_warp_wrong_package_and_newton(self):
        module = load('_hip_probe_test', ADDON/'tools/hip/check_windows_worker.py')
        root = ADDON/'tests/not-a-runtime'
        file = root/'warp/__init__.py'
        self.assertTrue(module.verify(file, root, True, '1.6.0')['hip_enabled'])
        for path, hip, version in ((file,False,'1.6.0'), (file,True,'1.7.0'), (root/'other.py',True,'1.6.0')):
            with self.assertRaises(RuntimeError):
                module.verify(path, root, hip, version)

    def test_hip_vram_does_not_reuse_a_cached_nvidia_measurement(self):
        package = types.ModuleType('_hip_vram_test')
        package.distribution = types.SimpleNamespace(hip_runtime_active=lambda:True)
        ns = dict(__package__=package.__name__, sys=types.SimpleNamespace(platform='win32'),
                  os=os, _GPU_FREE={'t':float('inf'), 'mb':16000})
        functions(ADDON/'dress.py', ['_gpu_free_mb'], ns)
        with patch.dict(sys.modules, {package.__name__:package}):
            self.assertIsNone(ns['_gpu_free_mb']())

    def test_windows_build_plan_keeps_pins_and_checks_the_loaded_worker(self):
        module = load('_hip_build_test', ADDON/'tools/hip/build_windows_runtime.py')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)/'new-build'
            sdk = Path(directory)/'sdk with spaces'
            calls = []
            sources = []
            def command(argv, *, cwd, env):
                calls.append([str(x) for x in argv])
                self.assertNotIn('PYTHONPATH', env)
                self.assertEqual(env['HIP_PATH'], str(sdk))
            def checkout_source(parent, name, repository, revision, env):
                sources.append((name, repository, revision))
                checkout = parent/name
                checkout.mkdir(parents=True, exist_ok=True)
                if name == 'warp':
                    (checkout/'warp/bin').mkdir(parents=True)
                templates = dict(rocprim='rocprim/include/rocprim/rocprim_version.hpp.in',
                                 hipcub='hipcub/include/hipcub/hipcub_version.hpp.in',
                                 rocthrust='thrust/rocthrust_version.hpp.in')
                if name in templates:
                    template = checkout/templates[name]
                    template.parent.mkdir(parents=True)
                    template.write_text('@'+name+'_VERSION_NUMBER@', encoding='utf-8')
            args = types.SimpleNamespace(work_dir=root, python=Path(sys.executable), rocm_path=sdk,
                                         arch='gfx1100', jobs=2, test_gpu=False, llvm_path=Path(directory)/'llvm')
            with patch.object(module, 'run', side_effect=command), \
                    patch.object(module, 'checkout_source', side_effect=checkout_source), \
                    patch.object(module, 'msvc_environment', side_effect=lambda env, path:env), \
                    patch.object(module.subprocess, 'check_output', return_value='3.12\n'):
                report = module.build(args)
            self.assertTrue(report['built'])
            self.assertFalse(report['gpu_tested'])
            for name, (repository, revision) in module.SOURCES.items():
                self.assertIn((name, repository, revision), sources)
            self.assertIn('check_windows_worker.py', ' '.join(calls[-1]))
            self.assertEqual((root/'warp/warp/bin/warp.dll.rocm').read_text().splitlines(), [str(sdk),'7.2'])


if __name__ == '__main__':
    unittest.main()
