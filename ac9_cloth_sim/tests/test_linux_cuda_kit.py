# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject misleading backend results and wrong packages before a volunteer launches Blender."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ADDON = Path(__file__).resolve().parents[1]
TOOLS = ADDON / 'tools/cuda'
sys.path.insert(0, str(TOOLS))
import check_runtime
import launch_test
import prepare_runtime


class LinuxCudaKit(unittest.TestCase):
    def info(self):
        return dict(system='Linux', machine='x86_64', python_version=[3, 12], isolated_python=True,
                    versions=dict(check_runtime.PINS), prefix='/dedicated/venv',
                    modules={'warp': '/dedicated/venv/lib/warp/__init__.py',
                             'newton': '/dedicated/venv/lib/newton/__init__.py'},
                    is_cuda=True, is_hip=False)

    def test_actual_cuda_and_pinned_private_packages_are_accepted(self):
        check_runtime.validate(self.info())

    def test_hip_cuda_compatibility_is_not_nvidia_evidence(self):
        info = self.info()
        info['is_hip'] = True
        with self.assertRaisesRegex(RuntimeError, 'NVIDIA'):
            check_runtime.validate(info)

    def test_cpu_missing_gpu_wrong_version_and_external_packages_are_rejected(self):
        cases = [dict(is_cuda=False), dict(isolated_python=False), dict(python_version=[3, 13]),
                 dict(versions={'warp-lang': '1.20.0', 'newton': '1.6.0'}),
                 dict(modules={'warp': '/system/warp/__init__.py'})]
        for change in cases:
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                check_runtime.validate(dict(self.info(), **change))

    def test_host_or_incompatible_architecture_is_rejected(self):
        for change in (dict(system='Windows'), dict(machine='aarch64')):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                check_runtime.validate(dict(self.info(), **change))

    def test_child_environment_removes_wrong_backend_and_global_python_paths(self):
        with patch.dict(os.environ, {'AC9_ALLOW_CPU': '1', 'AC9_REQUIRE_HIP': '1',
                                     'PYTHONPATH': '/other', 'PIP_TARGET': '/system',
                                     'AC9_LIFECYCLE_DIR': '/ordinary', 'AC9_TEST_FLAG': '1',
                                     'NEWTON_SETTING': 'changed', 'WP_OTHER': 'changed'}, clear=True):
            env = prepare_runtime.clean_environment(Path('/private'))
        for key in ('AC9_ALLOW_CPU', 'AC9_REQUIRE_HIP', 'PYTHONPATH', 'PIP_TARGET',
                    'AC9_LIFECYCLE_DIR', 'AC9_TEST_FLAG', 'NEWTON_SETTING', 'WP_OTHER'):
            self.assertNotIn(key, env)
        self.assertEqual(env['PIP_REQUIRE_VIRTUALENV'], '1')
        self.assertEqual(env['TMPDIR'], str(Path('/private') / 'tmp'))

    def test_blender_exit_zero_without_matching_startup_evidence_is_not_success(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('AC9_EXPERIMENT_OUTPUT')) as folder:
            root = Path(folder)
            launch = dict(runtime_python='/dedicated/venv/bin/python', package_sha256='expected')
            with self.assertRaisesRegex(RuntimeError, 'startup result'):
                launch_test.check_startup(root, launch)
            record = root / 'blender-start.json'
            for result in (dict(ok=False), dict(ok=True, selected_python='/system/python', package_sha256='expected'),
                           dict(ok=True, selected_python=launch['runtime_python'], package_sha256='wrong')):
                record.write_text(json.dumps(result), encoding='utf-8')
                with self.subTest(result=result), self.assertRaises(RuntimeError):
                    launch_test.check_startup(root, launch)
            record.write_text(json.dumps(dict(ok=True, selected_python=launch['runtime_python'],
                                             package_sha256='expected')), encoding='utf-8')
            self.assertTrue(launch_test.check_startup(root, launch)['ok'])

    def test_wrong_package_platform_markers_native_files_and_traversal_are_rejected(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('AC9_EXPERIMENT_OUTPUT')) as folder:
            root = Path(folder)
            for i, extra in enumerate(('hip_runtime.json', 'runtime_contract.json', 'wheels/other.whl',
                                       'native/other.bin', 'other.so', 'other.dll', '../escape', 'bad\\escape')):
                path = root / f'wrong-{i}.zip'
                with zipfile.ZipFile(path, 'w') as z:
                    z.writestr('blender_manifest.toml', 'id="ac9_cloth_sim"\nplatforms=["linux-x64"]\n')
                    entry = zipfile.ZipInfo(extra)
                    entry.filename = extra  # Preserve the raw separator even on Windows.
                    z.writestr(entry, 'not-used')
                with self.subTest(extra=extra), self.assertRaises(ValueError):
                    launch_test.extract_package(path, root / f'out-{i}')
                self.assertFalse((root / f'out-{i}').exists())

    def test_package_identity_and_windows_manifest_are_rejected(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('AC9_EXPERIMENT_OUTPUT')) as folder:
            root = Path(folder)
            for i, manifest in enumerate(('id="other"\nplatforms=["linux-x64"]\n',
                                          'id="ac9_cloth_sim"\nplatforms=["windows-x64"]\n')):
                path = root / f'wrong-{i}.zip'
                with zipfile.ZipFile(path, 'w') as z:
                    z.writestr('blender_manifest.toml', manifest)
                with self.assertRaises(ValueError):
                    launch_test.extract_package(path, root / f'out-{i}')


if __name__ == '__main__':
    unittest.main()
