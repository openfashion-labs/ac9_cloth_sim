"""One question about many pieces reads the scene once, answers as the exact per-object lookup does, and keeps nothing.
A pick skips the pieces far from the pointer and takes what a pick over every piece takes."""
import random
import unittest
from unittest.mock import patch
import bpy
import numpy as np
from ac9_cloth_sim import draft_tool as T, pattern_view as PV, store, view_visibility as V
from ac9_cloth_sim.core import draft as D, spec as S


def exact(context, owners):
    return frozenset(n for n, ob in owners.items() if V.object_allowed(context, ob))


class Membership(unittest.TestCase):
    def setUp(self):
        self.made, self.colls = [], []
        self.root = self.coll('Lookup', bpy.context.scene.collection)
        self.obs = {n: self.ob(n, self.root) for n in 'ABCDEF'}

    def tearDown(self):
        for ob in self.made:
            try:
                bpy.data.objects.remove(ob, do_unlink=True)
            except ReferenceError:
                pass
        for c in reversed(self.colls):
            bpy.data.collections.remove(c)

    def coll(self, name, parent):
        c = bpy.data.collections.new(name)
        parent.children.link(c)
        self.colls.append(c)
        return c

    def ob(self, name, coll):
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        self.made.append(ob)
        return ob

    def same(self, want=None):
        bpy.context.view_layer.update()
        got = V.allowed_names(bpy.context, self.obs)
        self.assertEqual(got, exact(bpy.context, self.obs))
        members = V._members(bpy.context)
        for ob in self.obs.values():
            self.assertEqual(V.object_decoration_allowed(bpy.context, ob, _scene=members),
                             V.object_decoration_allowed(bpy.context, ob))
        if want is not None:
            self.assertEqual(got, frozenset(want))

    def test_same_as_the_exact_lookup_and_nothing_is_kept(self):
        self.same('ABCDEF')
        nested = self.coll('Nested', self.root)
        nested.objects.link(self.obs['A'])                     # linked twice
        self.root.objects.unlink(self.obs['B'])                # an orphan
        self.same('ACDEF')
        nested.objects.link(self.obs['B'])
        self.same('ABCDEF')
        self.obs['C'].hide_set(True)
        self.obs['D'].hide_viewport = True
        self.obs['E']['ac9_display_hidden'] = True
        self.obs['E'].hide_set(True)
        self.same('ABF')
        self.assertTrue(V.object_decoration_allowed(bpy.context, self.obs['E'], _scene=V._members(bpy.context)))
        layer = bpy.context.view_layer.layer_collection.children[self.root.name]
        layer.exclude = True
        self.same('')
        layer.exclude = False
        self.same()
        self.obs['F'].name = 'Renamed'
        self.same()

    def test_another_scene_and_a_removed_object(self):
        other = bpy.data.scenes.new('Other')
        try:
            other.collection.objects.link(self.obs['A'])
            with bpy.context.temp_override(scene=other, view_layer=other.view_layers[0]):
                self.assertEqual(V.allowed_names(bpy.context, self.obs), exact(bpy.context, self.obs))
                self.assertNotIn('B', V.allowed_names(bpy.context, self.obs))
        finally:
            bpy.data.scenes.remove(other)
        bpy.data.objects.remove(self.obs['F'], do_unlink=True)
        self.assertNotIn('F', V.allowed_names(bpy.context, self.obs))
        self.assertNotIn('F', exact(bpy.context, self.obs))

    def test_the_scene_is_read_once_for_all_pieces(self):
        for ob in self.obs.values():
            ob[PV.PIECE_PROP] = ob.name
        seen = []
        real = V._in_scene
        with patch.object(PV, 'piece_objects', return_value=self.obs), \
                patch.object(V, '_members', wraps=V._members) as made, \
                patch.object(V, '_in_scene', side_effect=lambda c, o, m=None: (seen.append(m), real(c, o, m))[1]):
            for ask in (lambda: V.pattern_names(bpy.context), lambda: V.allowed_names(bpy.context, self.obs)):
                made.reset_mock()
                seen.clear()
                ask()
                self.assertEqual(made.call_count, 1)
                self.assertGreaterEqual(len(seen), len(self.obs))
                self.assertNotIn(None, seen)               # no search through the scene by name


