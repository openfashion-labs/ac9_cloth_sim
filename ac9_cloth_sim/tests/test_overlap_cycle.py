# SPDX-License-Identifier: GPL-3.0-or-later
"""Overlapping pieces in 3D: a click again at the same place picks the next one behind (real ray casts, only the
screen-to-ray conversion replaced). And the note by the cursor: it goes at the next press or when the cursor moves
away, not before the person could read it."""
import sys, json, time, types, unittest, importlib.util
from pathlib import Path
from unittest.mock import patch
import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index('--') + 1:]
ROOT = Path(ARGS[0]); OUT = Path(ARGS[1]); OUT.parent.mkdir(parents=True, exist_ok=True)
if 'ac9_cloth_sim' not in sys.modules:
    spec = importlib.util.spec_from_file_location('ac9_cloth_sim', ROOT / '__init__.py', submodule_search_locations=[str(ROOT)])
    module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module; spec.loader.exec_module(module)
import ac9_cloth_sim as A
from ac9_cloth_sim import toolbar as TB, notice, selection as SEL
A.register()


def quad(name, z, size=0.4, coll=None):
    s = size / 2
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-s, -s, z), (s, -s, z), (s, s, z), (-s, s, z)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


class Cycle(unittest.TestCase):
    def setUp(self):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        TB._cycle.update(area=None, xy=None, keys=(), picked=None)
        self.window = bpy.context.window_manager.windows[0]
        self.area = next(a for a in self.window.screen.areas if a.type == 'VIEW_3D')
        self.region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.enterContext(bpy.context.temp_override(window=self.window, area=self.area, region=self.region))
        self.area.spaces.active.use_local_collections = False
        self.top = quad('top', 0.5); self.top[TB.PLACED_PROP] = 'Top'
        self.low = quad('low', 0.4); self.low[TB.PLACED_PROP] = 'Low'
        bpy.context.view_layer.update()
        self.picked = []

    def tearDown(self):
        bpy.context.scene.ac9_cloth_sim.body = None

    def ray(self, xy=(0, 0)):
        o, d = Vector((xy[0], xy[1], 2)), Vector((0, 0, -1))
        return (patch.object(TB, 'region_2d_to_origin_3d', return_value=o),
                patch.object(TB, 'region_2d_to_vector_3d', return_value=d))

    def names(self, xy=(0, 0)):
        a, b = self.ray(xy)
        with a, b:
            return [(c['kind'], c['name']) for c in TB.pieces_under(bpy.context, 0, 0)]

    def click(self, xy=(100, 100), extend=False):
        """A click through pick_3d: the selection follows what it picked (select_object is recorded)."""
        a, b = self.ray()

        def sel(context, ob, extend=False, face_index=None):
            self.picked.append(ob[TB.PLACED_PROP])
            return True
        with a, b, patch.object(TB, 'select_object', side_effect=sel), \
                patch.object(SEL, 'pieces', side_effect=lambda c: self.picked[-1:]), \
                patch('ac9_cloth_sim.garment_mark.mark'), patch('ac9_cloth_sim.garment_mark.mark_ray'):
            kind, ob, idx = 'PLACED', self.top, 0                 # what under() reports: the front one
            self.assertTrue(TB.pick_3d(bpy.context, kind, ob, idx, xy, extend=extend))
        return self.picked[-1]

    def test_pieces_along_the_ray_front_first_each_once(self):
        # a placed piece with thickness gives two hits; each piece is listed once
        mod = self.top.modifiers.new('thick', 'SOLIDIFY'); mod.thickness = 0.002
        bpy.context.view_layer.update()
        self.assertEqual(self.names(), [('PLACED', 'Top'), ('PLACED', 'Low')])
        self.assertEqual(self.names((5, 5)), [])

    def test_click_again_goes_deeper_and_back_to_the_front(self):
        self.assertEqual([self.click() for _ in range(4)], ['Top', 'Low', 'Top', 'Low'])

    def test_a_click_elsewhere_or_with_shift_starts_at_the_front(self):
        self.assertEqual(self.click(), 'Top')
        self.assertEqual(self.click((100 + TB.CYCLE_PX + 5, 100)), 'Top')    # moved: the front again
        self.assertEqual(self.click((100 + TB.CYCLE_PX + 5, 100)), 'Low')
        self.assertEqual(self.click(extend=True), 'Top')                       # Shift adds the front one
        self.assertEqual(self.click(), 'Top')

    def test_the_selection_changed_meanwhile_starts_at_the_front(self):
        self.assertEqual(self.click(), 'Top')
        self.picked.append('Other')                                            # picked in the pattern view
        self.assertEqual(self.click(), 'Top')

    def test_two_pieces_of_one_dressed_garment(self):
        # a collar lying on the front panel: one object, its faces telling the piece (ac9_piece)
        for ob in (self.top, self.low):
            bpy.data.objects.remove(ob, do_unlink=True)
        me = bpy.data.meshes.new('g')
        me.from_pydata([(-.2, -.2, .5), (.2, -.2, .5), (.2, .2, .5), (-.2, .2, .5),
                        (-.3, -.3, .4), (.3, -.3, .4), (.3, .3, .4), (-.3, .3, .4)], [], [(0, 1, 2, 3), (4, 5, 6, 7)])
        a = me.attributes.new('ac9_piece', 'INT', 'FACE'); a.data.foreach_set('value', [0, 1])
        g = bpy.data.objects.new(TB.GARMENT_PREFIX + 'G', me); bpy.context.scene.collection.objects.link(g)
        g['ac9_piece_names'] = json.dumps(['Collar', 'Front'])
        bpy.context.view_layer.update()
        self.assertEqual(self.names(), [('GARMENT', 'Collar'), ('GARMENT', 'Front')])
        self.assertEqual(self.names((.25, .25)), [('GARMENT', 'Front')])

    def test_the_body_hides_what_is_behind_it(self):
        body = quad('body', 0.45, size=1.0)
        bpy.context.scene.ac9_cloth_sim.body = body
        bpy.context.view_layer.update()
        self.assertEqual(self.names(), [('PLACED', 'Top')])

    def test_hidden_pieces_are_skipped(self):
        self.top.hide_set(True)
        bpy.context.view_layer.update()
        self.assertEqual(self.names(), [('PLACED', 'Low')])

    def test_reading_is_cheap(self):
        for i in range(40):                                  # many other objects in the scene, not cast on
            quad('other%d' % i, 1.0 + i * 0.01)
        bpy.context.view_layer.update()
        t = []
        for _ in range(20):
            s = time.perf_counter(); self.names(); t.append((time.perf_counter() - s) * 1000)
        t.sort()
        print('pieces_under: median %.2f ms' % t[10])
        self.assertLess(t[10], 20.0)


