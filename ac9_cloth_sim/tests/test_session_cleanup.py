# SPDX-License-Identifier: GPL-3.0-or-later
"""A session folder whose deletion stops half way (Windows still holds a file of the ended process) does not keep the
next run waiting. Run: python -m unittest tests/test_session_cleanup.py (no Blender)."""
import importlib
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PKG = 'ac9_session_cleanup'
package = types.ModuleType(PKG)
package.__path__ = [str(ROOT)]
sys.modules.setdefault(PKG, package)
L = importlib.import_module(PKG + '.core.live_session')
A = importlib.import_module(PKG + '.core.session_acquire')
FILES = ('session.json', 'startup.txt', 'status.json', 'warm.json')


class Ended:
    stdin = None

    def poll(self):
        return 0

    def kill(self):
        pass

    def wait(self):
        return 0


class Cleanup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        s = self.session = L.Session.__new__(L.Session)
        s.process, s.lease, s.poisoned, s.token = Ended(), None, False, 'token'
        s.temp_root = Path(temp.name).resolve()
        s.root = Path(tempfile.mkdtemp(prefix='ac9_live_session_', dir=s.temp_root))
        L.protocol.write(s.root / 'owner.json', dict(root=str(s.root.resolve()), token='token'))
        for name in FILES:
            (s.root / name).write_text('{}')
        self.held = 0

    def rmtree(self, root):
        """In Windows' order, startup.txt refused `held` times."""
        for name in sorted(os.listdir(root)):
            if name == 'startup.txt' and self.held:
                self.held -= 1
                raise PermissionError(13, 'in use', name)
            os.unlink(os.path.join(root, name))
        os.rmdir(root)

    def test_a_deletion_stopped_half_way_is_finished(self):
        self.held = 3
        with patch.object(L, 'shutil', types.SimpleNamespace(rmtree=self.rmtree)):
            A.dispose(self.session)
        self.assertFalse(self.session.root.exists())

    def test_a_file_never_let_go_does_not_hold_the_next_run(self):
        self.held = 10 ** 9
        with patch.object(L, 'shutil', types.SimpleNamespace(rmtree=self.rmtree)), patch.object(A, 'CLEANUP_S', .2):
            A.dispose(self.session)
        self.assertTrue(self.session.root.exists())

    def test_a_folder_of_another_owner_is_never_deleted(self):
        L.protocol.write(self.session.root / 'owner.json', dict(root='elsewhere', token='other'))
        with self.assertRaises(ValueError):
            self.session.cleanup()
        self.assertTrue((self.session.root / 'startup.txt').exists())


if __name__ == '__main__':
    unittest.main()
