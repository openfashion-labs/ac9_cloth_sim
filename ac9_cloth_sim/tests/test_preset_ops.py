"""Save Item Preset and Add Item Preset (0.8.0, preset_ops.py): a file round trip in Blender."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import bpy

args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
if args:
    sys.path.insert(0, args[0])
import ac9_cloth_sim as A
from ac9_cloth_sim import draft_tool as T, store as ST, selection as SEL
from ac9_cloth_sim.core import clones as CL, draft as D, item as IT, preset as P, spec as S

A.register()
ctx = bpy.context


def fixture():
    sp = S.new_spec('Preset test')
    D.add_polygon(sp, [[0, 0], [200, 0], [200, 100], [0, 100]], name='Cuff')
    CL.clone(sp, ['Cuff'])
    sp['source'] = {'kind': 'bom', 'path': 'C:/nowhere/marker_path.xml'}
    m = bpy.data.materials.new('Preset look')
    for pc in sp['pieces']:
        pc['look'] = {'material': m.name, 'uid': 'u1'}
    return IT.normalize(sp)


class RoundTrip(unittest.TestCase):
    def setUp(self):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        self.dir = tempfile.mkdtemp()
        sp = fixture()
        ST.new_text(ctx, sp['name'])
        T.commit(ctx, sp, [p['name'] for p in sp['pieces']])
        self.names = [p['name'] for p in sp['pieces']]

    def test_save_then_add_twice(self):
        path = os.path.join(self.dir, 'cuffs.blend')
        with patch.object(SEL, 'pattern_pieces', return_value=self.names):
            self.assertEqual(bpy.ops.ac9_cloth_sim.save_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        self.assertTrue(os.path.exists(path))
        with open(path, 'rb') as f:
            self.assertNotIn(b'marker_path', f.read())         # no file path goes with it
        texts, mats = len(bpy.data.texts), len(bpy.data.materials)
        for _ in range(2):
            self.assertEqual(bpy.ops.ac9_cloth_sim.add_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        sp = ST.get(ctx)[0]
        self.assertEqual(len(sp['pieces']), 6)
        self.assertEqual(len(CL.groups(sp)), 3)
        self.assertEqual(CL.apart(sp), [])
        self.assertEqual(S.check(sp), [])
        self.assertEqual(len(bpy.data.texts), texts)              # the preset's Text read and gone
        self.assertEqual(len(bpy.data.materials), mats)          # its look is the one here

    def test_an_image_by_a_relative_path_is_found_from_another_file(self):
        src = os.path.join(self.dir, 'work')
        os.makedirs(os.path.join(src, 'textures'))
        im = bpy.data.images.new('gen', 8, 8)
        im.filepath_raw, im.file_format = os.path.join(src, 'textures', 'swatch.png'), 'PNG'
        im.save()
        bpy.data.images.remove(im)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(src, 'main.blend'))
        im = bpy.data.images.load(os.path.join(src, 'textures', 'swatch.png'))
        im.name, im.filepath = 'swatch.png', '//textures/swatch.png'
        m = bpy.data.materials[ST.get(ctx)[0]['pieces'][0]['look']['material']]
        m.use_nodes = True
        m.node_tree.nodes.new('ShaderNodeTexImage').image = im
        os.makedirs(os.path.join(self.dir, 'presets'))
        path = os.path.join(self.dir, 'presets', 'cuffs.blend')
        with patch.object(SEL, 'pattern_pieces', return_value=self.names):
            self.assertEqual(bpy.ops.ac9_cloth_sim.save_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        self.assertEqual(im.filepath, '//textures/swatch.png')       # the open file keeps its own path
        bpy.ops.wm.read_homefile(use_empty=True)
        self.assertEqual(bpy.ops.ac9_cloth_sim.add_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        im = bpy.data.images['swatch.png']
        self.assertTrue(os.path.isfile(bpy.path.abspath(im.filepath)), im.filepath)
        self.assertGreater(im.size[0], 0)

    def test_a_file_with_no_preset_changes_nothing(self):
        path = os.path.join(self.dir, 'other.blend')
        bpy.data.libraries.write(path, {bpy.data.materials['Preset look']})
        before = S.dumps(ST.get(ctx)[0])
        self.assertEqual(bpy.ops.ac9_cloth_sim.add_item_preset('EXEC_DEFAULT', filepath=path), {'CANCELLED'})
        self.assertEqual(S.dumps(ST.get(ctx)[0]), before)


FIXTURES = os.environ.get('AC9_FIXTURES', '')     # the developers' test garments, not in this repository
STANDARD = os.path.join(FIXTURES, 'blends')


@unittest.skipUnless(FIXTURES, 'AC9_FIXTURES is not set')
class StandardGarment(unittest.TestCase):
    """Completion 1 (Fable 12/19): the standard test garment saved whole, added to an empty scene."""
    def test_whole_garment_round_trip_into_an_empty_scene(self):
        sys.path.insert(0, os.path.dirname(STANDARD))
        import standard as F
        tmp = tempfile.mkdtemp()
        blend = F.copy_standard(tmp)
        bpy.ops.wm.open_mainfile(filepath=blend)
        c = bpy.context
        sp = ST.get(c)[0]
        names = [p['name'] for p in sp['pieces']]
        path = os.path.join(tmp, 'whole.blend')
        with patch.object(SEL, 'pattern_pieces', return_value=names):
            self.assertEqual(bpy.ops.ac9_cloth_sim.save_item_preset('EXEC_DEFAULT', filepath=blend), {'CANCELLED'})
            self.assertEqual(bpy.ops.ac9_cloth_sim.save_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        bpy.ops.wm.read_homefile(use_empty=True)
        c = bpy.context
        self.assertIsNone(ST.get(c)[0])
        self.assertEqual(bpy.ops.ac9_cloth_sim.add_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        got = ST.get(c)[0]
        self.assertEqual([p['name'] for p in got['pieces']], names)
        for a, b in zip(sp['pieces'], got['pieces']):
            self.assertEqual(a['edges'], b['edges'])
        self.assertEqual([s['id'] for s in got['seams']], [s['id'] for s in sp['seams']])
        self.assertEqual(S.check(got), [])
        self.assertFalse([n for n, v in (got.get('placement') or {}).items() if v.get('guide') != S.FLAT])

    def test_the_same_body_gets_the_pieces_back_as_placed(self):
        """A file with the same body and no pattern, and then a second time beside the first (user 2026-12-24)."""
        sys.path.insert(0, os.path.dirname(STANDARD))
        import standard as F
        from ac9_cloth_sim import placed_view as PLV
        tmp = tempfile.mkdtemp()
        bpy.ops.wm.open_mainfile(filepath=F.copy_standard(tmp))
        c = bpy.context
        sp = ST.get(c)[0]
        rows = sp['placement']
        names = [p['name'] for p in sp['pieces'] if p['name'] in rows]
        ob = c.scene.ac9_cloth_sim.body or bpy.data.objects[sp['body']['object']]
        body, path, bodies = ob.name, os.path.join(tmp, 'placed.blend'), os.path.join(tmp, 'body.blend')
        with patch.object(SEL, 'pattern_pieces', return_value=names):
            self.assertEqual(bpy.ops.ac9_cloth_sim.save_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        bpy.data.libraries.write(bodies, {ob})
        bpy.ops.wm.read_homefile(use_empty=True)
        c = bpy.context
        with bpy.data.libraries.load(bodies, link=False) as (_src, dst):
            dst.objects = [body]
        c.scene.collection.objects.link(dst.objects[0])
        c.view_layer.update()
        c.scene.ac9_cloth_sim.body = dst.objects[0]
        self.assertEqual(bpy.ops.ac9_cloth_sim.add_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        got = ST.get(c)[0]
        self.assertEqual(set(got['placement']), set(names))
        for n in names:
            for k in ('guide', 'theta', 'h'):
                self.assertEqual(got['placement'][n].get(k), rows[n].get(k), (n, k))
        self.assertEqual(len(got['garments']), len({p.get('garment') for p in got['pieces']}))   # no empty item left
        first = {n: [tuple(v.co) for v in o.data.vertices] for n, o in PLV.objects(got).items()}
        self.assertTrue(first)
        on = {p['name'] for p in got['pieces'] if p.get('enabled', True)}
        self.assertEqual(set(first), on & set(names))
        self.assertEqual(bpy.ops.ac9_cloth_sim.add_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        two = PLV.objects(ST.get(c)[0])
        self.assertNotIn(P.IDS, ST.get(c)[0])
        self.assertEqual(len(two), 2 * len(first))
        for n, co in first.items():                      # the first item's shapes are not touched
            self.assertEqual([tuple(v.co) for v in two[n].data.vertices], co)
        self.another_name_and_none(c, F, SEL)

    def another_name_and_none(self, c, F, SEL):
        """A guide a person added, saved, then added where the same guide has another name, then where there is none."""
        from ac9_cloth_sim import guide_edit as GE, placed_view as PLV
        sp = S.loads(S.dumps(ST.get(c)[0]))
        n, row = next((n, r) for n, r in sp['placement'].items() if r['guide'] == 'leg_L' and D.piece(sp, n).get('enabled', True))
        was = dict(sp['guides'])
        def third(key):
            return dict(was, **{key: dict(was['leg_L'], kind='custom', side='L', source='cursor', part='leg', part_no=2, name=key)})
        sp['guides'], row['guide'] = third('Mine'), 'Mine'
        ST.put(c, sp)
        path = os.path.join(tempfile.mkdtemp(), 'third.blend')
        with patch.object(SEL, 'pattern_pieces', return_value=[n]):
            self.assertEqual(bpy.ops.ac9_cloth_sim.save_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
        for guides, on in ((third('Yours'), 'Yours'), (was, None)):
            sp = S.loads(S.dumps(ST.get(c)[0]))
            sp['guides'], sp['placement'][n]['guide'] = guides, 'leg_L'
            ST.put(c, sp)
            old = set(p['name'] for p in sp['pieces'])
            self.assertEqual(bpy.ops.ac9_cloth_sim.add_item_preset('EXEC_DEFAULT', filepath=path), {'FINISHED'})
            got = ST.get(c)[0]
            new, = {p['name'] for p in got['pieces']} - old
            self.assertEqual((got['placement'].get(new) or {}).get('guide'), on)
            self.assertEqual(new in PLV.objects(got), on is not None)            # and shown in 3D
        self.assertEqual(GE.ident_text(['leg', '', 2, 'L']), "Leg · 2 · Left")


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]])
