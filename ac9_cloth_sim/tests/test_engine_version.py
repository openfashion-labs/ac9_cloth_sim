# SPDX-License-Identifier: GPL-3.0-or-later
"""Another extension's newer newton / warp-lang in Blender's shared wheel folder is said before a run (public issue 43).
No Blender: real package metadata and manifests in a temporary folder."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_runtime_heal as RH                                             # noqa: E402  its distribution.py loader

ROOT = Path(__file__).resolve().parents[1]
WHEELS = ('newton-1.6.0-py3-none-any.whl', 'warp_lang-1.17.0-py3-none-win_amd64.whl')
OTHER = ('newton-1.7.0-py3-none-any.whl', 'warp_lang-1.18.0-py3-none-win_amd64.whl', 'databpy-0.10.1-py3-none-any.whl')


def manifest(folder, name, wheels):
    folder.mkdir(parents=True, exist_ok=True)
    listed = ', '.join(f'"./wheels/{w}"' for w in wheels)
    (folder / 'blender_manifest.toml').write_text(f'name = "{name}"\nwheels = [{listed}]\n', encoding='utf8')


class EngineVersion(unittest.TestCase):
    def setUp(self):
        import importlib.util
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.site = self.root / 'site'
        self.repo = self.root / 'user_default'
        self.d, self.bpy, saved = RH.load()
        core = RH.ModuleType(RH.PKG + '.core')
        core.__path__ = [str(ROOT / 'core')]
        names = [RH.PKG + '.core', RH.PKG + '.core.engine_version']
        saved.update({k: sys.modules.get(k) for k in names})
        sys.modules[names[0]] = core
        self.addCleanup(self.restore, saved)
        messages = sys.modules[RH.PKG + '.messages']
        messages.message = lambda key, *args: key.format(*args)
        messages.join = lambda sep, parts: sep.join(parts)
        manifest(self.repo / RH.PKG, 'AC9 Cloth Sim', WHEELS)
        self.d.__file__ = str(self.repo / RH.PKG / 'distribution.py')
        self.enabled('bl_ext.user_default.' + RH.PKG)
        self.find = patch.object(importlib.util, 'find_spec', self.spec)
        self.find.start()
        self.addCleanup(self.find.stop)

    @staticmethod
    def restore(saved):
        for key, value in saved.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value

    def enabled(self, *modules):
        self.bpy.context.preferences = NS(addons=[NS(module=m) for m in modules], extensions=NS(repos=[
            NS(module='user_default', directory=str(self.repo), enabled=True)]))

    def spec(self, name, package=None):
        path = self.site / name / '__init__.py'
        return NS(origin=str(path)) if path.is_file() else None

    def install(self, newton='1.6.0', warp='1.17.0'):
        for module, dist, version in (('newton', 'newton', newton), ('warp', 'warp_lang', warp)):
            (self.site / module).mkdir(parents=True, exist_ok=True)
            (self.site / module / '__init__.py').write_text('')
            info = self.site / f'{dist}-{version}.dist-info'
            info.mkdir()
            (info / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: {dist.replace("_", "-")}\nVersion: {version}\n')

    def said(self, python=None):
        return self.d.engine_conflict(python or sys.executable)

    def test_the_bundled_versions_pass(self):
        self.install()
        self.assertIsNone(self.said())

    def test_newer_newton_names_the_extension_that_brought_it(self):
        self.install('1.7.0', '1.18.0')
        manifest(self.repo / 'newer', 'Newer Engine', OTHER)
        manifest(self.repo / 'plain', 'Plain', ())
        self.enabled('bl_ext.user_default.' + RH.PKG, 'bl_ext.user_default.plain', 'bl_ext.user_default.newer', 'cycles')
        text = self.said()
        self.assertIn('Disable "Newer Engine" in Preferences', text)
        self.assertIn('Newton 1.7.0 instead of 1.6.0', text)
        self.assertIn('Warp 1.18.0 instead of 1.17.0', text)
        self.assertNotIn('Plain', text)

    def test_newer_warp_alone_is_stopped(self):
        self.install(warp='1.18.0')
        manifest(self.repo / 'probe', 'Probe', OTHER[1:2])
        self.enabled('bl_ext.user_default.' + RH.PKG, 'bl_ext.user_default.probe')
        text = self.said()
        self.assertIn('Disable "Probe" in Preferences', text)
        self.assertNotIn('Newton', text)

    def test_a_disabled_or_older_extension_is_not_blamed(self):
        self.install(warp='1.18.0')
        manifest(self.repo / 'off', 'Off', OTHER)
        manifest(self.repo / 'old', 'Old', ('warp_lang-1.10.0-py3-none-win_amd64.whl',))
        self.enabled('bl_ext.user_default.' + RH.PKG, 'bl_ext.user_default.old')
        text = self.said()
        self.assertIn('Disable other physics or cloth extensions', text)
        self.assertNotIn('Off', text)
        self.assertNotIn('Old', text)

    def test_every_extension_with_a_newer_engine_is_named_at_once(self):
        self.install('1.8.0')
        for name, version in (('one', '1.8.0'), ('two', '1.7.0')):
            manifest(self.repo / name, name.title(), (f'newton-{version}-py3-none-any.whl',))
        self.enabled(*('bl_ext.user_default.' + n for n in (RH.PKG, 'one', 'two')))
        self.assertIn('Disable "One", "Two" in Preferences', self.said())

    def test_a_failure_of_the_check_itself_never_stops_the_press(self):
        self.install('1.7.0')
        from importlib import metadata
        with patch.object(metadata, 'distributions', side_effect=TypeError('broken dist-info')):
            self.assertIsNone(self.said())
        self.bpy.context.preferences = None                # naming fails: the versions are still said
        self.assertIn('Disable other physics or cloth extensions', self.said())

    def test_a_python_of_the_users_own_is_left_to_the_solver(self):
        self.install('1.7.0', '1.18.0')
        self.assertIsNone(self.said(str(self.root / 'venv' / 'python.exe')))

    def test_a_checkout_that_bundles_nothing_is_not_checked(self):
        self.install('1.7.0', '1.18.0')
        manifest(self.repo / RH.PKG, 'AC9 Cloth Sim', ())
        self.assertIsNone(self.said())

    def test_the_split_release_reads_its_contract(self):
        self.install(warp='1.18.0')
        manifest(self.repo / RH.PKG, 'AC9 Cloth Sim', ())
        (self.repo / RH.PKG / 'runtime_contract.json').write_text(
            '{"modules": {"newton": "1.6.0", "warp": "1.17.0"}}', encoding='utf8')
        self.assertIn('Warp 1.18.0 instead of 1.17.0', self.said())

    def test_missing_or_unreadable_packages_are_not_called_a_conflict(self):
        self.assertIsNone(self.said())
        self.install()
        (self.repo / RH.PKG / 'blender_manifest.toml').write_text('not toml [', encoding='utf8')
        self.assertIsNone(self.said())


class Wired(unittest.TestCase):
    def test_both_ways_into_the_solver_ask_before_they_start_it(self):
        for name, start in (('dress.py', 'self.python = newton_python(context)'), ('place_lay.py', 'py = D.newton_python(context)')):
            source = (ROOT / name).read_text(encoding='utf8')
            after = source[source.index(start):][:900]
            self.assertIn('engine_conflict(', after, name)


if __name__ == '__main__':
    unittest.main()
