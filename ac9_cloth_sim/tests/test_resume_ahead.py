# SPDX-License-Identifier: GPL-3.0-or-later
"""resume_ahead.py's parts that need no Blender: a saved result's new place written over the old one in a folder made
ahead (the only difference AC9_VERIFY_RESUME found, job.json mesh.from_job), and the folder's own path left out when
two folders are compared."""
import json, os, sys, tempfile, types, unittest

import importlib.util
sys.modules.setdefault('bpy', types.SimpleNamespace(app=types.SimpleNamespace(
    background=True, handlers=types.SimpleNamespace(persistent=lambda f: f))))
_ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_pkg = types.ModuleType('_ra_pkg'); _pkg.__path__ = [_ADDON]; sys.modules['_ra_pkg'] = _pkg   # its .core imports, not
_spec = importlib.util.spec_from_file_location('_ra_pkg.resume_ahead', os.path.join(_ADDON, 'resume_ahead.py'))  # __init__
RA = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(RA)


class Moved(unittest.TestCase):
    def test_from_job_named_anew(self):
        with tempfile.TemporaryDirectory() as d:
            old, new = os.path.join(d, 'recovery', 'j1'), os.path.join(d, 'beside', 'j1')
            info = {'dir': os.path.join(d, 'ahead'), 'mesh': {'h_mm': 6.0, 'from_job': old}, 'names': ['a']}
            os.makedirs(info['dir'])
            with open(os.path.join(info['dir'], 'job.json'), 'w', encoding='utf-8') as fh:
                json.dump(info, fh)
            a = dict(info=info, cj=old)
            RA._moved(a, new)
            self.assertEqual(a['info']['mesh']['from_job'], new)
            self.assertEqual(a['info']['dir'], os.path.join(d, 'ahead'))
            with open(os.path.join(info['dir'], 'job.json'), encoding='utf-8') as fh:
                self.assertEqual(json.load(fh)['mesh']['from_job'], new)

    def test_another_result_not_taken(self):
        # an undo back to the result before: another folder name, not the same one saved elsewhere (Fable A)
        a = dict(info={'dir': 'x', 'mesh': {'from_job': 'C:/r/j2'}}, cj='C:/r/j2')
        RA._A['ahead'] = None
        self.assertIs(RA._moved(a, 'D:/b/j1'), False)

    def test_same_place_untouched(self):
        a = dict(info={'dir': 'x', 'mesh': {'from_job': 'j'}}, cj='j')
        RA._moved(a, 'j')
        self.assertEqual(a['info']['mesh']['from_job'], 'j')

    def test_carried_from_a_result_saved_since(self):
        # 3D Follows Edits off: the edit carried ahead from a result moved beside the .blend after its Stop. The
        # carried folder's and the press's folder's job.json name its new place, as the press's own carry would
        with tempfile.TemporaryDirectory() as d:
            old, new = os.path.join(d, 'recovery', 'j1'), os.path.join(d, 'beside', 'j1')
            cd, pd = os.path.join(d, 'j1_edit'), os.path.join(d, 'ahead')
            for f, body in ((cd, {'from': old, 'root': old}), (pd, {'mesh': {'from_job': cd}, 'x': old})):
                os.makedirs(f)
                with open(os.path.join(f, 'job.json'), 'w', encoding='utf-8') as fh:
                    json.dump(body, fh)
            a = dict(info={'dir': pd, 'x': old}, carried={'d': cd, 'job': old}, cj0=old, cj=cd)
            self.assertIs(RA._carried_moved(a, new), True)
            self.assertEqual((a['cj0'], a['carried']['job'], a['info']['x']), (new, new, new))
            with open(os.path.join(cd, 'job.json'), encoding='utf-8') as fh:
                self.assertEqual(json.load(fh), {'from': new, 'root': new})
            with open(os.path.join(pd, 'job.json'), encoding='utf-8') as fh:
                self.assertEqual(json.load(fh), {'mesh': {'from_job': cd}, 'x': new})

    def test_carried_from_another_result_not_taken(self):
        a = dict(info={'dir': 'x'}, carried={'d': 'y', 'job': 'C:/r/j2'}, cj0='C:/r/j2')
        self.assertIs(RA._carried_moved(a, 'D:/b/j1'), False)
        self.assertIs(RA._carried_moved(dict(a), 'C:/r/j2'), True)

    def test_a_carried_folder_not_taken_is_removed(self):
        removed = []
        was = RA._remove
        RA._remove = removed.append
        try:
            RA._A['ahead'] = dict(info={'dir': 'p'}, carried={'d': 'c'})
            RA.discard('changed')
            RA._A['ahead'] = dict(info={'dir': 'p2'}, carried={'d': 'c2'}, carried_taken=True)
            RA.discard('changed')                  # taken by a press: the garment names it now
        finally:
            RA._remove = was
        self.assertEqual(removed, ['p', 'c', 'p2'])

    def test_a_longer_path_that_only_starts_alike_is_kept_whole(self):
        self.assertEqual(RA._swap({'p': 'C:/j1x/f', 'q': 'C:/j1/f'}, 'C:/j1/', 'D:/k/'), {'p': 'C:/j1x/f', 'q': 'D:/k/f'})


