"""HIP package policy must not reject unrelated Linux/CUDA source users."""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ADDON = Path(__file__).resolve().parents[1]


def functions(path, names, namespace):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if {n.name for n in nodes} != set(names):
        raise AssertionError('Missing function under test')
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)


class HipRuntimePolicy(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.environ.get('AC9_EXPERIMENT_OUTPUT'))
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.system = types.SimpleNamespace(platform='linux', executable=sys.executable,
                                             version_info=sys.version_info)
        self.ns = dict(Path=Path, json=json, sys=self.system, __file__=str(self.root/'distribution.py'),
                       _HIP_REQUIRED=False, _CONTRACT_ENABLED=False)
        functions(ADDON/'distribution.py', ['hip_runtime_required', 'runtime_environment_snapshot',
                  'apply_runtime_environment', 'runtime_environment'], self.ns)
        self.identity = dict(json=json, hashlib=hashlib)
        functions(ADDON/'solver/prepared_live.py', ['environment_id'], self.identity)

    def caller_environments(self, required, inherited=None, platform='linux'):
        self.ns['_HIP_REQUIRED'] = required
        self.system.platform = platform
        inherited = dict(inherited or {})
        distribution = types.SimpleNamespace(**{n:self.ns[n] for n in
            ('apply_runtime_environment', 'runtime_environment')})
        package = types.ModuleType('_hip_scope_test')
        package.__path__ = []
        package.distribution = distribution
        system_os = types.SimpleNamespace(environ=dict(inherited), path=os.path, pathsep=os.pathsep)
        cold = dict(os=system_os, sys=self.system, __package__=package.__name__,
                    _trace_dir=lambda:str(self.root), solver_path=lambda:[], resident_live=lambda:False,
                    JA=types.SimpleNamespace(worker_temp=lambda context:str(self.root/'tmp')),
                    bpy=types.SimpleNamespace(context=None))
        functions(ADDON/'dress.py', ['solver_process_env'], cold)
        warm = dict(os=system_os, sys=self.system, Path=Path, json=json,
                    __package__=package.__name__+'.core',
                    preload_config=types.SimpleNamespace(choose=lambda *a:{}, materialize=lambda x:x),
                    job_workspace=types.SimpleNamespace(work_root=lambda *a:self.root))
        functions(ADDON/'core/session_acquire.py', ['warm_args'], warm)
        snapshot = dict(modules=[], pythons=[sys.executable], source=str(ADDON/'dress.py'),
                        executable=sys.executable, jobs=[], physical={}, native=True,
                        environment=dict(inherited), work_dir=str(self.root), temp=str(self.root),
                        resident=False, runtime=self.ns['runtime_environment_snapshot']())
        with patch.dict(sys.modules, {package.__name__:package}):
            first = cold['solver_process_env'](sys.executable, {})
            second = warm['warm_args'](snapshot)[1]
        self.assertEqual(inherited, system_os.environ)
        self.assertEqual(self.identity['environment_id'](first), self.identity['environment_id'](second))
        return first, second

    def test_normal_linux_does_not_force_hip_in_cold_or_warm_launch(self):
        for env in self.caller_environments(False):
            self.assertNotIn('AC9_REQUIRE_HIP', env)

    def test_hip_package_forces_hip_in_both_launches(self):
        for env in self.caller_environments(True, {'AC9_REQUIRE_HIP':'0'}):
            self.assertEqual(env['AC9_REQUIRE_HIP'], '1')

    def test_explicit_hip_requirement_is_preserved(self):
        for env in self.caller_environments(False, {'AC9_REQUIRE_HIP':'1'}):
            self.assertEqual(env['AC9_REQUIRE_HIP'], '1')

    def test_normal_windows_keeps_its_existing_launch_policy(self):
        for env in self.caller_environments(False, platform='win32'):
            self.assertNotIn('AC9_REQUIRE_HIP', env)

    def test_frozen_snapshot_does_not_recheck_policy_or_read_files(self):
        self.ns['_HIP_REQUIRED'] = True
        snapshot = self.ns['runtime_environment_snapshot']()
        self.ns['_HIP_REQUIRED'] = False
        with patch.object(Path, 'read_text', side_effect=AssertionError('worker read')):
            env = self.ns['apply_runtime_environment'](sys.executable, {}, snapshot)
        self.assertEqual(env, {'AC9_REQUIRE_HIP':'1'})

    def test_different_hip_policy_cannot_reuse_worker_identity(self):
        identity = self.identity['environment_id']
        self.assertNotEqual(identity({}), identity({'AC9_REQUIRE_HIP':'1'}))

    def test_marker_is_optional_and_strict(self):
        marker = self.root/'hip_runtime.json'
        self.assertFalse(self.ns['hip_runtime_required']())
        marker.write_text(json.dumps({'version':1,'backend':'hip'}), encoding='utf-8')
        self.assertTrue(self.ns['hip_runtime_required']())
        for text in ('{}', '{"version":2,"backend":"hip"}', 'broken'):
            marker.write_text(text, encoding='utf-8')
            with self.assertRaises(ValueError):
                self.ns['hip_runtime_required']()

    def test_windows_split_runtime_guard_is_unchanged(self):
        self.system.platform = 'win32'
        env = self.ns['apply_runtime_environment']('external-python', {'AC9_RUNTIME_SITE':'old'},
                                                  {'root':str(self.root),'locks':['one.lock']})
        self.assertEqual(env['AC9_RUNTIME_GUARD'], '1')
        self.assertEqual(env['AC9_RUNTIME_LOCKS'], '["one.lock"]')
        self.assertNotIn('AC9_RUNTIME_SITE', env)
        self.assertNotIn('AC9_REQUIRE_HIP', env)

    def test_marker_rejects_windows_and_mixed_runtime_contract(self):
        (self.root/'hip_runtime.json').write_text('{"version":1,"backend":"hip"}', encoding='utf-8')
        self.system.platform = 'win32'
        with self.assertRaises(ValueError):
            self.ns['hip_runtime_required']()
        self.system.platform = 'linux'
        (self.root/'runtime_contract.json').write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'standalone'):
            self.ns['hip_runtime_required']()

    def test_dedicated_garment_check_explicitly_requests_hip(self):
        tree = ast.parse((ADDON/'tests/check_hip_garment.py').read_text(encoding='utf-8'))
        policy = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign) and
                      any(isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and
                          t.value.id == 'env' and isinstance(t.slice, ast.Constant) and
                          t.slice.value == 'AC9_REQUIRE_HIP' for t in n.targets))
        ns = {'env': {}}
        exec(compile(ast.Module(body=[policy], type_ignores=[]), '<garment-policy>', 'exec'), ns)
        self.assertEqual(ns['env'], {'AC9_REQUIRE_HIP':'1'})

    def test_hip_device_failure_still_stops_before_standby(self):
        source = ast.parse((ADDON/'solver/newton_vbd.py').read_text(encoding='utf-8'))
        assignment = next(n for n in source.body if isinstance(n, ast.Assign) and
                          any(isinstance(t,ast.Name) and t.id=='_REQUIRE_HIP' for t in n.targets))
        index = source.body.index(assignment)
        guard = source.body[index+1]
        self.assertIsInstance(guard, ast.If)
        for available in (False, True):
            ns = dict(sys=self.system, os=types.SimpleNamespace(environ={'AC9_REQUIRE_HIP':'1'}),
                      wp=types.SimpleNamespace(get_device=lambda:types.SimpleNamespace(is_hip=available)))
            code = compile(ast.Module(body=[assignment,guard],type_ignores=[]), '<device-guard>', 'exec')
            if available:
                exec(code,ns)
            else:
                with self.assertRaisesRegex(SystemExit, 'No HIP device'):
                    exec(code,ns)

    def test_linux_builder_marks_staged_package_only(self):
        builder = ADDON/'tools/build_linux_hip.py'
        spec = importlib.util.spec_from_file_location('_hip_builder_under_test', builder)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        before = (ADDON/'blender_manifest.toml').read_bytes()
        calls = []
        def extension_cli(command, **kwargs):
            calls.append(command)
            if 'build' in command:
                stage = Path(command[command.index('--source-dir')+1])
                marker = json.loads((stage/'hip_runtime.json').read_text())
                self.assertEqual(marker, {'version':1,'backend':'hip'})
                manifest = module.tomllib.loads((stage/'blender_manifest.toml').read_text())
                self.assertEqual(manifest['platforms'], ['linux-x64'])
                self.assertNotIn('wheels', manifest)
                self.assertIn('/native/', manifest['build']['paths_exclude_pattern'])
                self.assertIn('solver/native_tile_reduce.py', (stage/'THIRD_PARTY_NOTICES.txt').read_text(encoding='utf-8'))
                Path(command[command.index('--output-filepath')+1]).write_bytes(b'packaging-call-fixture')
            return subprocess.CompletedProcess(command,0)
        with patch.object(sys,'argv',[str(builder),'--output-dir',str(self.root)]), \
                patch.object(module.subprocess,'run',side_effect=extension_cli):
            module.main()
        self.assertEqual(len(calls),2)
        self.assertIn('validate',calls[1])
        self.assertEqual((ADDON/'blender_manifest.toml').read_bytes(),before)
        self.assertFalse((ADDON/'hip_runtime.json').exists())

    def test_builder_copies_only_allowed_files_and_refuses_recursive_staging(self):
        builder = ADDON/'tools/build_linux_hip.py'
        spec = importlib.util.spec_from_file_location('_hip_builder_copy_test', builder)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        source = self.root/'source'
        (source/'nested').mkdir(parents=True)
        (source/'wheels').mkdir()
        (source/'nested/keep.py').write_text('kept', encoding='utf-8')
        for name in module.BUNDLED_BLEND_FILES:
            (source/name).write_bytes(b'bundled-asset-fixture')
        for path in ('private.blend', 'private.blend1', 'UPPER.BLEND', 'backup.BLEND1', 'runtime_contract.json', 'wheels/wrong.whl', '.hidden'):
            (source/path).write_text('excluded', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'outside'):
            module.stage_source(source, source/'recursive')
        self.assertFalse((source/'recursive').exists())
        target = self.root/'stage'
        module.stage_source(source, target)
        self.assertEqual(sorted(p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()),
                         sorted(['nested/keep.py', *module.BUNDLED_BLEND_FILES]))
        for name in module.BUNDLED_BLEND_FILES:
            self.assertEqual((target/name).read_bytes(), (source/name).read_bytes())


if __name__=='__main__':
    unittest.main()