def pattern():
    rng = random.Random(7)
    sp = S.new_spec('Pick')
    for i in range(12):                                    # some overlap, some narrow, some far away
        x, y = (i % 4) * 260.0, (i // 4) * 300.0
        w = 24.0 if i % 5 == 0 else 300.0
        D.add_polygon(sp, D.rect_points(np.array([x, y]), np.array([x + w, y + 220.0])), 'P')
    for i, pc in enumerate(sp['pieces']):
        P = D.corners(pc)
        lo, hi = P.min(0), P.max(0)
        a, b = lo + (hi - lo) * (0.2, 0.3), lo + (hi - lo) * (0.8, 0.7)
        pc.setdefault('internals', []).append({'id': 'l%d' % i, 'kind': 'internal', 'pts': [a.tolist(), b.tolist()]})
        if i % 3 == 0:                                     # a line that leaves its piece
            pc['internals'].append({'id': 'o%d' % i, 'kind': 'internal',
                                    'pts': [hi.tolist(), (hi + (90.0, rng.uniform(-60, 60))).tolist()]})
        if i % 4 == 1:                                     # a curve whose handles stand outside the outline
            e = pc['edges'][0]
            p, q = np.asarray(e['pts'][0], float), np.asarray(e['pts'][-1], float)
            c = [(p + (20.0, -130.0)).tolist(), (q + (-20.0, -130.0)).tolist()]
            e['ctrl'] = c
            e['pts'] = np.asarray(D.bezier_pts(p, c[0], c[1], q)).tolist()
        pc['enabled'] = i != 6
    return sp


class Pick(unittest.TestCase):
    def setUp(self):
        self.spec = pattern()
        self.outlines = {pc['name']: S.Outline(pc) for pc in self.spec['pieces']}
        self.names = frozenset(pc['name'] for pc in self.spec['pieces'][:-1])      # the last one is hidden
        self.at, self.scale = np.zeros(2), 1.0
        handles = {(pc['name'], e['id'], w) for pc in self.spec['pieces'] for e in pc['edges']
                   for w in range(len(e.get('ctrl') or []))}
        for p in (patch.object(V, 'pattern_names', return_value=self.names),
                  patch.object(V, 'allowed_names', side_effect=lambda c, o: frozenset(o)),
                  patch.object(PV, 'piece_objects', return_value={}),
                  patch.object(T, 'shown_handles', return_value=handles),
                  patch.object(T, 'mouse_mm', side_effect=lambda *a: self.at),
                  patch.object(T, 'px_to_mm', side_effect=lambda *a: self.scale)):
            p.start()
            self.addCleanup(p.stop)

    def pick(self):
        return T.pick_any(None, self.spec, self.outlines, None, 0, 0)

    def test_same_hit_as_over_every_piece(self):
        P = np.vstack([o.B for o in self.outlines.values()])
        lo, hi = P.min(0) - 200, P.max(0) + 200
        rng = np.random.default_rng(3)
        anchors = [np.asarray(p, float) for pc in self.spec['pieces'] for p in
                   [*D.corners(pc), *(h for e in pc['edges'] for h in e.get('ctrl') or []),
                    *(q for it in pc['internals'] for q in it['pts'])]]
        points = [*rng.uniform(lo, hi, (500, 2)), *(a + rng.normal(0, 8, 2) for a in anchors for _ in range(3))]
        kinds = set()
        for scale in (0.2, 1.0, 6.0):
            self.scale = scale
            for self.at in points:
                got = self.pick()
                with patch.object(T, '_near_pieces', side_effect=lambda spec, o, names, *a: [pc for pc in spec['pieces'] if pc['name'] in names]):
                    self.assertEqual(got, self.pick(), (scale, tuple(self.at)))
                kinds.add(got and got[0])
        self.assertTrue({None, 'corner', 'handle', 'iend', 'edge', 'iline', 'piece'} <= kinds, kinds)

    def test_far_pieces_are_skipped_and_boxes_follow_the_document(self):
        q = np.array([100.0, 100.0])
        every = {pc['name'] for pc in self.spec['pieces']}
        with patch.dict(store._cache, spec=self.spec, outlines=self.outlines), \
                patch.object(T, '_pick_box', wraps=T._pick_box) as box:
            self.assertLess(len(T._near_pieces(self.spec, self.outlines, every, q, 1.0)), 4)
            T._near_pieces(self.spec, self.outlines, every, q, 1.0)
            self.assertEqual(box.call_count, len(self.spec['pieces']))         # measured once
            with patch.object(store, 'GEN', [store.GEN[0] + 1]):
                T._near_pieces(self.spec, self.outlines, every, q, 1.0)
            self.assertEqual(box.call_count, 2 * len(self.spec['pieces']))     # the document changed
        with patch.object(T, '_pick_box', wraps=T._pick_box) as box:           # a spec still being edited
            T._near_pieces(self.spec, self.outlines, every, q, 1.0)
            T._near_pieces(self.spec, self.outlines, every, q, 1.0)
            self.assertEqual(box.call_count, 2 * len(self.spec['pieces']))

    def test_a_broken_document_picks_as_before(self):
        first, hidden = self.spec['pieces'][0], self.spec['pieces'][-1]
        del self.outlines[hidden['name']]                  # a hidden piece is not asked for its outline
        first['internals'][0]['ctrl'] = [[1.0, 2.0, 3.0]]
        twin = dict(self.spec['pieces'][5], name=self.spec['pieces'][1]['name'])
        self.spec['pieces'].insert(7, twin)                # one name twice, two places
        q = D.corners(twin)[0]
        near = T._near_pieces(self.spec, self.outlines, self.names, q, 1.0)
        self.assertTrue(any(pc is twin for pc in near))
        self.assertTrue(any(pc is first for pc in near))
        self.assertFalse(any(pc is hidden for pc in near))


if __name__ == '__main__':
    unittest.main()
