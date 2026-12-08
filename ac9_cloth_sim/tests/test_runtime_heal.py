"""After Blender's "Update All" rebuilds the shared wheel folder without the runtime's wheels, the re-registered main
add-on starts the existing repair by itself (no download), and says so in the preferences when it cannot. No Blender."""
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
PKG = 'heal_fixture'


class Timers:
    def __init__(self):
        self.registered = []

    def register(self, fn, first_interval=0, persistent=False):
        self.registered.append((fn, first_interval, persistent))

    def is_registered(self, fn):
        return any(f is fn for f, *_ in self.registered)

    def unregister(self, fn):
        self.registered = [r for r in self.registered if r[0] is not fn]


def load():
    bpy = ModuleType('bpy')
    bpy.app = SimpleNamespace(timers=Timers(), online_access=True, background=False)
    bpy.types = SimpleNamespace(Operator=object)
    bpy.utils = SimpleNamespace(register_class=lambda c: None, unregister_class=lambda c: None,
                                user_resource=lambda k: str(ROOT))
    bpy.context = SimpleNamespace()
    pkg = ModuleType(PKG)
    pkg.__path__ = []
    messages = ModuleType(PKG + '.messages')
    messages.error = lambda kind, text: kind(text)
    i18n = ModuleType(PKG + '.i18n')
    i18n.CTX = 'fixture'
    i18n.tx = lambda s, *a: s
    i18n.wrap = lambda s, width: [s]
    saved = {k: sys.modules.get(k) for k in ('bpy', PKG, PKG + '.messages', PKG + '.i18n', PKG + '.distribution')}
    sys.modules.update({'bpy': bpy, PKG: pkg, PKG + '.messages': messages, PKG + '.i18n': i18n})
    spec = importlib.util.spec_from_file_location(PKG + '.distribution', ROOT / 'distribution.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module, bpy, saved


class Layout:
    def __init__(self):
        self.labels = []
        self.operators = []

    def box(self):
        return self

    def label(self, text='', **kw):
        self.labels.append(text)

    def operator(self, name, **kw):
        self.operators.append(name)


class RuntimeHeal(unittest.TestCase):
    def setUp(self):
        self.d, self.bpy, self.saved = load()
        self.repairs = []
        self.d._CONTRACT_ENABLED = True
        self.d._INSTALLING = False
        self.d._VERIFY_PENDING = False
        self.d._REPAIR = None
        self.d._MISSING = False
        self.d.runtime_enabled = lambda context: True
        self.d.dependencies_present = lambda: False
        self.d._workers_released = lambda: True
        self.d.begin_repair = lambda context, **kw: self.repairs.append(context)
        self.notices = []
        self.d._HEAL_NOTIFY = None
        self.d._notify = lambda message, icon='INFO': self.notices.append(message)

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    def test_missing_packages_start_one_repair(self):
        self.assertIsNone(self.d.heal_after_load())
        self.assertEqual(len(self.repairs), 1)
        self.assertTrue(self.d._MISSING)

    def test_present_packages_do_nothing(self):
        self.d.dependencies_present = lambda: True
        self.d.heal_after_load()
        self.assertEqual(self.repairs, [])
        self.assertFalse(self.d._MISSING)

    def test_no_repair_without_split_build_runtime_or_while_busy(self):
        cases = [('_CONTRACT_ENABLED', False), ('_INSTALLING', True), ('_VERIFY_PENDING', True),
                 ('_REPAIR', SimpleNamespace(busy=True, state='staging'))]
        for name, value in cases:
            with self.subTest(name):
                old = getattr(self.d, name)
                setattr(self.d, name, value)
                self.d.heal_after_load()
                setattr(self.d, name, old)
        self.d.runtime_enabled = lambda context: False
        self.d.heal_after_load()

        def dev_checkout(context):
            raise RuntimeError('Split installation requires an extension repository')
        self.d.runtime_enabled = dev_checkout
        self.d.heal_after_load()
        self.assertEqual(self.repairs, [])

    def test_running_simulation_is_left_alone_but_flagged(self):
        self.d._workers_released = lambda: False
        self.d.heal_after_load()
        self.assertEqual(self.repairs, [])
        self.assertTrue(self.d._MISSING)

    def test_failed_start_leaves_the_notice(self):
        def refuse(context, **kw):
            raise RuntimeError('Another extension operation is in progress')
        self.d.begin_repair = refuse
        self.d.heal_after_load()
        layout = Layout()
        self.d.draw(layout, None)
        self.assertIn('The physics engine files are missing; press Repair Runtime', layout.labels)
        self.assertIn('ac9_cloth.runtime_repair', layout.operators)

    def test_notice_hides_while_repairing_and_after(self):
        self.d._MISSING = True
        for state, busy in (('staging', True), ('ready', False)):
            self.d._REPAIR = SimpleNamespace(state=state, busy=busy, cancellable=False)
            layout = Layout()
            self.d.draw(layout, None)
            self.assertNotIn('The physics engine files are missing; press Repair Runtime', layout.labels)

    def test_press_starts_the_repair_when_register_never_saw_it(self):
        # another extension's "Update All" removed the packages; this add-on was not re-registered
        def start(context, **kw):
            self.repairs.append(context)
            self.d._REPAIR = SimpleNamespace(busy=True, state='staging')
        self.d.begin_repair = start
        self.assertEqual(self.d.launch_error(), self.d.HEAL_STARTED_PRESS)
        self.assertEqual(len(self.repairs), 1)
        self.assertEqual(self.d.launch_error(), 'The runtime is being prepared; please wait')  # pressed again meanwhile
        self.assertEqual(len(self.repairs), 1)
        self.assertEqual(self.notices, [])  # the press reports it; no second popup
        self.d._heal_finished('ready')
        self.assertEqual(self.notices, [self.d.HEAL_DONE_PRESS])

    def test_automatic_repair_says_when_it_ends(self):
        self.d.heal_after_load()
        self.assertEqual(self.notices, [])  # no popup at the start (Blender kept it open over the preferences)
        self.d._heal_finished('ready')
        self.assertEqual(self.notices, [self.d.HEAL_DONE])
        self.d._heal_finished('ready')  # once only
        self.assertEqual(len(self.notices), 1)

    def test_failure_is_told_and_cancel_is_quiet(self):
        self.d._HEAL_NOTIFY = 'auto'
        self.d._heal_finished('failed')
        self.assertEqual(self.notices, ["Runtime repair failed; use Blender's installer"])
        self.d._HEAL_NOTIFY = 'auto'
        self.d._heal_finished('cancelled')
        self.assertEqual(len(self.notices), 1)
        self.d._heal_finished('ready')  # a repair the user started from the preferences: no popup
        self.assertEqual(len(self.notices), 1)

    def test_press_without_a_repair_keeps_the_old_message(self):
        self.d._workers_released = lambda: False
        self.assertEqual(self.d.launch_error(), 'Simulation runtime is unavailable; open add-on preferences')
        self.assertEqual(self.repairs, [])

    def test_unexpected_start_error_is_reported_not_raised(self):
        def broken(context, **kw):
            raise AttributeError('private helper changed')
        self.d.begin_repair = broken
        self.assertIsNone(self.d.heal_after_load())
        self.assertTrue(self.d._MISSING)

    def test_notice_goes_to_the_preferences_window(self):
        area = lambda kind: SimpleNamespace(type=kind)
        main = SimpleNamespace(screen=SimpleNamespace(areas=[area('VIEW_3D')]))
        prefs = SimpleNamespace(screen=SimpleNamespace(areas=[area('PREFERENCES')]))
        wm = SimpleNamespace(windows=[main, prefs])
        self.assertIs(self.d._notice_window(wm, SimpleNamespace(window=None)), prefs)
        wm.windows = [main]
        self.assertIs(self.d._notice_window(wm, SimpleNamespace(window=None)), main)

    def test_register_schedules_one_check(self):
        self.d.contract = lambda: {'wheels': []}
        sys.modules[PKG + '.solver.runtime_guard'] = SimpleNamespace(pending_journals=lambda root: [])
        sys.modules[PKG + '.solver'] = ModuleType(PKG + '.solver')
        try:
            self.d.register()
            self.d.register()
            fns = [f for f, *_ in self.bpy.app.timers.registered if f is self.d.heal_after_load]
            self.assertEqual(len(fns), 1)
            self.d.unregister()
            self.assertFalse(self.bpy.app.timers.is_registered(self.d.heal_after_load))
        finally:
            sys.modules.pop(PKG + '.solver.runtime_guard', None)
            sys.modules.pop(PKG + '.solver', None)


if __name__ == '__main__':
    unittest.main()
