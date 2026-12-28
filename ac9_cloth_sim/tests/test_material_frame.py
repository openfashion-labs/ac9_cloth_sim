"""Material landmarks survive layout organization, remeshing and serialization."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = '_ac9_material_test'
definition = importlib.util.spec_from_file_location(PACKAGE, ROOT / '__init__.py',
                                                   submodule_search_locations=[str(ROOT)])
package = importlib.util.module_from_spec(definition)
sys.modules[PACKAGE] = package
definition.loader.exec_module(package)
S = __import__(PACKAGE + '.core.spec', fromlist=['spec'])
D = __import__(PACKAGE + '.core.draft', fromlist=['draft'])
TR = __import__(PACKAGE + '.core.transfer', fromlist=['transfer'])


def fixture():
    s = S.new_spec('material-test')
    D.add_polygon(s, [(0, 0), (30, 0), (30, 20), (0, 20)], name='A')
    s['placement']['A'] = {'guide': 'flat', 'anchor': [15, 10],
                            'flat': {'o': [0, 0, 100], 'R': np.eye(3).tolist()}}
    v = np.array([[0, 0], [30, 0], [30, 20], [0, 20], [15, 10]], float)
    t = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
    x = np.c_[v, [100, 100, 100, 100, 105]]
    p = {'names': np.array(['A']), 'V0': v, 'nb': np.array([4])}
    idx = {'flat': v, 'F': t, 'fp': np.zeros(4, int), 'offs': np.array([0])}
    return s, p, idx, x, [t]


class MaterialFrames(unittest.TestCase):
    def test_a_piece_not_moved_is_kept_and_a_moved_one_mapped(self):
        # normalized_target no longer maps a piece by the identity (2026-12-10): the result must stay the same
        from importlib import import_module
        mf = import_module(PACKAGE + '.core.material_frame')
        old, pat, *_ = fixture()
        D.add_polygon(old, [(50, 0), (80, 0), (80, 20), (50, 20)], name='B')
        old = S.loads(S.dumps(old))
        new = S.loads(S.dumps(old))
        D.move_piece(new, 'B', shift=(20.0, 0.0))
        target, pat2, maps = mf.normalized_target(old, new, pat)
        self.assertEqual(sorted(maps), ['A', 'B'])
        self.assertEqual(D.piece(target, 'A')['edges'], D.piece(new, 'A')['edges'])
        self.assertIsNot(D.piece(target, 'A'), D.piece(new, 'A'))        # still a copy, not the caller's piece
        np.testing.assert_allclose(mf.map_points(D.piece(target, 'B')['edges'][0]['pts'], None),
                                   D.piece(old, 'B')['edges'][0]['pts'], atol=1e-9)
        np.testing.assert_array_equal(pat2['V0'], pat['V0'])

    def test_unchanged_gives_what_the_three_steps_give(self):
        # one remembered answer for (mapping, whole-piece move) instead of correspondence -> map_piece ->
        # legacy_translation on every press, twice: the same values on a piece kept, moved, turned, edited, legacy
        from importlib import import_module
        mf = import_module(PACKAGE + '.core.material_frame')
        def by_steps(old, new):
            mapping = mf.correspondence(old, new)
            return mapping, mf.legacy_translation(old, mf.map_piece(new, mapping) if mapping is not None else new)
        base, *_ = fixture()
        D.add_polygon(base, [(50, 0), (80, 0), (80, 20), (50, 20)], name='B')
        base = S.loads(S.dumps(base))
        cases = {'kept': S.loads(S.dumps(base))}
        moved = S.loads(S.dumps(base)); D.move_piece(moved, 'B', shift=(20.0, -5.0)); cases['moved'] = moved
        turned = S.loads(S.dumps(base)); D.move_piece(turned, 'B', deg=90, shift=(10.0, 0.0)); cases['turned'] = turned
        edited = S.loads(S.dumps(base)); D.piece(edited, 'B')['edges'][0]['pts'][0][0] -= 5; cases['edited'] = edited
        legacy = copy.deepcopy(base)
        for e in D.piece(legacy, 'B')['edges']:
            e['pts'] = (np.asarray(e['pts']) + [3.5, -2.0]).tolist()
        cases['legacy'] = legacy
        for name, new in cases.items():
            for piece in ('A', 'B'):
                old_pc, new_pc = D.piece(base, piece), D.piece(new, piece)
                for _ in range(2):                      # the second time from what is remembered
                    want, got = by_steps(old_pc, new_pc), mf.unchanged(old_pc, new_pc)
                    for w, g in zip(want, got):
                        if w is None or g is None:
                            self.assertIs(w, g, (name, piece))
                        elif isinstance(w, tuple):
                            for a, b in zip(w, g):
                                np.testing.assert_allclose(a, b, atol=0, err_msg=f'{name} {piece}')
                        else:
                            np.testing.assert_allclose(w, g, atol=0, err_msg=f'{name} {piece}')

    def test_cut_ownership_uses_the_nearest_published_region_after_reopen(self):
        from importlib import import_module
        mf = import_module(PACKAGE + '.core.material_frame')
        original, *_ = fixture()
        def split(spec, parent, child):
            candidate = copy.deepcopy(spec)
            candidate['pieces'].append(dict(copy.deepcopy(D.piece(candidate, parent)), name=child))
            mf.begin_edit(spec, candidate, [parent, child], {child: parent})
            return S.loads(S.dumps(candidate))
        first = split(original, 'A', 'B')
        second = split(first, 'B', 'C')
        self.assertEqual(mf.split_sources(second, {'A': None}), {'B': 'A', 'C': 'A'})
        regions = {p['name']: mf.region_id(p['name'], p[mf.KEY]) for p in first['pieces']}
        self.assertEqual(mf.split_sources(second, regions), {'C': 'B'})
        # The remainder named A no longer covers its first child. A normal new piece gets its own placement preview.
        self.assertEqual(mf.split_sources(second, {'A': regions['A']}), {})
        second['pieces'].append(dict(copy.deepcopy(D.piece(second, 'C')), name='Copy'))
        self.assertNotIn('Copy', mf.split_sources(second, {'A': None}))

    def test_references_read_blocks_and_ragged_lists_as_point_by_point(self):
        # a plain list of points is read as one block (2026-12-22); a ragged one (an internal line's ctrl mixes None
        # and handle pairs, core/iline.py) still point by point, and the move found is the same either way
        mf = __import__(PACKAGE + '.core.material_frame', fromlist=['material_frame'])
        old = {'name': 'A', 'edges': [{'id': 'E1', 'pts': [[0.0, 0.0], [30.0, 0.0], [30.0, 20.0]]}],
               'internals': [{'id': 'L1', 'pts': [[5.0, 5.0], [10.0, 8.0], [15.0, 5.0]],
                              'ctrl': [None, [[6.0, 7.0], [9.0, 9.0]]]}]}
        new = copy.deepcopy(old)
        for item in new['edges'] + new['internals']:
            item['pts'] = [[x + 3.0, y - 2.0] for x, y in item['pts']]
        new['internals'][0]['ctrl'][1] = [[x + 3.0, y - 2.0] for x, y in new['internals'][0]['ctrl'][1]]
        np.testing.assert_array_equal(mf.legacy_translation(old, new), [3.0, -2.0])
        new['internals'][0]['ctrl'][1][0][0] += 0.5                    # one handle moved: not a whole-piece move
        self.assertIsNone(mf.legacy_translation(old, new))

    def test_kept_answers_belong_to_their_thread(self):
        # the carry worked out ahead runs in a thread beside the press's carry: neither may leave the other's
        # remembered answers on after it ends
        import threading
        mf = __import__(PACKAGE + '.core.material_frame', fromlist=['material_frame'])
        inside, outside = threading.Event(), threading.Event()
        def other():
            with mf.kept_answers():
                inside.set(); outside.wait(5)
        t = threading.Thread(target=other); t.start(); inside.wait(5)
        with mf.kept_answers():
            pass
        outside.set(); t.join(5)
        self.assertIsNone(mf._kept())
        with mf.kept_answers():
            self.assertEqual(mf._kept(), {})
        self.assertIsNone(mf._kept())

    def test_legacy_translation_is_proven_by_all_material_references(self):
        s, p, idx, x, tris = fixture()
        n = copy.deepcopy(s)
        # An old saved document has no persistent frame. Different mesh count/order is intentional.
        for e in n['pieces'][0]['edges']:
            e['pts'] = (np.asarray(e['pts']) + [196.8198, -50]).tolist()
        n['placement']['A']['anchor'] = [211.8198, -40]
        q = dict(p, V0=np.vstack([p['V0'][:4], [7.5, 5], p['V0'][4:]]) + [196.8198, -50])
        nt = [np.array([[0, 1, 5], [1, 2, 5], [2, 3, 5], [3, 0, 5]])]
        result, _ = TR.carry(s, n, p, idx, x, q, nt)
        np.testing.assert_allclose(result['A'][[0, 1, 2, 3, 5]], x, atol=1e-6)

    def test_a_carry_leaves_the_callers_specs_as_they_were(self):
        # normalized_target shares the caller's lines (no deep copy, 2026-12-22): nothing in a carry may write them
        s, p, idx, x, tris = fixture()
        D.add_polygon(s, [(50, 0), (80, 0), (80, 20), (50, 20)], name='B')
        s = json.loads(json.dumps(s))
        n = copy.deepcopy(s)
        D.move_piece(n, 'B', shift=(20.0, 0.0))
        e = D.piece(n, 'A')['edges'][0]
        e['pts'] = [e['pts'][0], [15.0, -3.0], e['pts'][-1]]          # a shape edit on A, a move of B
        n = json.loads(json.dumps(n))
        before = (json.dumps(s, sort_keys=True), json.dumps(n, sort_keys=True))
        v = np.vstack([p['V0'], [[50, 0], [80, 0], [80, 20], [50, 20], [65, 10]]])
        t = np.vstack([tris[0], tris[0] + 5])
        p2 = {'names': np.array(['A', 'B']), 'V0': p['V0'], 'V1': v[5:], 'nb': np.array([4, 4])}
        idx2 = {'flat': v, 'F': t, 'fp': np.r_[np.zeros(4, int), np.ones(4, int)], 'offs': np.array([0, 5])}
        x2 = np.c_[v, np.full(len(v), 100.0)]
        q = dict(p2, V1=v[5:] + [20.0, 0.0])
        out, rep = TR.carry(s, n, p2, idx2, x2, q, [tris[0], tris[0]])
        self.assertEqual(sorted(out), ['A', 'B'])
        self.assertEqual((json.dumps(s, sort_keys=True), json.dumps(n, sort_keys=True)), before)

    def test_global_move_persists_across_save_and_remesh(self):
        s, p, idx, x, tris = fixture()
        n = copy.deepcopy(s)
        D.move_piece(n, 'A', shift=(240, -70))
        n = json.loads(json.dumps(n))
        q = dict(p, V0=p['V0'] + [240, -70])
        result, _ = TR.carry(s, n, p, idx, x, q, tris)
        np.testing.assert_allclose(result['A'], x, atol=1e-6)

    def test_rotation_keeps_shape_across_adoption_and_resume(self):
        s, p, idx, x, tris = fixture()
        n = copy.deepcopy(s)
        D.move_piece(n, 'A', deg=90, shift=(200, -80))
        r = np.array([[0., -1.], [1., 0.]])
        v = (p['V0'] - [15, 10]) @ r.T + [215, -70]
        q = dict(p, V0=v)
        y, _ = TR.carry(s, n, p, idx, x, q, tris)
        expected = x.copy()
        np.testing.assert_allclose(y['A'], expected, atol=1e-6)
        # A result adopted at this generation must not apply that rotation on the next resume.
        new_idx = dict(idx, flat=v)
        z, _ = TR.carry(n, json.loads(json.dumps(n)), q, new_idx, y['A'], q, tris)
        np.testing.assert_allclose(z['A'], expected, atol=1e-6)

    def test_local_edit_is_not_classified_as_layout_translation(self):
        s, p, idx, x, tris = fixture()
        n = copy.deepcopy(s)
        n['pieces'][0]['edges'][0]['pts'][0][0] -= 5
        from importlib import import_module
        mc = import_module(PACKAGE + '.core.material_frame')
        self.assertIsNone(mc.legacy_translation(s['pieces'][0], n['pieces'][0]))

    def test_legacy_spin_accumulates_only_new_rotation(self):
        s, *_ = fixture()
        s['placement']['A']['spin'] = 25
        D.move_piece(s, 'A', deg=90)
        self.assertEqual(s['placement']['A']['spin'], 115)

    def test_organization_survives_a_geometry_edit_and_reload(self):
        s, p, idx, x, tris = fixture()
        edit = copy.deepcopy(s)
        D.scale_piece(edit, 'A', 1.2, 1.0)
        stretched = (p['V0'] - [15, 10]) * [1.2, 1.0] + [15, 10]
        expected, _ = TR.carry(s, edit, p, idx, x, dict(p, V0=stretched), tris)
        n = copy.deepcopy(s)
        D.move_piece(n, 'A', shift=(200, -60))
        D.scale_piece(n, 'A', 1.2, 1.0)
        D.move_piece(n, 'A', shift=(-80, 40))
        n = json.loads(json.dumps(n))
        actual, _ = TR.carry(s, n, p, idx, x, dict(p, V0=stretched + [120, -20]), tris)
        np.testing.assert_allclose(actual['A'], expected['A'], atol=1e-5)

    def test_shared_material_points_reject_a_corrupted_mapper(self):
        from unittest.mock import patch
        s, p, idx, x, tris = fixture()
        n = copy.deepcopy(s)
        D.move_piece(n, 'A', shift=(200, 0))
        q = dict(p, V0=np.vstack([p['V0'][:4], [7.5, 5], p['V0'][4:]]) + [200, 0])
        nt = [np.array([[0, 1, 5], [1, 2, 5], [2, 3, 5], [3, 0, 5]])]
        real = TR.bind
        with patch.object(TR, 'bind', side_effect=lambda *args: real(*args) + [20, 0, 0]):
            with self.assertRaisesRegex(ValueError, 'internal check stopped the 3D update'):
                TR.carry(s, n, p, idx, x, q, nt)

    def test_a_piece_carried_along_whole_passes_and_a_bent_one_does_not(self):
        # a cuff carried along with the hem let down (followers) moves whole: the check fits it first, as it
        # stopped every cuffed hem let down (20 mm off, DECISIONS cloth-sim-carry-followers-always-2026-12-22)
        MF = __import__(PACKAGE + '.core.material_frame', fromlist=['material_frame'])
        v = np.array([[0, 0], [30, 0], [30, 20], [0, 20], [15, 10]], float)
        x = np.c_[v, [100, 100, 100, 100, 105]]
        c, s_ = np.cos(0.4), np.sin(0.4)
        R = np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1]])
        moved = x @ R.T + [0, -100, 20]
        self.assertGreater(MF.landmarks(v, x, v, moved)['max_mm'], 50)
        self.assertLess(MF.landmarks(v, x, v, moved, rigid=True)['max_mm'], 1e-6)
        bent = moved.copy()
        bent[4, 2] += 3.0
        self.assertGreater(MF.landmarks(v, x, v, bent, rigid=True)['max_mm'], 1.0)
        # too few shared points to fit a motion to: nothing compared, not a stop
        self.assertEqual(MF.landmarks(v[:2], x[:2], v[:2], moved[:2], rigid=True)['count'], 0)

    def test_rotated_twins_record_opposite_layout_directions(self):
        s, *_ = fixture()
        twin = D.mirror_copy(s, 'A')
        D.move_piece(s, 'A', deg=90)
        self.assertEqual(D.piece(s, 'A')['material_frame']['angle'], 90)
        self.assertEqual(D.piece(s, twin)['material_frame']['angle'], -90)
        self.assertNotEqual(D.piece(s, 'A')['material_frame']['id'], D.piece(s, twin)['material_frame']['id'])

    def test_hand_rotated_result_keeps_its_current_orientation(self):
        s, p, idx, x, tris = fixture()
        # A result manually rotated 90 degrees about world X. Its old placement
        # guide still has world-Z normal, while the cloth's normal is world -Y.
        hand = np.array([[1., 0., 0.], [0., 0., -1.], [0., 1., 0.]])
        x = x @ hand.T
        n = copy.deepcopy(s); D.move_piece(n, 'A', deg=90)
        r = np.array([[0., -1.], [1., 0.]])
        v = (p['V0'] - [15, 10]) @ r.T + [15, 10]
        # Nonplanar center in this fixture defines a tilted local tangent; use a
        # truly planar result for an independently known right-handed rotation.
        x = np.c_[p['V0'], np.full(5, 100.)] @ hand.T
        from importlib import import_module
        mf = import_module(PACKAGE + '.core.material_frame')
        y, _ = TR.carry(s, n, p, idx, x, dict(p, V0=v), tris)
        expected = x
        np.testing.assert_allclose(y['A'], expected, atol=1e-6)

    def test_asymmetric_twins_keep_their_own_mesh_under_mirror_conjugate_rotation(self):
        from importlib import import_module
        mf=import_module(PACKAGE+'.core.material_frame')
        s,p,idx,x,tris=fixture()
        twin=D.mirror_copy(s,'A')
        cb=D.piece_center(D.piece(s,twin))
        s['placement'][twin]={'guide':'flat','anchor':cb.tolist(),
                             'flat':{'o':[180,20,90],'R':np.eye(3).tolist()}}
        vb=np.array([[-15,-10],[15,-10],[15,10],[-15,10],[0,0],[7.5,-7]])+cb
        tb=np.array([[0,1,5],[1,4,5],[4,0,5],[1,2,4],[2,3,4],[3,0,4]])
        xb=np.c_[vb-cb+[180,20],[90,91,92,89,97,94]]
        self.assertTrue(np.isfinite(xb).all())
        self.assertTrue((np.abs(TR.signed_areas(vb,tb))>1e-6).all())
        p={'names':np.array(['A',twin]),'V0':p['V0'],'V1':vb,'nb':np.array([4,4])}
        idx={'flat':np.vstack([p['V0'],vb]),'F':np.vstack([tris[0],tb+5]),
             'fp':np.r_[np.zeros(4,int),np.ones(6,int)],'offs':np.array([0,5])}
        old=np.vstack([x,xb]); n=copy.deepcopy(s)
        maps=D.move_piece(n,'A',deg=37)
        q=dict(p)
        for i,name in enumerate(['A',twin]):
            r,t=maps[name]; q[f'V{i}']=p[f'V{i}']@r.T+t
        actual,_=TR.carry(s,n,p,idx,old,q,[tris[0],tb])
        a=np.radians(37); r=np.array([[np.cos(a),-np.sin(a),0],[np.sin(a),np.cos(a),0],[0,0,1]])
        h=np.diag([-1.,1.,1.])
        for name,points,center,turn in [('A',x,x[4],r),(twin,xb,xb[4],h@r@h)]:
            expected=points
            np.testing.assert_allclose(actual[name],expected,atol=1e-6)


if __name__ == '__main__':
    unittest.main()
