"""The mesher's DLL the add-on ships (native/ac9_mesh.dll, core/native_mesh.py; DECISIONS
cloth-sim-native-mesh-dll-ship-2026-12-22): built from the source beside it (the two hashes in native/BUILD.json, written
by tools/build_native_mesh.py), no path of the building PC inside it, the same bits as the Python when loaded (Windows),
named by default only in a Blender with a window and never over a value already set ('0' keeps the Python).
Blender-less."""
import hashlib, importlib, json, os, re, sys, types, unittest
from pathlib import Path
from unittest import mock

ADDON = Path(__file__).resolve().parents[1]
NATIVE = ADDON / 'native'

package = types.ModuleType('_native_mesh_shipped_core')
package.__path__ = [str(ADDON / 'core')]
sys.modules[package.__name__] = package
_saved = os.environ.pop('AC9_NATIVE_MESH_DLL', None)       # the module itself on the Python steps
try:
    PB = importlib.import_module(package.__name__ + '.pattern_build')
finally:
    if _saved is not None:
        os.environ['AC9_NATIVE_MESH_DLL'] = _saved
NM = importlib.import_module(package.__name__ + '.native_mesh')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Shipped(unittest.TestCase):
    def test_built_from_the_source_beside_it(self):
        rec = json.loads((NATIVE / 'BUILD.json').read_text(encoding='utf-8'))
        self.assertEqual(rec['source_sha256'], sha(NATIVE / 'native_mesh.rs'),
                         'native_mesh.rs changed: build the DLL again (tools/build_native_mesh.py)')
        self.assertEqual(rec['dll_sha256'], sha(NATIVE / NM.DLL_NAME))
        self.assertEqual(NM.shipped_dll(), str((NATIVE / NM.DLL_NAME).resolve()))

    def test_only_the_recorded_files(self):
        self.assertEqual(sorted(p.name for p in NATIVE.iterdir()),
                         sorted(['BUILD.json', 'NOTICE.txt', 'native_mesh.rs', NM.DLL_NAME]))

    def test_no_path_of_the_building_pc(self):
        b = (NATIVE / NM.DLL_NAME).read_bytes()
        self.assertEqual(re.findall(rb'[A-Za-z]:[\\/][^\x00]{2,60}', b), [])
        for word in (rb'Users', rb'.pdb', rb'AppData', rb'experiments'):
            self.assertNotIn(word, b)

    def test_source_carries_the_license(self):
        self.assertTrue((NATIVE / 'native_mesh.rs').read_text(encoding='utf-8').startswith(
            '// SPDX-License-Identifier: GPL-3.0-or-later'))

    @unittest.skipUnless(os.name == 'nt', 'a Windows x64 library')
    def test_loads_with_the_python_bits(self):
        restore, events = NM.install(PB, NM.shipped_dll(), kernels=NM.SHIPPED_KERNELS)
        try:
            check = [e for e in events if e.get('kind') == 'relax_block_check']
            self.assertTrue(check and check[-1].get('same'), events)
            self.assertTrue([e for e in events if e.get('kind') == 'install'][-1]['block'])
            self.assertFalse([e for e in events if e.get('fallback')], events)
        finally:
            restore()

    def test_events_kept_bounded(self):
        ev = NM.Events()
        ev.append(dict(kind='install'))
        for i in range(3 * NM.Events.KEEP):
            ev.append(dict(kind='lay', i=i))
        self.assertLessEqual(len(ev), 2 * NM.Events.KEEP + 1)
        self.assertEqual(ev[0]['kind'], 'install')
        self.assertEqual(ev[-1]['i'], 3 * NM.Events.KEEP - 1)


