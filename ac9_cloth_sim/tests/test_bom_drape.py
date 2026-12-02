# SPDX-License-Identifier: GPL-3.0-or-later
"""A BOM whose line numbers two pieces share (a project put together from several files) cannot tell which piece a
seam sews; the garment's 3D drape can (core/bom_drape.py). Synthetic: pieces A and C carry the same shape number and
line numbers, a seam sews line 2 to B's line 8; on the drape B lies against A, not C. Piece D is not in the FBX.

Run: python tests/test_bom_drape.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ac9_cloth_sim.core import bom_drape as BD, bom_to_spec as B2S, spec as S   # noqa: E402

# name, instance GID, first line GID, width, height, layout x
PIECES = [('A', 0, 1, 100, 200, 0), ('B', 1, 5, 100, 200, 300), ('C', 0, 1, 120, 200, 600), ('D', 2, 9, 80, 80, 900)]


def _pattern(name, inst, l0, w, h, x):
    pts = [(0, 0), (w, 0), (w, h), (0, h)]
    P = ''.join(f'<Point X="{px}" Y="{py}"/>' for px, py in pts)
    L = ''.join(f'<Line GID="{l0 + k}" PatternGID="{inst}" Type="0"><PointIndex Index="{k}"/>'
                f'<PointIndex Index="{(k + 1) % 4}"/></Line>' for k in range(4))
    return (f'<Pattern><Instance GID="{inst}" PatternName="{name}" R0="1" R1="0" R2="0" R3="1" X="{x}" Y="0">'
            f'<Arrangement Name="Arrangement Point"/></Instance><BoundaryShape><PointList>{P}</PointList>{L}'
            f'</BoundaryShape></Pattern>')


def _seam(gid, a, b):
    def side(ref, line, rev):
        return (f'<SeamLine Reverse="{rev}" RefPatternGID="{ref}"><SeamStartPoint RefLineGID="{line}" Ratio="0"/>'
                f'<SeamEndPoint RefLineGID="{line}" Ratio="1"/></SeamLine>')
    return (f'<SeamLinePairGroup><SeamLinePair GID="{gid}" FoldAngle="0">{side(*a, "false")}{side(*b, "true")}'
            f'</SeamLinePair></SeamLinePairGroup>')


def write_bom(folder):
    xml = ('<?xml version="1.0" encoding="UTF-8"?><Pacx Version="3">'
           + ''.join(_pattern(*p) for p in PIECES)
           + _seam(100, (0, 2), (1, 8))            # line 2 of shape 0: A or C (same numbers), to B's left edge
           + _seam(101, (2, 9), (2, 11))           # D to itself, not in the FBX
           + _seam(102, (2, 10), (2, 12))          # a second one after it: the BOM's rules twice in a row (a crash, 11-30)
           + '</Pacx>')
    path = os.path.join(folder, 'synthetic.xml')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(xml)
    return path


def grid(w, h, n=4):
    xs, ys = np.linspace(0, w, n + 1), np.linspace(0, h, n + 1)
    V = np.array([(x, y) for y in ys for x in xs])
    T = []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            T += [(a, a + 1, a + n + 2), (a, a + n + 2, a + n + 1)]
    return V, np.array(T)


def drape_mesh(scale=1000.0, shift=(-50.0, 20.0), b_lift=0.0, uv_at=None):
    """A, B, C as one mesh: UV = (layout - shift) / scale; 3D (m): A at x 0..100 mm, B right against it (its left
    edge on A's right edge), C 1 m away. uv_at {name: (x, y) mm}: that piece's UV corner instead (a packed UV)."""
    co, tri, uv = [], [], []
    place3d = {'A': (0, 0, 0), 'B': (100, 0, b_lift), 'C': (0, 0, 1000)}   # b_lift mm: B off A (a pocket)
    for name, inst, l0, w, h, x in PIECES:
        if name not in place3d:
            continue
        V, T = grid(w, h)
        off = len(co)
        dx, dy, dz = place3d[name]
        co += [((vx + dx) / 1000, (vy + dy) / 1000, dz / 1000) for vx, vy in V]
        for t in T:
            tri.append([off + k for k in t])
            ox, oy = (uv_at or {}).get(name, (x - shift[0], -shift[1]))
            uv.append([((V[k][0] + ox) / scale, (V[k][1] + oy) / scale) for k in t])
    return {'co': np.array(co, float), 'tri': np.array(tri), 'uv': np.array(uv, float)}


class BomDrape(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.xml = write_bom(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_partner_from_the_drape(self):
        fresh, _ = B2S.convert(self.xml)
        drape, rep = BD.resolve(fresh, [drape_mesh()], 'drape.fbx')
        self.assertIsNotNone(drape, rep)
        self.assertEqual(drape['on'], [0, 1, 2])                    # D is not in the FBX
        self.assertEqual(drape['pairs']['100'], [[0, 1]])           # A to B, not C
        self.assertNotIn('101', drape['pairs'])                     # D's seam: no answer, not "not found"
        self.assertAlmostEqual(drape['mm_per_uv'], 1000.0, places=1)
        spec, _ = B2S.convert(self.xml, drape=drape)
        B2S.rebuild_seams(spec, None, self.xml)
        sm = [s for s in spec['seams'] if s['bom']['gid'] == 100]
        self.assertEqual([(s['a']['piece'], s['b']['piece']) for s in sm], [('A', 'B')])
        self.assertEqual(sm[0]['check'], '')
        self.assertTrue(sm[0]['enabled'])
        g = {p['name']: p['garment'] for p in spec['pieces']}
        self.assertEqual(g['A'], g['B'])
        self.assertNotEqual(g['A'], g['C'])
        self.assertEqual(S.check(spec), [])

    def test_apply_to_an_imported_garment_says_what_it_regrouped(self):
        spec, _ = B2S.convert(self.xml)
        for pc in spec['pieces']:                                    # a person's group: A with C (wrong)
            if pc['name'] in ('A', 'C'):
                pc['garment'] = 'G9'
        spec['garments'].append({'id': 'G9', 'name': 'mine', 'source': 'user', 'check': ''})
        B2S.rebuild_seams(spec, None, self.xml)
        fresh, _ = B2S.convert(self.xml)
        drape, _ = BD.resolve(fresh, [drape_mesh()], 'drape.fbx')
        out, rep = B2S.apply_drape(spec, drape)
        self.assertTrue(any('G9' in r and 'mine' in r for r in rep), rep)
        g = {p['name']: p['garment'] for p in out['pieces']}
        self.assertEqual(g['A'], g['B'])
        self.assertEqual([(s['a']['piece'], s['b']['piece']) for s in out['seams'] if s['bom']['gid'] == 100],
                         [('A', 'B')])
        self.assertNotIn('drape', spec['source'])                    # the input is not changed
        same, rep2 = B2S.apply_drape(out, drape)                     # nothing hand-made left: no line
        self.assertFalse(any('regrouped' in r for r in rep2), rep2)

    def test_without_the_drape_the_bom_is_unsure(self):
        spec, _ = B2S.convert(self.xml)
        B2S.rebuild_seams(spec, None, self.xml)
        sm = [s for s in spec['seams'] if s['bom']['gid'] == 100]
        self.assertTrue(sm and all(s['check'] for s in sm))          # flagged: the line is shared

    def test_a_packed_uv_is_found_piece_by_piece(self):
        # the UV packed into a square: one scale, every piece somewhere else than on the layout (2026-11-30)
        fresh, _ = B2S.convert(self.xml)
        m = drape_mesh(scale=1500.0, uv_at={'A': (400.0, 700.0), 'B': (30.0, 10.0), 'C': (900.0, 250.0)})
        drape, rep = BD.resolve(fresh, [m], 'packed.fbx')
        self.assertIsNotNone(drape, rep)
        self.assertEqual(drape['on'], [0, 1, 2])
        self.assertEqual(drape['pairs']['100'], [[0, 1]])           # A to B, not C
        self.assertAlmostEqual(drape['mm_per_uv'], 1500.0, places=1)

    def test_every_piece_at_its_own_origin(self):
        # UV in mm, every piece at (0, 0): they lie on top of each other on the UV
        fresh, _ = B2S.convert(self.xml)
        m = drape_mesh(scale=1.0, uv_at={'A': (0.0, 0.0), 'B': (0.0, 0.0), 'C': (0.0, 0.0)})
        drape, rep = BD.resolve(fresh, [m], 'origin.fbx')
        self.assertIsNotNone(drape, rep)
        self.assertEqual(drape['pairs']['100'], [[0, 1]])

    def test_an_fbx_of_another_pattern(self):
        fresh, _ = B2S.convert(self.xml)
        m = drape_mesh()
        m['uv'] = m['uv'] * np.array([1.0, 3.0])                     # the boxes no longer fit any piece
        drape, rep = BD.resolve(fresh, [m], 'other.fbx')
        self.assertIsNone(drape)
        self.assertIn('does not hold this pattern', rep[0])


    def test_a_seam_a_few_mm_apart_comes_in_off_and_flagged(self):
        # a pocket sits a few mm off the body it is sewn to on the drape: not dropped without a word (2026-11-29)
        from ac9_cloth_sim.core import seam_checks as SC
        fresh, _ = B2S.convert(self.xml)
        drape, rep = BD.resolve(fresh, [drape_mesh(b_lift=4.0)], 'drape.fbx')
        self.assertEqual(drape['pairs']['100'], [])
        self.assertEqual(drape['near']['100'][0], [0, 1])                 # A to B, still not C
        self.assertAlmostEqual(drape['near']['100'][1], 4.0, delta=0.2)
        spec, _ = B2S.convert(self.xml, drape=drape)
        B2S.rebuild_seams(spec, None, self.xml)
        sm = [s for s in spec['seams'] if s['bom']['gid'] == 100]
        self.assertEqual([(s['a']['piece'], s['b']['piece']) for s in sm], [('A', 'B')])
        self.assertFalse(sm[0]['enabled'])
        self.assertEqual(SC.kind(sm[0]['check']), 'drape_gap')
        self.assertEqual(S.check(spec), [])

    def test_an_fbx_where_no_seam_meets_is_not_this_pattern(self):
        # pieces found on the UV but none of the seams met: it decides nothing (2 of 14 pieces of a packed UV were
        # taken as the drape and dropped seams, 2026-11-30)
        fresh, _ = B2S.convert(self.xml)
        drape, rep = BD.resolve(fresh, [drape_mesh(b_lift=30.0)], 'drape.fbx')
        self.assertIsNone(drape)
        self.assertIn('no seam met', rep[0])

    def test_a_seam_far_apart_is_counted_not_silent(self):
        fresh, _ = B2S.convert(self.xml)
        drape, _ = BD.resolve(fresh, [drape_mesh(b_lift=4.0)], 'drape.fbx')
        drape['near'] = {}                                           # as if it lay 30 mm off, others meeting
        spec, _ = B2S.convert(self.xml, drape=drape)
        _, rep = B2S.seams_from_bom(spec, self.xml)
        self.assertTrue(any('apart on the 3D drape' in r for r in rep), rep)


class NearJoinsGarments(unittest.TestCase):
    """A near pair joins a lone piece (a pocket) to its garment, never two garments (layered shirt and jacket)."""
    def _bom(self, n):
        return {'pieces': [{'T': [10.0 * i, 0.0], 'boundary': {'points': [[i, 0.0], [i, 1.0], [i + 1.0, 0.0]]}}
                           for i in range(n)], 'seams': []}

    def test_a_lone_pocket_joins_its_garment(self):
        drape = {'pairs': {'1': [[0, 1]]}, 'near': {'2': [[2, 0], 4.0]}, 'on': [0, 1, 2]}
        g = [sorted(c) for c, _ in B2S.garments_from_bom(self._bom(3), drape)]
        self.assertEqual(g, [[0, 1, 2]])

    def test_two_garments_a_few_mm_apart_stay_two(self):
        # shirt 0-1, jacket 2-3; the jacket lies 4 mm over the shirt and a shared line number pairs 1 with 2
        drape = {'pairs': {'1': [[0, 1]], '2': [[2, 3]]}, 'near': {'3': [[1, 2], 4.0]}, 'on': [0, 1, 2, 3]}
        g = [sorted(c) for c, _ in B2S.garments_from_bom(self._bom(4), drape)]
        self.assertEqual(g, [[0, 1], [2, 3]])

    def test_a_pocket_does_not_bridge_two_garments(self):
        # the pocket 4 is near both: it joins the nearer one, and the two garments stay apart
        drape = {'pairs': {'1': [[0, 1]], '2': [[2, 3]]}, 'near': {'5': [[4, 3], 6.0], '6': [[4, 0], 3.0]},
                 'on': [0, 1, 2, 3, 4]}
        g = [sorted(c) for c, _ in B2S.garments_from_bom(self._bom(5), drape)]
        self.assertEqual(g, [[0, 1, 4], [2, 3]])


class SeamChecks(unittest.TestCase):
    def test_stored_text_reads_back_old_and_new(self):
        from ac9_cloth_sim.core import seam_checks as SC
        old = 'lengths differ x1.46: switched off, check it'         # saved before 2026-11-29
        self.assertEqual(SC.make('lengths', 1.4567), old)
        self.assertEqual(SC.kind(old), 'lengths')
        self.assertIn('1.46', SC.describe(old)[0])
        self.assertEqual(SC.kind(SC.make('drape_gap', 4.04)), 'drape_gap')
        self.assertEqual(SC.kind('a note a person wrote'), '')
        self.assertEqual(SC.describe('a note a person wrote'), ['a note a person wrote'])
        self.assertEqual(set(SC.AUTO_OFF), {'lengths', 'drape_gap'})

if __name__ == '__main__':
    unittest.main()