class NoteGoes(unittest.TestCase):
    def setUp(self):
        self.window = bpy.context.window_manager.windows[0]
        self.area = next(a for a in self.window.screen.areas if a.type == 'VIEW_3D')
        self.region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.enterContext(bpy.context.temp_override(window=self.window, area=self.area, region=self.region))
        TB.show_notice(self.area, (100, 100), 'note', 4.0)

    def age(self, s):
        TB._hint['t0'] = time.monotonic() - s

    def test_a_press_takes_it_away_but_not_the_same_press(self):
        self.assertFalse(TB.dismiss_note('press'))                 # the press the note answered, passed on
        self.age(TB.NOTE_PRESS_GRACE_S + 0.01)
        self.assertTrue(TB.dismiss_note('press'))
        self.assertIsNone(TB._hint['text'])

    def test_moving_away_takes_it_after_a_moment(self):
        far = (100 + TB.NOTE_AWAY_PX * bpy.context.preferences.view.ui_scale + 5, 100)
        self.assertFalse(TB.moved_away(bpy.context, far))         # the hand settling after the release
        self.age(TB.NOTE_MOVE_GRACE_S + 0.01)
        self.assertFalse(TB.moved_away(bpy.context, (130, 120)))  # reading it, the cursor nearby
        self.assertEqual(TB._hint['text'], 'note')
        self.assertTrue(TB.moved_away(bpy.context, far))
        self.assertIsNone(TB._hint['text'])

    def test_hover_notes_are_not_touched(self):
        TB._hint.update(until=0.0)                                # a hover note (not timed)
        self.age(5)
        self.assertFalse(TB.dismiss_note('press'))
        self.assertEqual(TB._hint['text'], 'note')

    def test_any_operator_answering_a_press_takes_it(self):
        self.age(1)
        calls = []
        ev = types.SimpleNamespace(type='LEFTMOUSE', value='PRESS', mouse_region_x=5, mouse_region_y=5)
        notice._run(lambda s, c, e: calls.append(1) or {'FINISHED'}, types.SimpleNamespace(), bpy.context, ev)
        self.assertEqual((calls, TB._hint['text']), ([1], None))

    def test_a_mouse_move_or_a_release_does_not(self):
        self.age(1)
        for t, v in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'RELEASE'), ('TIMER', 'NOTHING')):
            ev = types.SimpleNamespace(type=t, value=v, mouse_region_x=5, mouse_region_y=5)
            notice._run(lambda s, c, e: {'FINISHED'}, types.SimpleNamespace(), bpy.context, ev)
            self.assertEqual(TB._hint['text'], 'note', t)


if __name__ == '__main__':
    with OUT.with_suffix('.txt').open('w', encoding='utf8') as log:
        suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (Cycle, NoteGoes)])
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    OUT.write_text(json.dumps(dict(run=result.testsRun, failures=[(str(t), e) for t, e in result.failures],
                                   errors=[(str(t), e) for t, e in result.errors]), indent=2), encoding='utf8')
    if not result.wasSuccessful():
        raise RuntimeError('overlap cycle regression failed; see ' + str(OUT))
