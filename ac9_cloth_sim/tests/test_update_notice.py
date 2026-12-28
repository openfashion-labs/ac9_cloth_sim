# SPDX-License-Identifier: GPL-3.0-or-later
"""The line about a new version above Setup (update_notice.py) in Blender, with a stand-in repository: shown when the
copied index has a newer version, closed for that version, shown again for a later one; the one-time offer turns
the repository's start-up check on, and neither comes back once pressed or closed. Nothing goes to the network.

Run in Blender: -- <package parent> <result.json>.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bpy

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import ac9_cloth_sim as A
A.register()
from ac9_cloth_sim import ui, update_notice as UN


class Layout:
    def __init__(self):
        self.items = []

    def column(self, **kw):
        return self

    def row(self, **kw):
        return self

    def label(self, **kw):
        self.items.append(('label', kw.get('text')))

    def operator(self, idname, **kw):
        self.items.append(('op', idname))
        return SimpleNamespace()


class Notice(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ac9_update_notice_')
        root = Path(self.tmp.name)
        (root / '.blender_ext').mkdir()
        self.index = root / '.blender_ext' / 'index.json'
        self.repo = SimpleNamespace(directory=str(root), use_sync_on_startup=True)
        self.state = root / 'state.json'
        self.patches = [patch.object(UN, 'own_repo', lambda context: self.repo),
                        patch.object(UN, 'state_path', lambda: self.state),
                        patch.object(UN, 'installed_version', lambda: '0.7.0'),
                        patch.object(UN, 'online', lambda: True)]
        for p in self.patches:
            p.start()
        UN._cache.update(index_key=None, latest=None, state=None)
        self.ctx = bpy.context

    def tearDown(self):
        for p in self.patches:
            p.stop()
        UN._cache.update(index_key=None, latest=None, state=None)
        self.tmp.cleanup()

    def publish(self, *versions):
        rows = [{'id': 'ac9_cloth_sim', 'version': v, 'blender_version_min': '%d.%d.0' % bpy.app.version[:2]}
                for v in versions]
        self.index.write_text(json.dumps({'version': 'v1', 'blocklist': [], 'data': rows}), encoding='utf-8')

    def drawn(self):
        lay = Layout()
        UN.AC9_PT_SimUpdate.draw(SimpleNamespace(layout=lay), self.ctx)
        return lay.items

    def test_registered_right_above_setup(self):
        names = [c.__name__ for c in ui.CLASSES]
        self.assertEqual(names.index('AC9_PT_SimUpdate') + 1, names.index('AC9_PT_SimMain'))
        self.assertTrue(hasattr(bpy.types, 'AC9_PT_SimUpdate'))
        self.assertEqual(bpy.ops.extensions.userpref_show_for_update.idname(), 'EXTENSIONS_OT_userpref_show_for_update')

    def test_nothing_without_index_or_newer_version(self):
        self.assertFalse(UN.AC9_PT_SimUpdate.poll(self.ctx))
        self.publish('0.7.0')
        self.assertFalse(UN.AC9_PT_SimUpdate.poll(self.ctx))

    def test_newer_shown_closed_and_shown_again_for_a_later_one(self):
        self.publish('0.7.0', '0.8.0')
        self.assertTrue(UN.AC9_PT_SimUpdate.poll(self.ctx))
        items = self.drawn()
        self.assertIn(('label', 'New version available'), items)
        self.assertIn(('op', 'ac9_cloth_sim.update_show'), items)
        self.assertEqual(bpy.ops.ac9_cloth_sim.update_dismiss(), {'FINISHED'})
        self.assertFalse(UN.AC9_PT_SimUpdate.poll(self.ctx))
        self.assertEqual(json.loads(self.state.read_text(encoding='utf-8')), {'dismissed': '0.8.0'})
        UN._cache['state'] = None                      # as after a restart: read from the file again
        self.assertFalse(UN.AC9_PT_SimUpdate.poll(self.ctx))
        self.publish('0.7.0', '0.8.0', '0.8.1')
        self.assertTrue(UN.AC9_PT_SimUpdate.poll(self.ctx))

    def test_offer_turns_the_start_up_check_on_once(self):
        self.repo.use_sync_on_startup = False
        self.assertTrue(UN.AC9_PT_SimUpdate.poll(self.ctx))
        self.assertIn(('op', 'ac9_cloth_sim.update_sync_on'), self.drawn())
        self.assertEqual(bpy.ops.ac9_cloth_sim.update_sync_on(), {'FINISHED'})
        self.assertTrue(self.repo.use_sync_on_startup)
        self.assertFalse(UN.AC9_PT_SimUpdate.poll(self.ctx))
        self.repo.use_sync_on_startup = False          # turned off again by hand: not offered again
        self.assertFalse(UN.AC9_PT_SimUpdate.poll(self.ctx))

    def test_no_offer_while_online_access_is_off(self):
        self.repo.use_sync_on_startup = False
        with patch.object(UN, 'online', lambda: False):
            self.assertFalse(UN.AC9_PT_SimUpdate.poll(self.ctx))

    def test_offer_closed_never_comes_back(self):
        self.repo.use_sync_on_startup = False
        self.assertEqual(bpy.ops.ac9_cloth_sim.update_sync_dismiss(), {'FINISHED'})
        self.assertFalse(self.repo.use_sync_on_startup)
        UN._cache['state'] = None
        self.assertFalse(UN.what(self.ctx)[1])


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Notice))
Path(args[1]).write_text(json.dumps({'count': result.testsRun, 'skipped': len(result.skipped),
                                     'failures': [tb for _, tb in result.failures],
                                     'errors': [tb for _, tb in result.errors]}, indent=2), encoding='utf8')
if not result.wasSuccessful():
    raise RuntimeError('Update notice test failed')