class Enabled(unittest.TestCase):
    def test_off_by_default_and_forced_by_env(self):
        old = os.environ.pop('AC9_RESUME_AHEAD', None)
        try:
            self.assertFalse(RA.enabled())
            os.environ['AC9_RESUME_AHEAD'] = '1'
            self.assertTrue(RA.enabled())
            os.environ['AC9_RESUME_AHEAD'] = '0'
            self.assertFalse(RA.enabled())
        finally:
            os.environ.pop('AC9_RESUME_AHEAD', None)
            if old is not None:
                os.environ['AC9_RESUME_AHEAD'] = old


class CarryWait(unittest.TestCase):
    """_poll while a pattern edit's carry is still on its thread (make returns 'wait'): asked again until 10 s after
    the edit, then given up once for that edit; the next edit waits anew (Fable REVIEW_fable_carried_ahead must 2)."""
    def setUp(self):
        from unittest.mock import patch
        self.now, self.lite, self.calls, self.marks = 0.0, ('edit', 1), [], []
        saved = dict(RA._A)
        self.addCleanup(lambda: (RA._A.clear(), RA._A.update(saved)))
        RA._A.update(ahead=None, lite=None, t=0.0, armed=True, polling=True, made_for=None, wait_t=None,
                     gave_up=False, to_build=None)
        RA._A.pop('carried_kept', None)
        env = {'AC9_EDIT_AHEAD_TRY': '1'}
        p = patch.dict(os.environ, env); p.start(); self.addCleanup(p.stop)
        os.environ.pop('AC9_EDIT_AHEAD_SPLIT', None)
        for name, value in (('enabled', lambda: True), ('_running', lambda: False), ('_archive_busy', lambda: False),
                            ('_busy', lambda c: False), ('_lite', lambda c: self.lite),
                            ('make', lambda c: self.calls.append(self.now) or 'wait'),
                            ('_mark', lambda e, **k: self.marks.append(e))):
            q = patch.object(RA, name, value); q.start(); self.addCleanup(q.stop)
        q = patch.object(RA.time, 'monotonic', lambda: self.now); q.start(); self.addCleanup(q.stop)
        if not hasattr(RA.bpy, 'context'):
            RA.bpy.context = None
            self.addCleanup(delattr, RA.bpy, 'context')

    def poll_at(self, t):
        self.now = t
        RA._poll()

    def test_given_up_after_10_s_then_the_next_edit_waits_anew(self):
        self.poll_at(0.0)                      # the edit seen: still from here
        for t in (0.1, 0.2, 5.0, 9.9):
            self.poll_at(t)
        self.assertEqual(self.calls, [0.1, 0.2, 5.0, 9.9])
        self.poll_at(10.2)                     # given up
        self.poll_at(10.3)
        self.poll_at(12.0)
        self.assertEqual(self.calls[-1], 10.2)
        self.assertEqual(self.marks.count('resume_ahead_skip'), 1)
        self.lite = ('edit', 2)                # the next edit: not given up at its first wait
        self.poll_at(20.0)
        self.poll_at(20.1)
        self.poll_at(25.0)
        self.assertEqual(self.calls[-2:], [20.1, 25.0])
        self.assertEqual(self.marks.count('resume_ahead_skip'), 1)

    def test_a_folder_carried_on_the_turn_before_is_removed_by_the_next_edit(self):
        with tempfile.TemporaryDirectory() as d:
            removed = []
            from unittest.mock import patch
            with patch.object(RA, '_remove', removed.append):
                RA._A['carried_kept'] = (self.lite, {'d': d})
                RA._A['lite'] = self.lite
                self.poll_at(0.0)                  # the same edit: kept for make's turn
                self.assertEqual(removed, [])
                self.lite = ('edit', 2)
                self.poll_at(0.1)
            self.assertEqual(removed, [d])
            self.assertNotIn('carried_kept', RA._A)


class Norm(unittest.TestCase):
    def test_own_folder_left_out(self):
        self.assertEqual(RA._norm({'a': ['C:\\d\\s1\\config.json', 3]}, 'C:\\d'), {'a': ['<d>\\s1\\config.json', 3]})


if __name__ == '__main__':
    unittest.main()
