# SPDX-License-Identifier: GPL-3.0-or-later
"""AC9 Items in Blender: with a pattern in the scene the ways in add to it (core/item.py, item_ops.py); a file of an
older version, one pattern per garment, is merged with Merge Patterns.

Run: blender -b --factory-startup --python tests/test_items_in_blender.py -- <folder holding ac9_cloth_sim>
"""
import sys
import tempfile
import unittest

import bpy

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import ac9_cloth_sim as A
from ac9_cloth_sim import dress as DR, pattern_view as PV, store as ST
from ac9_cloth_sim.core import draft, spec as S
from ac9_cloth_sim.tests import test_bom_drape as TB
A.register()

SQUARE = [[0, 0], [100, 0], [100, 100], [0, 100]]


class Items(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.xml = TB.write_bom(cls.tmp.name)

    def setUp(self):
        self.ctx = bpy.context

    def tearDown(self):
        coll = bpy.data.collections.get(PV.COLL_NAME)
        for ob in list(coll.objects) if coll is not None else []:
            bpy.data.objects.remove(ob, do_unlink=True)
        for t in list(bpy.data.texts):
            bpy.data.texts.remove(t)
        self.ctx.scene.ac9_cloth_sim.spec_text = None
        ST.invalidate()

    def doc(self, name, pieces):
        sp = S.new_spec(name)
        for i in range(pieces):
            draft.add_polygon(sp, [[x + 150 * i, y] for x, y in SQUARE], name=f"P{i + 1}")
        t = ST.new_text(self.ctx, name)
        ST.put(self.ctx, sp)
        PV.rebuild(self.ctx, sp, ST.get(self.ctx)[1], switch_document=True)
        return t

    def spec(self):
        ST.invalidate()
        return ST.get(self.ctx)[0]

    def check(self):
        sp = self.spec()
        self.assertTrue(PV.integrity(self.ctx, sp)['ok'])
        self.assertEqual(sorted(PV.piece_objects()), sorted(pc['name'] for pc in sp['pieces']))
        return sp

    def test_new_starts_then_adds_an_empty_item(self):
        self.assertEqual(bpy.ops.ac9_cloth_sim.new_pattern(name='First'), {'FINISHED'})
        t = ST.text(self.ctx)
        sp = S.loads(S.dumps(self.spec()))        # the stored spec is shared: edit a copy, as the tools do
        from ac9_cloth_sim import draft_tool as DT
        DT.commit(self.ctx, sp, [draft.add_polygon(sp, SQUARE)])
        self.assertEqual(bpy.ops.ac9_cloth_sim.new_pattern(name='Bag'), {'FINISHED'})
        self.assertIs(ST.text(self.ctx), t)                     # the same pattern, one more item
        sp = self.spec()
        self.assertEqual(len(sp['pieces']), 1)
        self.assertEqual(sp['garments'][-1]['name'], 'Bag')
        from ac9_cloth_sim import tool_tab as TT
        self.assertEqual([g['name'] for g in sp['garments']], ['First', 'Bag'])      # the first has its row too
        self.assertEqual(TT.resolve(self.ctx, sp), 'ITEM')                           # made and shown, as a new pin
        self.ctx.scene.ac9_item_name = ' Tote '
        self.assertEqual([g['name'] for g in self.spec()['garments']], ['First', 'Tote'])
        self.ctx.scene.ac9_item_name = ' '                                           # no empty name
        self.assertEqual(self.ctx.scene.ac9_item_name, 'Tote')

    def test_a_fabric_row_keeps_the_selection_and_assigns(self):
        """Lists > Fabrics: a row shows the fabric and selects nothing; Assign gives it to every selected piece."""
        from ac9_cloth_sim import selection as SEL, tool_tab as TT
        from ac9_cloth_sim.core import fabric as FA
        self.two_items()
        self.select(['P1', 'P3'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.fabric_new('EXEC_DEFAULT'), {'FINISHED'})
        fid = self.spec()['fabrics'][-1]['id']
        self.assertEqual(bpy.ops.ac9_cloth_sim.fabric_select('EXEC_DEFAULT', fabric_id=fid), {'FINISHED'})
        self.assertEqual(set(SEL.pieces(self.ctx)), {'P1', 'P3'})
        self.assertEqual(TT.resolve(self.ctx, self.spec()), 'FABRIC')
        self.assertEqual(bpy.ops.ac9_cloth_sim.fabric_assign('EXEC_DEFAULT', fabric_id=fid), {'FINISHED'})
        self.assertEqual(set(FA.users(self.spec(), fid)), {'P1', 'P3'})
        self.select(['P2'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.fabric_select('EXEC_DEFAULT', fabric_id=fid, pieces=True), {'FINISHED'})
        self.assertEqual(set(SEL.pieces(self.ctx)), {'P1', 'P3'})
        default = self.spec()['default_fabric_id']
        self.assertEqual(bpy.ops.ac9_cloth_sim.fabric_assign('EXEC_DEFAULT', fabric_id=default), {'FINISHED'})
        self.assertFalse(FA.users(self.spec(), fid))
        SEL.apply(self.ctx, [], 'SET')
        self.assertFalse(bpy.ops.ac9_cloth_sim.fabric_assign.poll())

    def test_the_same_bom_twice_is_two_items(self):
        self.assertEqual(bpy.ops.ac9_cloth_sim.import_bom(filepath=self.xml), {'FINISHED'})
        t, n = ST.text(self.ctx), len(self.spec()['pieces'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.import_bom(filepath=self.xml), {'FINISHED'})
        self.assertIs(ST.text(self.ctx), t)
        sp = self.check()
        self.assertEqual(len(sp['pieces']), 2 * n)
        self.assertEqual(len(sp['sources']), 2)
        self.assertEqual(bpy.ops.ac9_cloth_sim.seams_from_bom(), {'FINISHED'})
        self.assertEqual(len(self.spec()['pieces']), 2 * n)

    def test_bom_added_to_a_drawn_pattern(self):
        self.doc('Drawn', 2)
        self.assertEqual(bpy.ops.ac9_cloth_sim.import_bom(filepath=self.xml), {'FINISHED'})
        sp = self.check()
        self.assertIn('P1', [pc['name'] for pc in sp['pieces']])
        self.assertGreater(len(sp['pieces']), 2)
        self.assertEqual(sp['pieces'][0]['edges'], draft.piece(sp, 'P1')['edges'])

    def test_merge_patterns_of_an_older_file(self):
        from ac9_cloth_sim import pin_paint as PINP
        a = self.doc('MergeA', 2)
        PINP.save(self.ctx, [{'id': 'p1', 'name': 'Pin', 'fields': {'P1': {'pts': [[10.0, 10.0]]}}}], text=a)
        b = self.doc('MergeB', 3)
        bpy.context.preferences.edit.use_global_undo = True
        bpy.ops.ed.undo_push(message='before merge')
        self.assertTrue(bpy.ops.ac9_cloth_sim.merge_patterns.poll())
        self.assertEqual(bpy.ops.ac9_cloth_sim.merge_patterns('EXEC_DEFAULT', True), {'FINISHED'})
        self.assertIs(ST.text(self.ctx), b)
        sp = self.check()
        self.assertEqual(len(sp['pieces']), 5)
        self.assertEqual([t for t, _ in DR.garment_records()], [b])       # A is merged, no longer a garment
        self.assertEqual(a.get('merged_into'), b.name)
        self.assertFalse(bpy.ops.ac9_cloth_sim.merge_patterns.poll())
        pins = PINP.load(text=b)                                          # A's pin came along, on A's P1 moved right
        self.assertEqual(len(pins), 1)
        (name, f), = pins[0]['fields'].items()
        self.assertNotEqual(name, 'P1')
        x0 = draft.piece(sp, name)['edges'][0]['pts'][0][0]
        self.assertAlmostEqual(f['pts'][0][0], 10.0 + x0, places=3)
        self.assertEqual(bpy.ops.ed.undo(), {'FINISHED'})                 # Undo: two patterns again
        ST.invalidate()
        a2 = next(t for t in bpy.data.texts if t.name.endswith('MergeA'))
        self.assertIsNone(a2.get('merged_into'))
        self.assertEqual(len(DR.garment_records()), 2)

    def two_items(self):
        """A pattern of 3 pieces: P1, P2 in item G1, P3 in G2 (a person's items)."""
        from ac9_cloth_sim import draft_tool as DT
        from ac9_cloth_sim.core import item as I
        self.doc('Items', 3)
        sp = S.loads(S.dumps(self.spec()))
        I.normalize(sp)
        gid = I.new_item(sp, 'Second')
        sp['pieces'][2]['garment'] = gid
        DT.commit(self.ctx, sp, [])
        return gid

    def select(self, names):
        from ac9_cloth_sim import selection as SEL
        SEL.apply(self.ctx, names, 'SET', active=names[0], interaction=True)

    def test_move_to_item(self):
        gid = self.two_items()
        self.select(['P1'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.move_to_item('EXEC_DEFAULT', garment=gid), {'FINISHED'})
        sp = self.spec()
        self.assertEqual({pc['name']: pc['garment'] for pc in sp['pieces']}, {'P1': gid, 'P2': 'G1', 'P3': gid})

    def test_the_field_moves_on_the_first_pick(self):
        """AC9 Item of AC9 Piece calls it with the item picked: no second list (user 2026-12-25)."""
        gid = self.two_items()
        self.select(['P1'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.move_to_item('INVOKE_DEFAULT', garment=gid), {'FINISHED'})
        self.assertEqual({pc['name']: pc['garment'] for pc in self.spec()['pieces']}, {'P1': gid, 'P2': 'G1', 'P3': gid})

    def test_a_state_for_a_whole_item(self):
        """An unused piece stays Off through Freeze and Active; an item that is all Off comes back; no other item's."""
        self.two_items()                                   # G1: P1, P2; the second: P3
        states = lambda: [S.piece_state(pc) for pc in self.spec()['pieces']]
        press = lambda s: bpy.ops.ac9_cloth_sim.piece_state('EXEC_DEFAULT', state=s, scope='ITEM', item='G1')
        on, frozen, off = S.PIECE_STATES
        self.assertEqual((states(), off), ([on] * 3, 'off_all'))
        bpy.ops.ac9_cloth_sim.piece_state('EXEC_DEFAULT', state=off, scope='PIECE', piece='P2', solo=True)
        for s, want in ((frozen, [frozen, off, on]), (on, [on, off, on]), (off, [off, off, on]), (on, [on, on, on])):
            press(s)
            self.assertEqual(states(), want)

    def test_a_drawn_piece_joins_the_row_pressed_last(self):
        from ac9_cloth_sim import item_ops as IO
        gid = self.two_items()
        into = lambda: IO.draw_item(self.ctx, self.spec())
        self.assertEqual(into(), gid)                      # none pressed: the item made last
        self.assertEqual(bpy.ops.ac9_cloth_sim.select_garment('EXEC_DEFAULT', garment='G1'), {'FINISHED'})
        self.assertEqual(into(), 'G1')
        self.select(['P3'])                                # a piece picked elsewhere does not move it
        self.assertEqual(into(), 'G1')
        for add in (lambda sp: draft.add_polygon(sp, SQUARE, item=into()),
                    lambda sp: draft.add_ellipse(sp, (0, 0), 50, 50, item=into())):
            sp = S.loads(S.dumps(self.spec()))
            nm = add(sp)
            self.assertEqual(draft.piece(sp, nm)['garment'], 'G1')
        bpy.ops.ac9_cloth_sim.new_pattern('EXEC_DEFAULT')
        new = self.spec()['garments'][-1]['id']
        self.assertEqual(into(), new)
        self.assertEqual(bpy.ops.ac9_cloth_sim.remove_garment('EXEC_DEFAULT', garment=new), {'FINISHED'})
        self.assertEqual(into(), gid)                      # gone: the item made last

    def test_the_eye_of_an_item(self):
        from ac9_cloth_sim import piece_hide as PH
        self.two_items()                                   # G1: P1, P2; the second: P3
        hid = lambda: set(PH.names(self.ctx.scene, self.spec()))
        press = lambda: bpy.ops.ac9_cloth_sim.hide_piece('EXEC_DEFAULT', whole_item=True, item='G1')
        bpy.ops.ac9_cloth_sim.hide_piece('EXEC_DEFAULT', piece='P1')
        for want in ({'P1', 'P2'}, set()):                 # one still seen: all hidden; all hidden: all shown
            self.assertEqual(press(), {'FINISHED'})
            self.assertEqual(hid(), want)
        bpy.ops.ac9_cloth_sim.piece_state('EXEC_DEFAULT', state='off_all', scope='PIECE', piece='P2', solo=True)
        press()
        self.assertEqual(hid(), {'P1'})

    def test_new_item_from_selection(self):
        """The right-click's New AC9 Item from Selection: the selected pieces leave for an item of their own; all the
        pieces of one item are left as they are."""
        self.two_items()                                   # G1: P1, P2; the second: P3
        self.select(['P1'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.garment_from_selection('EXEC_DEFAULT'), {'FINISHED'})
        sp = self.spec()
        own = {pc['name']: pc['garment'] for pc in sp['pieces']}
        self.assertEqual(len(set(own.values())), 3)
        self.assertEqual({g['id'] for g in sp['garments']}, set(own.values()))
        self.assertEqual(next(g['name'] for g in sp['garments'] if g['id'] == own['P1']), S.item_name(own['P1'][1:]))
        self.select(['P1'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.garment_from_selection('EXEC_DEFAULT'), {'CANCELLED'})
        self.assertEqual(self.spec()['garments'], sp['garments'])
        for g in sp['garments']:                           # a red row whose split is right: confirmed the same way
            if g['id'] == own['P1']:
                g.update(source='bom', check='joined by the layout')
        ST.put(self.ctx, sp)
        self.assertEqual(bpy.ops.ac9_cloth_sim.garment_from_selection('EXEC_DEFAULT'), {'FINISHED'})
        got = next(g for g in self.spec()['garments'] if g['id'] == own['P1'])
        self.assertEqual((got['source'], got['check']), ('user', ''))
        self.assertEqual(len(self.spec()['garments']), 3)

    def test_confirm_and_delete_empty_from_the_rows(self):
        """AC9 Item: Confirm takes the red off and moves nothing; Delete takes away an empty item only."""
        gid = self.two_items()
        sp = S.loads(S.dumps(self.spec()))
        next(g for g in sp['garments'] if g['id'] == gid).update(source='bom', check='joined by the layout')
        ST.put(self.ctx, sp)
        own = lambda: {pc['name']: pc['garment'] for pc in self.spec()['pieces']}
        before = own()
        self.assertEqual(bpy.ops.ac9_cloth_sim.confirm_garment('EXEC_DEFAULT', garment=gid), {'FINISHED'})
        got = next(g for g in self.spec()['garments'] if g['id'] == gid)
        self.assertEqual((got['source'], got['check'], own()), ('user', '', before))
        self.assertEqual(bpy.ops.ac9_cloth_sim.confirm_garment('EXEC_DEFAULT', garment=gid), {'CANCELLED'})
        self.assertEqual(bpy.ops.ac9_cloth_sim.remove_garment('EXEC_DEFAULT', garment=gid), {'CANCELLED'})
        self.assertEqual(len(self.spec()['garments']), 2)
        self.select(['P3'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.move_to_item('EXEC_DEFAULT', garment='G1'), {'FINISHED'})
        self.assertIn(gid, {g['id'] for g in self.spec()['garments']})      # made by hand: it stays, empty
        self.assertEqual(bpy.ops.ac9_cloth_sim.remove_garment('EXEC_DEFAULT', garment=gid), {'FINISHED'})
        self.assertEqual([g['id'] for g in self.spec()['garments']], ['G1'])
        self.assertEqual(set(own().values()), {'G1'})

    def test_a_default_name_is_known_in_every_version(self):
        for name in ('Item 2', 'Garment 2', '衣服 2'):
            self.assertTrue(S.is_item_name(name, 2))
        self.assertFalse(S.is_item_name('Item 3', 2))
        self.assertFalse(S.is_item_name('Skirt', 2))

    def test_item_row_keeps_the_picked_pieces(self):
        from ac9_cloth_sim import selection as SEL
        from ac9_cloth_sim import tool_tab as TT
        gid = self.two_items()
        self.select(['P1'])
        self.assertEqual(bpy.ops.ac9_cloth_sim.select_garment('EXEC_DEFAULT', garment=gid), {'FINISHED'})
        self.assertEqual(set(SEL.pieces(self.ctx)), {'P1'})              # to be given to the item of the row
        self.assertEqual(TT.resolve(self.ctx, self.spec()), 'ITEM')
        self.assertEqual(bpy.ops.ac9_cloth_sim.item_assign('EXEC_DEFAULT', garment=gid), {'FINISHED'})
        self.assertEqual({p['name'] for p in self.spec()['pieces'] if p['garment'] == gid}, {'P1', 'P3'})
        self.assertEqual(TT.resolve(self.ctx, self.spec()), 'ITEM')
        bpy.ops.ac9_cloth_sim.item_assign('EXEC_DEFAULT', garment='G1')
        self.assertEqual(bpy.ops.ac9_cloth_sim.select_garment('EXEC_DEFAULT', garment=gid, pieces=True), {'FINISHED'})
        self.assertEqual(set(SEL.pieces(self.ctx)), {'P3'})
        self.assertEqual(TT.resolve(self.ctx, self.spec()), 'ITEM')      # the item over its pieces' panel
        self.select(['P3'])                                             # a piece picked: the piece only
        TT.piece_clicked(self.ctx)
        self.assertEqual(TT.resolve(self.ctx, self.spec()), 'PIECE')
        self.assertEqual(bpy.ops.ac9_cloth_sim.select_garment('EXEC_DEFAULT', garment='G1', extend=True, pieces=True), {'FINISHED'})
        self.assertEqual(TT.resolve(self.ctx, self.spec()), 'PIECE')     # two items: no one item to show

    def test_guide_narrows_only_to_a_whole_item(self):
        from ac9_cloth_sim import export_retopo as ER
        self.two_items()
        sp = self.spec()
        for picked, want in ((['P1'], None), (['P1', 'P2'], 'G1'), (['P3'], None), (['P1', 'P3'], None)):
            self.select(picked)
            self.assertEqual(ER.item_of_selection(self.ctx, sp), want, picked)

    def test_guide_of_one_item(self):
        import os
        import numpy as np
        from ac9_cloth_sim import blend_record as BR, export_retopo as ER, result_reference as RR
        from ac9_cloth_sim.core import pattern_build as PB
        import os as _os
        sys.path.insert(0, _os.path.dirname(__file__))
        from symmetry_scene import inputs
        gid = self.two_items()
        sp = self.spec()
        pat, tris, idx, X = inputs(sp)
        folder = os.path.join(self.tmp.name, 'result_items')
        os.makedirs(folder, exist_ok=True)
        RR.write_result(folder, 'carried', pat['names'], idx['offs'], idx['F'], idx['fp'], idx['flat'], X, S.dumps(sp),
                        pattern=pat, stitches=np.zeros((0, 2), np.int64),
                        info={'mesh': {'h_mm': 20, 'mesher': PB.MESHER_VERSION}})
        names = [str(n) for n in pat['names']]
        g = DR.garment_object(self.ctx, DR.garment_name(sp), idx['flat'], idx['F'], idx['fp'], X, names)
        g['ac9_job'] = folder
        BR.remember_spec(g, S.dumps(sp), folder)
        BR.note(g, folder)
        whole, wi = ER.build_guide(self.ctx, g)
        one, oi = ER.build_guide(self.ctx, g, gid)
        mine = [i for i, n in enumerate(names) if n == 'P3']
        faces = int(np.isin(idx['fp'], mine).sum())
        self.assertEqual(oi['tris'], faces)
        self.assertEqual(oi['verts'], len(np.unique(idx['F'][np.isin(idx['fp'], mine)])))
        self.assertEqual(wi['tris'], len(idx['F']))
        self.assertNotEqual(one.name, whole.name)
        self.assertIn(whole.name, bpy.data.objects)                     # the item's Guide did not replace it
        for ob in (one, whole, g):
            bpy.data.objects.remove(ob, do_unlink=True)

    def test_refused_outside_object_mode(self):
        self.doc('ModeA', 1)
        self.doc('ModeB', 1)
        me = bpy.data.meshes.new('ModeEdit')
        me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        ob = bpy.data.objects.new('ModeEdit', me)
        self.ctx.scene.collection.objects.link(ob)
        self.ctx.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            self.assertFalse(bpy.ops.ac9_cloth_sim.merge_patterns.poll())
            self.assertFalse(bpy.ops.ac9_cloth_sim.new_pattern.poll())
        finally:
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(ob, do_unlink=True)
            bpy.data.meshes.remove(me)


result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Items))
if not result.wasSuccessful():
    raise RuntimeError('AC9 Items in Blender failed')
