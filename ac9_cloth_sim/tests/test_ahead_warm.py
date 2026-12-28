"""The warm preparation child (ahead_prepare.serve, AC9_AHEAD_WARM=1) without Blender: it ends when its parent ends
or when it is asked to, and each request may write only inside its own folder (and the child's serving folder)."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import ahead_prepare as AP                                    # noqa: E402  stdlib only at import

SERVE = ("import sys; sys.path.insert(0, sys.argv[1]); import ahead_prepare as AP; "
         "AP.serve(sys.argv[2], int(sys.argv[3]))")


class WarmChildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / 'inbox').mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def serve(self, parent_pid):
        return subprocess.Popen([sys.executable, '-c', SERVE, str(ROOT), str(self.dir), str(parent_pid)])

    def ends_within(self, p, seconds):
        try:
            p.wait(timeout=seconds)
            return True
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            return False

    def test_it_ends_when_its_parent_ends(self):
        parent = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        child = self.serve(parent.pid)
        time.sleep(1.5)
        self.assertIsNone(child.poll())                       # waiting while the parent lives
        parent.kill(); parent.wait()
        self.assertTrue(self.ends_within(child, 5))

    def test_it_ends_when_asked(self):
        child = self.serve(os.getpid())
        time.sleep(1.0)
        self.assertIsNone(child.poll())
        (self.dir / 'stop').write_text('1')
        self.assertTrue(self.ends_within(child, 5))

    def test_a_request_writes_only_in_its_own_folder(self):
        a, b, serve = self.dir / 'a', self.dir / 'b', self.dir / 'serve'
        for d in (a, b, serve):
            d.mkdir()
        try:
            AP._ALLOWED[:] = [str(a), str(serve)]
            AP._audit('open', (str(a / 'x.json'), 'w', 0))
            AP._audit('open', (str(serve / 'cache' / 'y'), 'wb', 0))
            AP._audit('open', (str(b / 'x.json'), 'r', 0))      # reading anywhere is fine
            with self.assertRaises(ValueError):
                AP._audit('open', (str(b / 'x.json'), 'w', 0))
            with self.assertRaises(ValueError):
                AP._audit('os.replace', (str(a / 'x'), str(b / 'x')))
            AP._ALLOWED[:] = [str(b), str(serve)]               # the next request: the one before is closed
            AP._audit('os.mkdir', (str(b / 'out'),))
            with self.assertRaises(ValueError):
                AP._audit('os.remove', (str(a / 'x.json'),))
            with self.assertRaises(ValueError):
                AP._audit('open', (str(self.dir.parent / 'elsewhere.txt'), 'a', 0))
        finally:
            AP._ALLOWED[:] = []

    def test_a_cancelled_request_gets_an_answer_and_its_folder_goes(self):
        # the parent gives a request up: the cancel file is read before the work starts, and the folder is removed
        # only once the child answered
        base = Path(tempfile.gettempdir()) / 'ac9_ahead_prepare'
        base.mkdir(exist_ok=True)
        root = Path(tempfile.mkdtemp(prefix='test_', dir=base))
        (root / 'owner.json').write_text('{"schema": %d, "token": "t"}' % AP.SCHEMA)
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
        try:
            task = AP.WarmTask(root, 't', child, None, 1, 0.0)
            self.assertIsNone(task.poll())
            task.abort()
            self.assertTrue((root / 'cancel').exists())
            time.sleep(0.3)
            self.assertTrue(root.exists())                    # no answer yet: kept
            (root / 'result.json').write_text('{}')
            for _ in range(50):
                if not root.exists():
                    break
                time.sleep(0.1)
            self.assertFalse(root.exists())
        finally:
            child.kill(); child.wait()


if __name__ == '__main__':
    unittest.main()
