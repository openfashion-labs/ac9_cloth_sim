# SPDX-License-Identifier: GPL-3.0-or-later
"""Message values transport data; writes, append and explicit exits remain safe."""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from message_fixture import load_messages
M = load_messages()


def props():
    return NS(dress_status='previous', dress_status_record='', dress_status_brief='', dress_status_brief_of='')


class MessageValues(unittest.TestCase):
    def test_nonfinite_values_keep_the_original_numeric_display(self):
        for number, expected in ((float('nan'), 'nan'), (float('inf'), 'inf'), (-float('inf'), '-inf')):
            for fmt in ('v {0}', 'v {0:.1f}'):
                p = props()
                M.set_status(p, M.message(fmt, number))
                self.assertEqual(p.dress_status, 'v ' + expected)
                self.assertEqual(M.status(p), 'v ' + expected)
                record = json.loads(p.dress_status_record,
                                    parse_constant=lambda value: self.fail('non-standard JSON: ' + value))
                self.assertTrue(M._valid(record['full']))
        # A user string that looks numeric must stay data, not become a number.
        self.assertEqual(M.message('{0}', 'nan').node['args'], [{'value': 'nan'}])

    def test_bad_display_format_does_not_hide_the_original_reason(self):
        p = props()
        M.set_status(p, M.message('original reason {0:d}', 'bad-number'), brief=M.message('short {0}', 3))
        self.assertIn('original reason', p.dress_status)
        self.assertIn('bad-number', p.dress_status)
        self.assertIsNotNone(M._record(p))

    def test_a_hundred_appends_do_not_expire_the_saved_recipe(self):
        p = props()
        M.set_status(p, M.message('Pair: {0}', 'RawName'))
        for i in range(100):
            M.append_status(p, M.message('Pair: {0}', i))
        self.assertIsNotNone(M._record(p))
        self.assertEqual(len(M._record(p)['full']['parts']), 101)
        self.assertTrue(M.status(p).endswith('Pair: 99'))

    def test_boolean_presence_does_not_render(self):
        with patch.object(M, 'render', side_effect=AssertionError('early display')):
            self.assertTrue(M.message('Pair: {0}', 'RawName'))
            self.assertFalse(M.raw(''))

    def test_untyped_user_text_is_not_reverse_matched_to_a_product_key(self):
        self.assertIn('Setup', M.i18n.JA)
        self.assertEqual(M.product_text('Setup').node, {'raw': 'Setup'})

    def test_operator_roundtrip_error_is_already_display_text(self):
        self.assertEqual(M.blender_error_text(RuntimeError('\nError: No placed pieces\n')), 'No placed pieces')
        self.assertEqual(M.blender_error_text(RuntimeError('外部 RawName')), '外部 RawName')

    def test_real_stop_builder_preserves_the_original_sentence(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / 'dress.py').read_text('utf-8'))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'stopped_status')
        env = {'MSG': M}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'real_stop_builder', 'exec'), env)
        self.assertEqual(M.render(env['stopped_status']((1, 12), shape_kept=True)),
                         'stopped at stage 1 frame 12 (shape kept)')
        self.assertEqual(M.render(env['stopped_status']((2, 0), shape_kept=False)), 'stopped at stage 2 frame 0')


if __name__ == '__main__':
    unittest.main()
