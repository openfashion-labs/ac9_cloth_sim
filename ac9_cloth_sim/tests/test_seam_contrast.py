# SPDX-License-Identifier: GPL-3.0-or-later
"""Special-case the seam display on pale pattern paper, not 3D or the source palette."""
import colorsys
import unittest
from types import SimpleNamespace as NS
import bpy
from ac9_cloth_sim import overlay, store
from ac9_cloth_sim.core import seam_edit


class SeamContrast(unittest.TestCase):
    def test_registered_mono_default(self):
        props = bpy.context.scene.ac9_cloth_sim
        self.assertFalse(props.bl_rna.properties['color_by_seam'].default)

    def test_solid_viewport_background_only(self):
        for mode in ('SOLID', 'MATERIAL', 'WIREFRAME'):
            for source in ('THEME', 'WORLD', 'VIEWPORT'):
                for level in (.10, .82):
                    sh = NS(type=mode, background_type=source, background_color=(level,) * 3)
                    active = overlay.light_paper(NS(space_data=NS(shading=sh)))
                    self.assertEqual(active, mode=='SOLID' and source=='VIEWPORT' and level>.5)
        self.assertFalse(overlay.light_paper(NS(space_data=None)))

    def test_dashes_keep_opacity_and_dark_background_color(self):
        self.assertEqual(overlay.join_color(False), (1, 1, 1, .85))
        self.assertLess(max(overlay.join_color(True)[:3]), .3)
        self.assertEqual(overlay.join_color(True)[3], .85)

    def test_colors_keep_hue_and_pair_identity(self):
        context = NS(scene=NS(ac9_cloth_sim=NS(color_by_seam=True)))
        colors = set()
        for i in range(1, 13):
            s = {'id': 'S'+str(i)}
            ref = seam_edit.color(s)
            dark = overlay.pattern_color(s, context, False)
            self.assertEqual(dark, ref)
            c = overlay.pattern_color(s, context, True)
            self.assertTrue(all(x<=y for x,y in zip(c, ref)))
            self.assertEqual(c[3], ref[3])
            self.assertAlmostEqual(colorsys.rgb_to_hsv(*c[:3])[0], colorsys.rgb_to_hsv(*ref[:3])[0])
            self.assertEqual(c, overlay.pattern_color({'id': 'other', 'group':s['id']}, context, True))
            if c != ref:colors.add(c)
        self.assertGreater(len(colors), 1)
        context.scene.ac9_cloth_sim.color_by_seam=False
        self.assertEqual(overlay.pattern_color(s, context, True), (.13,.43,.55,1.))
        self.assertEqual(overlay.pattern_color(s, context, False), store.seam_color(s, context))
