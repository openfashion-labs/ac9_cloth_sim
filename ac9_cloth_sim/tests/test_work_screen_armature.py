# SPDX-License-Identifier: GPL-3.0-or-later
"""Work Screen hides rigs per view without changing objects or other workspaces."""
import json
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
sys.path.insert(0, ARGS[0] if ARGS else str(Path(__file__).resolve().parents[2]))
import bpy
import ac9_cloth_sim
from ac9_cloth_sim import work_screen as WS


class WorkScreenArmature(unittest.TestCase):
    def test_new_and_existing_work_screen(self):
        ac9_cloth_sim.register()
        win = bpy.context.window
        original = win.workspace
        other = [a.spaces.active for a in win.screen.areas if a.type == 'VIEW_3D']
        old_flags = [s.show_object_viewport_armature for s in other]
        try:
            # Background mode has no event loop to switch Window.screen. Use the loaded
            # screen's real RNA spaces; the GUI check exercises the actual operator/timer.
            ws = WS._load()
            screen = ws.screens[0]
            from ac9_cloth_sim import view_setup
            target = SimpleNamespace(screen=screen)
            def configure():
                with patch.object(WS, 'pattern_view'), patch.object(view_setup, 'configure', return_value=[]):
                    WS._configure_window(target, None)
            configure()
            views = [a.spaces.active for a in screen.areas if a.type == 'VIEW_3D']
            self.assertEqual(len(views), 2)
            self.assertEqual([s.show_object_viewport_armature for s in views], [False, False])
            self.assertEqual([s.show_object_viewport_armature for s in other], old_flags)
            for sp in views:
                sp.show_object_viewport_armature = True
            configure()
            self.assertEqual([s.show_object_viewport_armature for s in views], [False, False])
            self.assertEqual([s.show_object_viewport_armature for s in other], old_flags)
        finally:
            win.workspace = original
            ac9_cloth_sim.unregister()


if __name__ == '__main__':
    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(WorkScreenArmature))
    if len(ARGS) > 1:
        Path(ARGS[1]).write_text(json.dumps({'tests': result.testsRun, 'failures': len(result.failures),
                                           'errors': len(result.errors)}), encoding='utf-8')
    if not result.wasSuccessful():
        raise SystemExit(1)