class Loading(unittest.TestCase):
    def test_loaded_from_a_copy_outside_the_add_on(self):
        # Windows locks a loaded DLL: loading the add-on's own file would block updating or removing the add-on
        own = NM.shipped_dll()
        copy = NM.chosen_dll(NM.SHIPPED)
        self.assertNotEqual(Path(copy).resolve().parent, Path(own).resolve().parent)
        self.assertFalse(str(Path(copy).resolve()).startswith(str(ADDON.resolve())))
        self.assertEqual(sha(copy), sha(own))
        self.assertEqual(NM.chosen_dll(NM.SHIPPED), copy)        # made once

    @unittest.skipUnless(os.name == 'nt', 'a Windows x64 library')
    def test_the_add_on_file_can_go_while_the_copy_is_loaded(self):
        # what updating or removing the add-on does while Blender runs: replace and delete the DLL in its folder
        import ctypes, shutil, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            own = Path(tmp) / 'native' / NM.DLL_NAME
            own.parent.mkdir()
            shutil.copyfile(NM.shipped_dll(), own)
            lib = ctypes.CDLL(NM.loadable_copy(own))
            self.assertTrue(hasattr(lib, 'ac9_lay'))
            own.write_bytes(b'updated')
            own.unlink()
            shutil.rmtree(own.parent)
            self.assertFalse(own.parent.exists())

    def test_off_values(self):
        for v in (None, '', '0'):
            self.assertIsNone(NM.chosen_dll(v))
        self.assertEqual(NM.chosen_dll('X:/some.dll'), 'X:/some.dll')

    def test_empty_value_is_off(self):
        pkg = types.ModuleType('_native_mesh_empty_core')
        pkg.__path__ = [str(ADDON / 'core')]
        sys.modules[pkg.__name__] = pkg
        with mock.patch.dict(os.environ, {'AC9_NATIVE_MESH_DLL': ''}):
            pb = importlib.import_module(pkg.__name__ + '.pattern_build')
        self.assertEqual(pb.NATIVE_EVENTS, [])

    @unittest.skipUnless(os.name == 'nt', 'a Windows x64 library')
    def test_shipped_mark_loads_with_no_fallback(self):
        pkg = types.ModuleType('_native_mesh_mark_core')
        pkg.__path__ = [str(ADDON / 'core')]
        sys.modules[pkg.__name__] = pkg
        with mock.patch.dict(os.environ, {'AC9_NATIVE_MESH_DLL': NM.SHIPPED}):
            pb = importlib.import_module(pkg.__name__ + '.pattern_build')
        inst = [e for e in pb.NATIVE_EVENTS if e.get('kind') == 'install']
        self.assertTrue(inst and not inst[-1].get('fallback') and inst[-1]['block'], pb.NATIVE_EVENTS[:3])
        self.assertNotIn(str(ADDON.resolve()), inst[-1]['dll'])


class Blocked(unittest.TestCase):
    def test_a_dll_that_cannot_load_leaves_the_python_and_says_so(self):
        import contextlib, io, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / NM.DLL_NAME
            bad.write_bytes(b'MZ not a library')      # what a blocked or damaged file looks like to the loader
            pkg = types.ModuleType('_native_mesh_blocked_core')
            pkg.__path__ = [str(ADDON / 'core')]
            sys.modules[pkg.__name__] = pkg
            out = io.StringIO()
            with mock.patch.dict(os.environ, {'AC9_NATIVE_MESH_DLL': str(bad)}), contextlib.redirect_stdout(out):
                pb = importlib.import_module(pkg.__name__ + '.pattern_build')
        self.assertTrue(pb.NATIVE_EVENTS[0].get('fallback'))
        self.assertEqual(pb._relax.__module__, pb.__name__)      # the Python mesher's own
        self.assertIn('the native mesher was not loaded', out.getvalue())


class Default(unittest.TestCase):
    def setUp(self):
        pkg = types.ModuleType('_speed_switches_pkg')
        pkg.__path__ = [str(ADDON)]
        sys.modules[pkg.__name__] = pkg
        sys.modules[pkg.__name__ + '.core'] = package
        sys.modules[pkg.__name__ + '.core.native_mesh'] = NM
        self.SS = importlib.import_module(pkg.__name__ + '.speed_switches')

    def run_apply(self, env, background=False, nt=True):
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(self.SS, 'WINDOWS', nt):
            made = self.SS.apply(background)
            return made, os.environ.get('AC9_NATIVE_MESH_DLL')

    def test_named_with_a_window_on_windows(self):
        made, v = self.run_apply({})
        self.assertIn('AC9_NATIVE_MESH_DLL', made)
        self.assertEqual(v, NM.SHIPPED)              # a mark each process resolves, not a path

    def test_not_set_by_a_background_blender_nor_off_windows(self):
        # a background Blender does not set it itself; one started by a windowed Blender inherits 'shipped' (meant)
        self.assertIsNone(self.run_apply({}, background=True)[1])
        self.assertIsNone(self.run_apply({}, nt=False)[1])

    def test_a_value_set_wins(self):
        self.assertEqual(self.run_apply({'AC9_NATIVE_MESH_DLL': '0'})[1], '0')


if __name__ == '__main__':
    unittest.main()
