# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from importlib import reload
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import bpy

from ac9_cloth_sim import overlay, work_surface as ws, work_screen


class Screen(dict):
    is_editable = True


def theme(light):
    def rgb(value):
        return (value / 255,) * 3
    regular = NS(inner=rgb(219 if light else 84), text=rgb(26 if light else 230))
    grad = NS(high_gradient=rgb(100 if light else 61), gradient=rgb(100 if light else 48))
    return NS(user_interface=NS(wcol_regular=regular),
              view_3d=NS(space=NS(header=rgb(153 if light else 48), gradients=grad)))


def area(pattern):
    return NS(type='VIEW_3D', tag_redraw=Mock(),
              spaces=NS(active=NS(region_3d=NS(lock_rotation=pattern),
                                  overlay=NS(show_floor=False, show_overlays=False),
                                  shading=NS(type='SOLID', background_type='THEME',
                                             background_color=(.12, .23, .34), show_xray=False))))


class WorkSurface(unittest.TestCase):
    def setUp(self):
        self.screen = Screen()
        self.a, self.b = area(True), area(False)
        self.screen.areas = [self.a, self.b]
        self.paper, self.world = (v.spaces.active.shading for v in self.screen.areas)

    def test_preset_name_alone_is_not_a_theme(self):
        t = theme(True)
        self.assertTrue(ws.light_theme(t))
        t.filepath = 'Blender_Light.xml'
        t.view_3d.space.gradients.gradient = (.8,) * 3
        self.assertFalse(ws.light_theme(t))
        self.assertFalse(ws.light_theme(theme(False)))

    def test_installed_theme_rna_is_read_only(self):
        current = bpy.context.preferences.themes[0]
        before = (tuple(current.user_interface.wcol_regular.inner), tuple(current.view_3d.space.header))
        self.assertIsInstance(ws.light_theme(current), bool)
        self.assertEqual(before, (tuple(current.user_interface.wcol_regular.inner), tuple(current.view_3d.space.header)))

    def test_both_views_restore_and_idle_does_not_redraw(self):
        ws.apply(self.screen, True)
        ws.apply(self.screen, True)
        self.assertEqual(self.paper.background_color, ws.PATTERN)
        self.assertEqual(self.world.background_color, ws.WORLD)
        for v in self.screen.areas:
            v.tag_redraw.assert_called_once()
            self.assertFalse(v.spaces.active.overlay.show_overlays)
            self.assertFalse(v.spaces.active.overlay.show_floor)
            self.assertFalse(v.spaces.active.shading.show_xray)
        ws.apply(self.screen, False)
        for s in (self.world, self.paper):
            self.assertEqual((s.background_type, s.background_color), ('THEME', (.12, .23, .34)))
        self.assertFalse(self.screen)

    def test_manual_source_or_colour_kept(self):
        self.world.background_type = 'WORLD'
        ws.apply(self.screen, True)
        self.assertEqual(self.world.background_type, 'WORLD')
        self.paper.background_color = (.24, .23, .5)
        ws.apply(self.screen, False)
        ws.apply(self.screen, True)
        self.assertEqual(self.paper.background_color, (.24, .23, .5))
        self.assertEqual(self.paper.background_type, 'VIEWPORT')

    def test_switching_back_to_theme_is_a_manual_choice(self):
        ws.apply(self.screen, True)
        self.world.background_type = 'THEME'
        ws.apply(self.screen, True)
        ws.apply(self.screen, False)
        ws.apply(self.screen, True)
        self.assertEqual(self.world.background_type, 'THEME')

    def test_unknown_layout_or_material_preview_untouched(self):
        self.screen.areas.append(area(False))
        ws.apply(self.screen, True)
        self.assertFalse(self.screen)
        self.screen.areas.pop()
        self.a.spaces.active.region_3d.lock_rotation = False
        ws.apply(self.screen, True)
        self.assertFalse(self.screen)
        self.a.spaces.active.region_3d.lock_rotation = True
        self.world.type = 'MATERIAL'
        ws.apply(self.screen, True)
        self.assertEqual(self.world.background_type, 'THEME')
        self.assertEqual(self.paper.background_type, 'VIEWPORT')

    def test_existing_work_screen_only_and_release(self):
        work = Screen(ac9_ws_version=work_screen.VERSION)
        work.name = work_screen.NAME
        win = NS(workspace=work, screen=self.screen)
        pref = NS(themes=[theme(True)])
        ctx = NS(preferences=pref, window_manager=NS(windows=[win]))
        mock = NS(context=ctx, data=NS(screens=[self.screen]), app=NS(timers=NS(is_registered=lambda fn: False)))
        with patch.object(ws, 'bpy', mock):
            ws._tick()
            self.assertEqual(self.world.background_type, 'THEME')
            self.screen[work_screen.LOOK_MARK] = True
            work.name = 'another'
            ws._tick()
            self.assertEqual(self.world.background_type, 'THEME')
            work.name = work_screen.NAME
            for version in (None, False, True, '7', 7.0, -1, 0, 999):
                work['ac9_ws_version'] = version
                ws._tick()
                self.assertEqual(self.world.background_type, 'THEME')
                self.assertEqual(self.paper.background_type, 'THEME')
            work['ac9_ws_version'] = work_screen.VERSION
            ws._tick()
            self.assertEqual(self.world.background_color, ws.WORLD)
            pref.themes = [theme(False)]
            ws._tick()
            self.assertEqual(self.world.background_type, 'THEME')
            pref.themes = [theme(True)]
            ws._tick()
            self.world.type = 'MATERIAL'
            ws.unregister()
            self.assertEqual(self.world.background_type, 'THEME')

    def test_reload_retires_persistent_callback(self):
        old = ws._tick
        timers = bpy.app.timers
        self.assertFalse(timers.is_registered(old))
        timers.register(old, first_interval=60., persistent=True)
        try:
            reload(ws)
            self.assertIsNot(old, ws._tick)
            self.assertFalse(timers.is_registered(old))
            timers.register(ws._tick, first_interval=60., persistent=True)
            ws.unregister()
            self.assertFalse(timers.is_registered(ws._tick))
        finally:
            for callback in (old, ws._tick):
                if timers.is_registered(callback):
                    timers.unregister(callback)

    def test_manual_bright_gradient_and_guide_roles(self):
        t = theme(False)
        ctx = NS(space_data=self.a.spaces.active, preferences=NS(themes=[t]))
        self.assertFalse(overlay.light_paper(ctx))
        grad = t.view_3d.space.gradients
        grad.gradient = grad.high_gradient = (.85, .85, .85)
        self.assertTrue(overlay.light_paper(ctx))
        dark, light = overlay.GUIDE_COLS, overlay.LIGHT_GUIDES
        self.assertEqual(dark.keys(), light.keys())
        self.assertLess(light['diag'][3], light['ring'][3])
        self.assertLess(light['ring'][3], light['outline'][3])
        self.assertGreater(light['fb'][0], light['fb'][1])
        self.assertGreater(light['sd'][1], light['sd'][0])
        self.assertNotEqual(light['sd'], light['floor'])
