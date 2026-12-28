"""The version columns of the management tables follow one rule (table_versions.py), and the tables use it.

Blender not needed:  python tests/test_table_versions.py
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import table_versions as TV                          # noqa: E402

U, B = TV.UNRELEASED, TV.BEFORE_COLUMNS


class Carry(unittest.TestCase):
    def test_new_row(self):
        self.assertEqual(TV.carry(None, True), (U, U))

    def test_rows_of_the_first_table(self):
        self.assertEqual(TV.carry(None, True, first_table=True), (B, B))

    def test_changed_row_keeps_its_first_version(self):
        self.assertEqual(TV.carry({TV.FIRST: '0.6.0', TV.LAST: '0.6.0'}, True), ('0.6.0', U))

    def test_unchanged_row_keeps_both(self):
        self.assertEqual(TV.carry({TV.FIRST: '0.6.0', TV.LAST: '0.7.0'}, False), ('0.6.0', '0.7.0'))

    def test_unreleased_stays_unreleased(self):
        self.assertEqual(TV.carry({TV.FIRST: U, TV.LAST: U}, False), (U, U))
        self.assertEqual(TV.carry({TV.FIRST: U, TV.LAST: U}, True), (U, U))

    def test_row_from_before_the_columns(self):
        self.assertEqual(TV.carry({}, False), (B, B))
        self.assertEqual(TV.carry({}, True), (B, U))


TABLE = f"""# t

全 3 行・{TV.LAST}が{U} 2

| 印 | 名前 | 意味 | {TV.FIRST} | {TV.LAST} |
|---|---|---|---|---|
|  | `a` | {U} の説明 | {B} | {U} |
|  | `b` | x \\| y | {U} | {U} |
|  | `c` |  | 0.6.0 | 0.6.0 |

| 別の表 | {U} |
|---|---|
| x | {U} |
"""


class Stamp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, 't.md')
        with open(self.path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(TABLE)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_stamp_replaces_only_the_version_columns(self):
        self.assertEqual(TV.stamp(self.path, '0.7.0'), 3)
        text = open(self.path, encoding='utf-8').read()
        self.assertEqual(TV.versions_in(self.path), {B: 1, '0.7.0': 3, '0.6.0': 2})
        self.assertIn(f'{U} の説明', text)                 # a meaning holding the word is left alone
        self.assertIn(f'全 3 行・{TV.LAST}が{U} 0\n', text)   # the summary line's count follows
        self.assertIn('x \\| y', text)                     # an escaped bar stays escaped
        self.assertIn(f'| x | {U} |', text)                 # another table without the columns is left alone

    def test_stamp_twice_changes_nothing(self):
        TV.stamp(self.path, '0.7.0')
        before = open(self.path, encoding='utf-8').read()
        self.assertEqual(TV.stamp(self.path, '0.8.0'), 0)
        self.assertEqual(open(self.path, encoding='utf-8').read(), before)

    def test_only_a_release_number(self):
        for bad in ('0.7', '0.7.0-alpha.20261201', U):
            with self.assertRaises(ValueError):
                TV.stamp(self.path, bad)

    def test_number(self):
        self.assertEqual(TV.number('0.6.1'), (0, 6, 1))
        self.assertEqual(TV.number(B), (0, 5, 0))
        self.assertIsNone(TV.number(U))


class TablesUseIt(unittest.TestCase):
    def test_saved_names_table_has_the_columns(self):
        import test_saved_names as SN
        self.assertIs(SN.TV, TV)
        self.assertTrue(all(c in SN.COLUMNS for c in TV.COLUMNS))

    def test_released_version_reads_the_manifest(self):
        self.assertIsNotNone(TV.number(TV.released_version()))


if __name__ == '__main__':
    unittest.main()
