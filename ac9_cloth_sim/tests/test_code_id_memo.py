# SPDX-License-Identifier: GPL-3.0-or-later
"""prepared_live.code_id remembers each solver file's text by its size and modification time: the same value as
reading every file, and an edited file is read again (no GPU, no Blender)."""
import hashlib, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

SOLVER = Path(__file__).resolve().parent.parent / 'solver'
sys.path.insert(0, str(SOLVER))
import prepared_live as PL


def fresh(root):
    d = hashlib.sha256()
    for p in sorted(Path(root).rglob('*.py')):
        d.update(p.relative_to(root).as_posix().encode('utf8')); d.update(p.read_bytes().replace(b'\r\n', b'\n'))
    return d.hexdigest()


class CodeId(unittest.TestCase):
    def test_the_solver_folder_reads_the_same(self):
        self.assertEqual(PL.code_id(), fresh(SOLVER))
        self.assertEqual(PL.code_id(), fresh(SOLVER))      # from what is remembered

    def test_an_edit_is_read_again(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); a = root / 'a.py'; b = root / 'sub' / 'b.py'; b.parent.mkdir()
            a.write_bytes(b'x = 1\r\n'); b.write_bytes(b'y = 2\n')
            old = time.time_ns() - 10_000_000_000
            for p in (a, b):
                os.utime(p, ns=(old, old))
            with patch.object(PL, '__file__', str(root / 'prepared_live.py')):
                first = PL.code_id(); self.assertEqual(first, fresh(root))
                self.assertEqual(PL.code_id(), first)
                a.write_bytes(b'x = 3\r\n'); os.utime(a, ns=(old, old))      # same size, same time: an edit that hides
                self.assertEqual(PL.code_id(), first)                       # (the one case stat cannot see)
                a.write_bytes(b'x = 30\r\n')                                 # a real save: new size and time
                self.assertEqual(PL.code_id(), fresh(root)); self.assertNotEqual(PL.code_id(), first)
                (root / 'c.py').write_bytes(b'z = 0\n')                      # a new file
                self.assertEqual(PL.code_id(), fresh(root))
                b.unlink()                                                  # and one taken away
                self.assertEqual(PL.code_id(), fresh(root))

    def test_a_file_written_just_before_it_was_read_is_read_again(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); a = root / 'a.py'; a.write_bytes(b'x = 1\n')
            with patch.object(PL, '__file__', str(root / 'prepared_live.py')):
                PL.code_id()
                st = a.stat(); a.write_bytes(b'x = 2\n'); os.utime(a, ns=(st.st_atime_ns, st.st_mtime_ns))
                self.assertEqual(PL.code_id(), fresh(root))          # mtime within 2 s of the read: not trusted


if __name__ == '__main__':
    unittest.main()
