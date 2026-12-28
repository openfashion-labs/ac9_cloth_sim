"""Boundary checks for the self-contained external Windows HIP kit."""
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ADDON = Path(__file__).resolve().parents[1]
HIP = ADDON/'tools/hip'


def load(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.path = list(sys.path)
        sys.path.insert(0,str(HIP))
        self.builder=load('_windows_kit_build', HIP/'build_windows_runtime.py')

    def tearDown(self):
        sys.path[:]=self.path

    def test_build_environment_drops_pip_targets_and_runtime_overrides(self):
        with patch.dict(os.environ, {'PIP_TARGET':'outside','pythonpath':'outside','AC9_ALLOW_CPU':'1',
                                     'NEWTON_FORCE':'1','WP_TEST':'1','GIT_DIR':'outside','GIT_INDEX_FILE':'outside',
                                     'HIP_VISIBLE_DEVICES':'1'}, clear=True):
            env=self.builder.clean_environment(Path('owned'))
        for key in ('PIP_TARGET','pythonpath','AC9_ALLOW_CPU','NEWTON_FORCE','WP_TEST','GIT_DIR','GIT_INDEX_FILE'):
            self.assertNotIn(key,env)
        self.assertEqual(env['PIP_REQUIRE_VIRTUALENV'],'1')
        self.assertEqual(env['HIP_VISIBLE_DEVICES'],'1')

    def test_check_cannot_claim_to_test_gpu(self):
        with patch.object(sys,'argv',['build','--python',sys.executable,'--arch','gfx1030','--check','--test-gpu']):
            with self.assertRaises(SystemExit) as caught:
                self.builder.main()
        self.assertEqual(caught.exception.code,2)

    def test_worker_requires_its_recorded_python(self):
        module=load('_kit_gpu', HIP/'check_gpu.py')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'build_report.json').write_text(json.dumps(dict(built=True,worker_python='different',sdk='sdk')))
            with self.assertRaises(ValueError):
                module.worker_environment(root,root/'out')

    def test_hip_zip_requires_exact_platform_marker(self):
        module=load('_kit_launch', HIP/'launch_test.py')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            archive=root/'test.zip'
            with zipfile.ZipFile(archive,'w') as output:
                output.writestr('blender_manifest.toml','id="ac9_cloth_sim"\nversion="0.8.0"\nplatforms=["windows-x64"]\n')
                output.writestr('hip_runtime.json',json.dumps(dict(version=1,backend='hip')))
            with self.assertRaises(ValueError):
                module.extract_package(archive,root/'addon',platform='win32')

    def test_linux_build_refuses_nonempty_work_before_external_tools(self):
        source=(HIP/'build_runtime.sh').read_text(encoding='utf-8')
        self.assertLess(source.index('Existing work directories'),source.index('rocm_agent_enumerator'))
        self.assertIn('UV_PYTHON_DOWNLOADS=never',source)
        self.assertNotIn('cd "$here/../../.."',source)

    def test_checker_options_never_become_solver_job_arguments(self):
        with patch.dict(sys.modules, {'warp':object(), 'numpy':object()}):
            module=load('_hip_checker_arguments',ADDON/'tests/check_hip_tiles.py')
        options=['checker','--expected-arch','gfx1030','--report','result.json']
        observed=[]
        def prewarm(path,init_globals):
            observed.append(list(sys.argv))
            self.assertTrue(init_globals['_AC9_PREWARM'])
            raise SystemExit(0)
        with patch.object(sys,'argv',options), patch.object(module.runpy,'run_path',side_effect=prewarm):
            module.prewarm(Path('solver'))
            self.assertIs(sys.argv,options)
        self.assertEqual(observed,[[str(Path('solver/newton_vbd.py'))]])

    def test_guides_ship_in_both_languages_with_real_names(self):
        docs=ADDON.parent/'docs'
        if not (docs/'gpu-testing.md').is_file():
            self.skipTest('not in the add-on repository')
        with patch.object(sys,'path',[str(ADDON/'tools'),*sys.path]):
            builder=load('_kit_builder',ADDON/'tools/build_linux_hip.py')
        catalog=(docs/'ui_text_catalog.md').read_text(encoding='utf-8')
        for setup,name in (('linux-hip','HIP_SETUP'),('windows-hip','HIP_SETUP'),('linux-cuda-testing','LINUX_CUDA_TEST')):
            with self.subTest(setup=setup), tempfile.TemporaryDirectory() as folder:
                stage=Path(folder)
                builder.copy_guides(docs,stage,setup,name)
                names={p.name for p in stage.iterdir()}
                self.assertEqual(names,{'GPU-TESTING.MD','GPU-TESTING.EN.MD','AI-GPU-TESTING-PROMPT.MD',
                                        'AI-GPU-TESTING-PROMPT.EN.MD',name+'.md',name+'.EN.MD'})
                for path in stage.iterdir():
                    for link in re.findall(r'\]\((?!https?:)([^)]+)\)',path.read_text(encoding='utf-8')):
                        self.assertIn(link,names,path.name)
                    text=re.sub(r'\[[^]]*\]\([^)]*\)','',path.read_text(encoding='utf-8'))  # without the link to the other language
                    # a guide names only files that are in the same ZIP, in its own language
                    for other in re.findall(r'(?:AI-)?GPU-TESTING(?:-PROMPT)?(?:\.EN)?\.MD',text):
                        self.assertIn(other,names,path.name)
                        self.assertEqual('.EN.' in other,'.EN.' in path.name,path.name)
        # the buttons a tester is told to press exist (the first guide named a switch that never did)
        both=r'(Back to Adjusted Shape|Keep Simulate Frames)(?:\*\*)?（([^）]+)）'
        for guide,quoted in (('gpu-testing.md',both),('ai-gpu-testing-prompt.md',both),
                             ('gpu-testing.en.md',r'\*\*(Back to [^*]+|Keep [^*]+)\*\*')):
            found=re.findall(quoted,(docs/guide).read_text(encoding='utf-8'))
            self.assertTrue(found,guide)
            for label in found:
                label=label if isinstance(label,str) else ' | '.join(label)
                self.assertTrue('| '+label+' |' in catalog,guide+' names no such button: '+label)


if __name__=='__main__':
    unittest.main()
