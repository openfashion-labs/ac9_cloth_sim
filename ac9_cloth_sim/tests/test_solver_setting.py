# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings > Solver and Iterations: what each choice hands the solver, and what the panel shows.

Run: blender -b --factory-startup --python tests/test_solver_setting.py -- <folder holding ac9_cloth_sim>
"""
import sys
import unittest
from types import SimpleNamespace as NS

import bpy

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import ac9_cloth_sim as A
from ac9_cloth_sim import ahead_prepare as AP, ui as UI
from ac9_cloth_sim.core import presets as PR
A.register()


class Drawn:
    """A layout that notes the properties drawn."""
    def __init__(self, seen):
        self.seen = seen

    def prop(self, _data, name, **_kw):
        self.seen.append(name)

    def panel(self, *_a, **_kw):
        return Drawn(self.seen), Drawn(self.seen)

    def __getattr__(self, name):
        if name in ('row', 'column', 'box', 'split'):
            return lambda *_a, **_kw: Drawn(self.seen)
        if name.startswith('__'):
            raise AttributeError(name)
        return lambda *_a, **_kw: NS()


class SolverSetting(unittest.TestCase):
    def setUp(self):
        self.p = bpy.context.scene.ac9_cloth_sim
        for name in ('sim_solver', 'sim_iterations', 'sim_iterations_chebyshev'):
            self.p.property_unset(name)

    def cfg(self):
        return PR.solver_config(PR.resolve('', self.p, environ={}))

    def test_each_choice(self):
        self.assertEqual(self.cfg(), {'native_fused': True, 'chebyshev': {'iterations': 10}})
        self.p.sim_solver = 'FUSED'
        self.assertEqual(self.cfg(), {'native_fused': True, 'chebyshev': False, 'iterations': 20})
        self.p.sim_solver = 'ORIGINAL'
        self.assertEqual(self.cfg(), {'native_fused': False, 'chebyshev': False, 'iterations': 20})

    def test_each_kind_keeps_its_count(self):
        self.p.sim_iterations_chebyshev = 14
        self.p.sim_solver = 'ORIGINAL'
        self.p.sim_iterations = 30
        self.assertEqual(self.cfg()['iterations'], 30)
        self.p.sim_solver = 'CHEBYSHEV'
        self.assertEqual(self.cfg()['chebyshev'], {'iterations': 14})

    def test_a_change_is_a_new_preparation_and_no_resume(self):
        before = PR.resolve('', self.p, environ={})
        self.p.sim_iterations_chebyshev = 12
        self.assertNotEqual(before, PR.resolve('', self.p, environ={}))      # live_resume compares the settings
        for name in ('sim_solver', 'sim_iterations', 'sim_iterations_chebyshev'):
            self.assertIn(name, AP.PREPARE_SCALARS)

    def test_the_panel_shows_the_count_in_use(self):
        import inspect
        src = inspect.getsource(UI)
        name = next(n for n, f in inspect.getmembers(UI, inspect.isfunction) if 'sim_iterations_chebyshev' in inspect.getsource(f))
        self.assertEqual(src.count('"sim_iterations_chebyshev"'), 1)
        for kind, shown in (('CHEBYSHEV', 'sim_iterations_chebyshev'), ('ORIGINAL', 'sim_iterations')):
            self.p.sim_solver = kind
            seen = []
            getattr(UI, name)(Drawn(seen), bpy.context)
            self.assertIn('sim_solver', seen)
            self.assertEqual([n for n in seen if n.startswith('sim_iterations')], [shown])


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]])
