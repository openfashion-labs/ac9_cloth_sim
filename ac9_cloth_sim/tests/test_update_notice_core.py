# SPDX-License-Identifier: GPL-3.0-or-later
"""core/update_notice without Blender: which version of the copied index counts, when the line is shown, closed and
shown again, and when the one-time offer to check at start-up appears.

Run: python tests/test_update_notice_core.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'core'))
import update_notice as UN                                  # noqa: E402


def entry(version, **kw):
    e = {'id': 'ac9_cloth_sim', 'version': version, 'blender_version_min': '5.2.0', 'platforms': ['windows-x64']}
    e.update(kw)
    return e


class Newest(unittest.TestCase):
    def index(self, *rows):
        return {'version': 'v1', 'blocklist': [], 'data': list(rows)}

    def test_picks_the_highest_installable_version_of_this_package(self):
        idx = self.index(entry('0.7.0'), entry('0.10.0'), entry('0.9.1'),
                         {'id': 'ac9_cloth_sim_runtime', 'version': '9.0.0', 'blender_version_min': '5.2.0'})
        self.assertEqual(UN.newest(idx, 'ac9_cloth_sim', (5, 2, 0), 'windows-x64'), '0.10.0')

    def test_skips_other_blender_versions_platforms_and_bad_rows(self):
        idx = self.index(entry('0.7.0'), entry('0.9.0', blender_version_min='5.3.0'),
                         entry('0.8.5', blender_version_max='5.2.0'), entry('0.8.4', platforms=['linux-x64']),
                         entry('0.8.3-rc1'), entry(None), 'garbage')
        self.assertEqual(UN.newest(idx, 'ac9_cloth_sim', (5, 2, 1), 'windows-x64'), '0.7.0')
        # an unknown platform does not filter
        self.assertEqual(UN.newest(idx, 'ac9_cloth_sim', (5, 2, 1), None), '0.8.4')

    def test_missing_or_broken_index_gives_nothing(self):
        self.assertIsNone(UN.newest(None, 'ac9_cloth_sim', (5, 2, 0)))
        self.assertIsNone(UN.newest({'data': 'x'}, 'ac9_cloth_sim', (5, 2, 0)))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'index.json'
            self.assertIsNone(UN.read_index(p))
            p.write_text('{not json', encoding='utf-8')
            self.assertIsNone(UN.read_index(p))
            p.write_text(json.dumps(self.index(entry('0.8.0'))), encoding='utf-8')
            self.assertEqual(UN.newest(UN.read_index(p), 'ac9_cloth_sim', (5, 2, 0), 'windows-x64'), '0.8.0')


class Show(unittest.TestCase):
    def test_only_a_newer_version_and_compared_as_numbers(self):
        self.assertEqual(UN.newer_to_show('0.7.0', '0.8.0', {}), '0.8.0')
        self.assertEqual(UN.newer_to_show('0.9.0', '0.10.0', {}), '0.10.0')
        self.assertIsNone(UN.newer_to_show('0.7.0', '0.7.0', {}))
        self.assertIsNone(UN.newer_to_show('0.8.0', '0.7.0', {}))
        self.assertIsNone(UN.newer_to_show('unknown', '0.8.0', {}))
        self.assertIsNone(UN.newer_to_show('0.7.0', None, {}))

    def test_closed_for_that_version_only(self):
        s = {'dismissed': '0.8.0'}
        self.assertIsNone(UN.newer_to_show('0.7.0', '0.8.0', s))
        self.assertEqual(UN.newer_to_show('0.7.0', '0.8.1', s), '0.8.1')

    def test_offer_once_only_when_off_and_online(self):
        self.assertTrue(UN.offer_sync(False, True, {}))
        self.assertFalse(UN.offer_sync(True, True, {}))
        self.assertFalse(UN.offer_sync(False, False, {}))
        self.assertFalse(UN.offer_sync(False, True, {'sync_offer_done': True}))

    def test_state_round_trip_and_broken_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / UN.STATE_NAME
            self.assertEqual(UN.read_state(p), {})
            UN.write_state(p, {'dismissed': '0.8.0', 'sync_offer_done': True})
            self.assertEqual(UN.read_state(p), {'dismissed': '0.8.0', 'sync_offer_done': True})
            p.write_text('[1]', encoding='utf-8')
            self.assertEqual(UN.read_state(p), {})


if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=2).result
    sys.exit(0 if result.wasSuccessful() else 1)
