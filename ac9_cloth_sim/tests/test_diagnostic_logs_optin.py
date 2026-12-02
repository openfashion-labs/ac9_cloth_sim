# SPDX-License-Identifier: GPL-3.0-or-later
"""The click log and the solver lifecycle log write nothing unless Record UI Timing is on, and old logs are pruned.

No Blender: both modules are loaded from their files with only the standard library."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.L = load('lifecycle_optin_test', 'solver/lifecycle_trace.py')
        self.env = mock.patch.dict(os.environ)
        self.env.start()
        os.environ.pop('AC9_LIFECYCLE_DIR', None)
        self.addCleanup(self.env.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = os.path.join(self.tmp.name, 'session', 'lifecycle')

    def test_off_by_default_writes_nothing(self):
        self.assertEqual(self.L.directory(), '0')
        self.L.mark('event_off')
        self.assertFalse(os.path.exists(self.folder))
        self.L.set_enabled(True)          # on without a folder: still nothing
        self.assertEqual(self.L.directory(), '0')

    def test_on_writes_and_off_again_stops(self):
        self.L.set_enabled(True, self.folder)
        self.assertEqual(self.L.directory(), self.folder)
        self.L.mark('event_on')
        files = list(Path(self.folder).glob('*.jsonl'))
        self.assertEqual(len(files), 1)
        n = len(files[0].read_text().splitlines())
        self.L.set_enabled(False)
        self.L.mark('event_after')
        self.assertEqual(len(files[0].read_text().splitlines()), n)

    def test_environment_override_still_wins(self):
        os.environ['AC9_LIFECYCLE_DIR'] = '0'
        self.L.set_enabled(True, self.folder)
        self.assertEqual(self.L.directory(), '0')

    def test_prune_old_folders_only(self):
        parent = Path(self.tmp.name) / 'parent'
        old, new, kept = parent / 'old', parent / 'new', parent / 'kept'
        for p in (old, new, kept):
            p.mkdir(parents=True)
            (p / 'x.jsonl').write_text('{}\n')
        past = time.time() - 8 * 86400
        for p in (old, kept):
            os.utime(p, (past, past))
        gone = self.L.prune(str(parent), keep_days=7, keep=[str(kept)])
        self.assertEqual(gone, 1)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())
        self.assertTrue(kept.exists())

    def test_prune_missing_parent(self):
        self.assertEqual(self.L.prune(os.path.join(self.tmp.name, 'none')), 0)


class ClickLogTests(unittest.TestCase):
    def setUp(self):
        self.C = load('click_log_optin_test', 'click_log.py')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, 'clicks.log')

    def test_off_calls_through_without_reading_or_writing(self):
        calls = []

        class Op:
            bl_idname = 'x.y'

            @self.C.logged
            def invoke(self, context, event):
                calls.append('invoke')
                return {'FINISHED'}

            @self.C.logged_end
            def modal(self, context, event):
                calls.append('modal')
                return {'CANCELLED'}

        # context / event that fail on any attribute read: the off path must not touch them
        bomb = types.SimpleNamespace()
        self.assertEqual(Op().invoke(bomb, bomb), {'FINISHED'})
        self.assertEqual(Op().modal(bomb, bomb), {'CANCELLED'})
        self.assertEqual(calls, ['invoke', 'modal'])
        self.C._write({'a': 1})
        self.assertFalse(os.path.exists(self.path))
        self.assertIsNone(self.C.PATH)

    def test_on_writes_to_the_given_path_and_off_stops(self):
        self.C.set_enabled(True, self.path)
        self.C._write({'a': 1})
        self.assertEqual(len(Path(self.path).read_text().splitlines()), 1)
        self.C.set_enabled(False)
        self.assertIsNone(self.C.PATH)
        self.C._write({'a': 2})
        self.assertEqual(len(Path(self.path).read_text().splitlines()), 1)

    def test_prune(self):
        Path(self.path).write_text('{}\n')
        self.assertFalse(self.C.prune(self.path, keep_days=7))
        past = time.time() - 8 * 86400
        os.utime(self.path, (past, past))
        self.assertTrue(self.C.prune(self.path, keep_days=7))
        self.assertFalse(os.path.exists(self.path))


if __name__ == '__main__':
    unittest.main()
