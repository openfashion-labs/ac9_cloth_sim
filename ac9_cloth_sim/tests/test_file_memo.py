"""solver/file_memo: a digest is kept for the same .npz file (a hard link too) once it is not just written, made again
for a file written again, never kept for other files or a file written within YOUNG_S (Fable REVIEW_fable_stage1_show
A.1)."""
import os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'solver'))
import file_memo


class FileMemo(unittest.TestCase):
    def setUp(self):
        file_memo._MEMO.clear(); self.d = tempfile.mkdtemp(); self.n = 0

    def make(self, p):
        self.n += 1
        with open(p, 'rb') as fh:
            return fh.read().hex()

    def write(self, name, data, old=True):
        p = os.path.join(self.d, name)
        with open(p, 'wb') as fh:
            fh.write(data)
        if old:
            time.sleep(file_memo.YOUNG_S + 0.03)
        return p

    def need_ids(self, p):
        if file_memo.identity(p) is None or not file_memo._fs_ok(p):
            self.skipTest('no file ids / not NTFS here')

    def test_kept_for_the_same_file_and_a_hard_link(self):
        p = self.write('a.npz', b'abc'); self.need_ids(p)
        self.assertEqual(file_memo.kept('t', p, self.make), '616263')
        self.assertEqual(file_memo.kept('t', p, self.make), '616263'); self.assertEqual(self.n, 1)
        q = os.path.join(self.d, 'b.npz'); os.link(p, q)
        self.assertEqual(file_memo.kept('t', q, self.make), '616263'); self.assertEqual(self.n, 1)

    def test_not_kept_just_after_it_was_written(self):
        p = self.write('a.npz', b'abc', old=False); self.need_ids(p)
        file_memo.kept('t', p, self.make); file_memo.kept('t', p, self.make)
        self.assertEqual(self.n, 2)

    def test_a_rewrite_in_the_same_tick_is_not_given_the_old_value(self):
        p = self.write('a.npz', b'abc', old=False); self.need_ids(p)
        self.assertEqual(file_memo.kept('t', p, self.make), '616263')
        with open(p, 'wb') as fh:                   # same size, likely the same modified time
            fh.write(b'abd')
        self.assertEqual(file_memo.kept('t', p, self.make), '616264')

    def test_made_again_for_a_file_written_again(self):
        p = self.write('a.npz', b'abc'); self.need_ids(p)
        file_memo.kept('t', p, self.make)
        self.write('a.npz', b'abd')
        self.assertEqual(file_memo.kept('t', p, self.make), '616264'); self.assertEqual(self.n, 2)

    def test_other_files_not_kept(self):
        p = self.write('a.json', b'abc')
        file_memo.kept('t', p, self.make); file_memo.kept('t', p, self.make)
        self.assertEqual(self.n, 2)

    def test_off(self):
        p = self.write('a.npz', b'abc')
        os.environ['AC9_FILE_MEMO'] = '0'
        try:
            file_memo.kept('t', p, self.make); file_memo.kept('t', p, self.make)
        finally:
            del os.environ['AC9_FILE_MEMO']
        self.assertEqual(self.n, 2)

    def test_a_dict_is_given_as_a_copy(self):
        p = self.write('a.npz', b'abc'); self.need_ids(p)
        v = file_memo.kept('d', p, lambda p: {'x': 1}); v['x'] = 2
        self.assertEqual(file_memo.kept('d', p, lambda p: {'x': 3}), {'x': 1})


if __name__ == '__main__':
    unittest.main()
