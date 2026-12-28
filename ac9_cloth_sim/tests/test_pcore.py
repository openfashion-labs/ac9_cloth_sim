"""core/pcore.fast_sets reads the CPU's own description (SYSTEM_CPU_SET_INFORMATION) instead of a mask written for
one machine: the fastest efficiency class when there are two and it is half the CPU or at least 8, else nothing
(the rule of solver/process_tree.prefer_fast_cores). And the speed-up switches are set only with a window and never
over a value already set (speed_switches.apply). No Blender."""
import importlib, os, sys, types, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
package = types.ModuleType('_pcore_core')
package.__path__ = [str(ROOT / 'core')]
sys.modules[package.__name__] = package
P = importlib.import_module(package.__name__ + '.pcore')
spec = importlib.util.spec_from_file_location('_speed_switches', ROOT / 'speed_switches.py')
SW = importlib.util.module_from_spec(spec); spec.loader.exec_module(SW)


def entry(set_id, eff, size=32):
    b = bytearray(size)
    b[0:4] = size.to_bytes(4, 'little')            # Type 0 (CpuSetInformation)
    b[8:12] = set_id.to_bytes(4, 'little')
    b[18] = eff
    return bytes(b)


def cpu(p, e):
    """p fast and e slow logical processors."""
    return b''.join([entry(256 + i, 1) for i in range(p)] + [entry(256 + p + i, 0) for i in range(e)])


class FastSets(unittest.TestCase):
    def test_hybrid_desktop(self):                    # 8P with two threads each + 12E
        self.assertEqual(P.fast_sets(cpu(16, 12)), list(range(256, 272)))

    def test_one_class(self):
        self.assertIsNone(P.fast_sets(b''.join(entry(256 + i, 0) for i in range(16))))

    def test_few_fast_cores_left_alone(self):         # 2P (4 threads) + 8E laptop
        self.assertIsNone(P.fast_sets(cpu(4, 8)))

    def test_half_is_enough(self):
        self.assertEqual(len(P.fast_sets(cpu(6, 6))), 6)

    def test_off_without_the_switch(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('AC9_PCORE', None)
            self.assertIsNone(P.pin_here())


class Switches(unittest.TestCase):
    def test_background_sets_nothing(self):
        with patch.dict(os.environ, {}, clear=False):
            for k in SW.ON:
                os.environ.pop(k, None)
            self.assertEqual(SW.apply(True), [])
            self.assertFalse(any(k in os.environ for k in SW.ON))

    def test_window_sets_the_unset_ones_only(self):
        with patch.dict(os.environ, {}, clear=False):
            for k in SW.ON:
                os.environ.pop(k, None)
            os.environ['AC9_PLAN_AHEAD'] = '0'           # the person's own value wins
            made = SW.apply(False)
            self.assertNotIn('AC9_PLAN_AHEAD', made)
            self.assertEqual(os.environ['AC9_PLAN_AHEAD'], '0')
            self.assertEqual(os.environ['AC9_PLAN_AHEAD'], '0')
            self.assertNotIn('AC9_EDIT_AHEAD', os.environ)   # show waits for its undo fix
            # the mesher DLL's mark too, where this copy ships it on Windows (tests/test_native_mesh_shipped)
        made = [k for k in made if k != 'AC9_NATIVE_MESH_DLL']
        self.assertEqual(sorted(made), sorted(k for k in SW.ON if k != 'AC9_PLAN_AHEAD'))


class FastStartTurnsThemOff(unittest.TestCase):
    """Preferences > Fast Simulation Start off turns the speed-ups off too (Fable REVIEW_fable_final_merge must 4): the
    three places that act ask dress.fast_start, and resume ahead is not forced on by a variable."""

    def test_the_places_ask_fast_start(self):
        import ast
        for f, fn in (('resume_ahead.py', 'enabled'), ('plan_ahead.py', 'enabled'), ('draft_tool.py', 'show_ahead')):
            tree = ast.parse((ROOT / f).read_text(encoding='utf-8'))
            node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn)
            self.assertIn('fast_start', ast.unparse(node), f)

    def test_resume_ahead_not_forced(self):
        self.assertNotIn('AC9_RESUME_AHEAD', SW.ON)


if __name__ == '__main__':
    unittest.main()
