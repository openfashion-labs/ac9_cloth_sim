# SPDX-License-Identifier: GPL-3.0-or-later
"""blender -b --factory-startup --python tests/test_carry_added_cloth.py -- <package parent> [<result.json>]

Cloth added past the last result's outline (a hem let down, a sleeve lengthened) must not go through itself the moment
it is carried (core/transfer.lay_added).

The case behind it: a flared skirt's hem let down 153 mm. The carry laid the added cloth on the plane of the nearest
triangle of the last result carried on; the hem hung in waves, so neighbouring triangles' planes fanned out and met,
and the cloth went through itself over 400 times before the first frame. The run never undid it. The added cloth is
now laid straight on from the old hem along one direction averaged over the cloth around it.

Synthetic numbers: a panel hung in folds that deepen towards the hem, its hem let down 144 mm. The plane carried on
crosses itself (so the test can fail); the straight lay does not, keeps the cloth's length, and leaves the cloth that
was there where it was."""
import json
import sys
import unittest

args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, args[0])
import numpy as np
import ac9_cloth_sim  # noqa: F401
from ac9_cloth_sim.core import transfer as TR

W, H, STEP, LET = 300.0, 200.0, 12.0, 144.0


def grid(y0, y1, x0=0.0, x1=W):
    xs = np.arange(x0, x1 + 1e-9, STEP)
    ys = np.arange(y0, y1 + 1e-9, STEP)
    V = np.array([[x, y] for y in ys for x in xs])
    nx = len(xs)
    T = []
    for j in range(len(ys) - 1):
        for i in range(nx - 1):
            a, b, c, d = j * nx + i, j * nx + i + 1, (j + 1) * nx + i, (j + 1) * nx + i + 1
            T += [[a, b, d], [a, d, c]]
    return V, np.array(T)


def hung(V):
    """The panel hanging (mm): y up the panel, folds along x that deepen to the hem at y = 0 and swing their lower
    ends a little sideways, each fold the other way (the hung panel does not cross itself)."""
    x, y = V[:, 0], V[:, 1]
    u = 1.0 - y / H
    ph = 2 * np.pi * x / 75.0
    return np.c_[x + 10.0 * u ** 2 * np.sin(ph), 20.0 * (0.2 + u) * np.cos(ph), y]


def crossings(X, T):
    """Edge-through-triangle pairs (no shared vertex)."""
    E = np.unique(np.sort(np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1), axis=0)
    A, B, C = X[T[:, 0]], X[T[:, 1]], X[T[:, 2]]
    n = np.cross(B - A, C - A)
    cnt = 0
    for k0 in range(0, len(E), 128):
        e = E[k0:k0 + 128]
        p, q = X[e[:, 0]][:, None], X[e[:, 1]][:, None]
        dp, dq = ((p - A[None]) * n[None]).sum(-1), ((q - A[None]) * n[None]).sum(-1)
        den = np.where(dp - dq == 0, 1e-30, dp - dq)
        x = p + (dp / den)[..., None] * (q - p)
        c1 = (np.cross(B - A, x - A) * n).sum(-1)
        c2 = (np.cross(C - B, x - B) * n).sum(-1)
        c3 = (np.cross(A - C, x - C) * n).sum(-1)
        share = (e[:, None, :, None] == T[None, :, None, :]).any((2, 3))
        cnt += int(((dp * dq < 0) & (c1 > 0) & (c2 > 0) & (c3 > 0) & ~share).sum())
    return cnt


def ring_first(V, T):
    """The mesh of a rectangle with its outline first and in order, as pattern_build numbers it, and how many."""
    lo, hi = V.min(0), V.max(0)
    on = (np.isclose(V, lo) | np.isclose(V, hi)).any(1)
    b = np.nonzero(on)[0]
    c = V[b] - (lo + hi) / 2
    b = b[np.argsort(np.arctan2(c[:, 1], c[:, 0]))]
    order = np.r_[b, np.nonzero(~on)[0]]
    back = np.empty(len(V), int)
    back[order] = np.arange(len(V))
    return V[order], back[T], len(b)


class CarryAddedCloth(unittest.TestCase):
    def setUp(self):
        self.Vo, self.To = grid(0.0, H)
        self.Xo = hung(self.Vo)
        self.Vn, self.Tn = grid(-LET, H)

    def test_plane_carried_on_crosses(self):
        X = TR.bind(self.Vn, self.Vo, self.To, self.Xo)
        self.assertGreater(crossings(X, self.Tn), 0)

    def test_hung_panel_is_clean(self):
        self.assertEqual(crossings(self.Xo, self.To), 0)

    def test_straight_lay_does_not_cross(self):
        (n, X, added), = TR.lay_added([('panel', self.Vn, self.Vo, self.To, self.Xo)])
        self.assertEqual(crossings(X, self.Tn), 0)
        # the cloth that was there stays where it hung
        inside = self.Vn[:, 1] >= 0
        self.assertLess(float(np.abs(X[inside] - TR.bind(self.Vn[inside], self.Vo, self.To, self.Xo)).max()), 1e-6)
        # the added cloth keeps its length down the panel: the hem 144 mm below the old hem's points
        bottom = np.isclose(self.Vn[:, 1], -LET)
        top = np.isclose(self.Vn[:, 1], 0.0)
        drop = np.linalg.norm(X[bottom] - X[top], axis=1)
        self.assertLess(float(np.abs(drop - LET).max()), 0.05 * LET)
        self.assertGreater(int((added[0] > 0).sum()), 0)

    def test_a_bent_hem_is_laid_straight_below_itself(self):
        # half the hem slants to the direction the cloth is laid: each added point hangs from the hem straight above it.
        # From the outline's nearest point it went to one side along a straight line, off the folds (a dress let down
        # 150 mm put a fold of its front through its back beside the side seam: 99 crossings after 300 frames)
        def bent(V):
            return np.c_[V[:, 0], V[:, 1] + 0.5 * np.maximum(V[:, 0] - W / 2, 0) * np.clip(1 - V[:, 1] / H, 0, 1)]
        Vo, Vn = bent(self.Vo), bent(self.Vn)
        (n, X, added), = TR.lay_added([('panel', Vn, Vo, self.To, self.Xo)])
        hem = np.isclose(self.Vn[:, 1], 0.0)
        bottom = np.isclose(self.Vn[:, 1], -LET)
        inner = (self.Vn[bottom, 0] > 72) & (self.Vn[bottom, 0] < W - 72)   # off the ends, where no hem is above
        # seen along the direction laid, the new hem lies on the old one
        D = TR._field_at(TR.added_field([('panel', Vn, Vo, self.To, self.Xo)]), 'panel', X[hem])[0].mean(0)
        D /= np.linalg.norm(D)
        e1 = np.cross(D, [0.0, 1.0, 0.0]); e1 /= np.linalg.norm(e1)
        P = np.stack([e1, np.cross(D, e1)], 1)
        line, q = X[hem] @ P, (X[bottom] @ P)[inner]
        A, S = line[:-1], np.diff(line, axis=0)
        u = np.clip(((q[:, None] - A[None]) * S[None]).sum(-1) / (S * S).sum(1)[None], 0, 1)
        off = np.linalg.norm(A[None] + u[..., None] * S[None] - q[:, None], axis=-1).min(1)
        self.assertLess(float(off.max()), 6.0)                  # 3.1 mm; from the nearest point 33.0
        self.assertEqual(crossings(X, self.Tn), 0)

    def test_the_hem_hangs_from_the_hem_not_from_a_sleeve_above(self):
        # a body with sleeves cut in one: straight back from just past the hem's corner is the sleeve's underside.
        # Hung from there, a hem point went 71 mm from its neighbour 17 mm away in the layout
        def mesh(y0, y1, inside):
            V, T = grid(y0, y1, -204.0, 504.0)
            T = T[[inside(*c) for c in V[T].mean(1)]]
            keep = np.unique(T)
            idx = np.full(len(V), -1); idx[keep] = np.arange(len(keep))
            return V[keep], idx[T]

        def tee(x, y):
            return y > 288 or (0 < x < 300)
        Vo, To = mesh(0.0, 408.0, tee)
        Vn, Tn = mesh(-LET, 408.0, tee)
        r, th = 300 / np.pi, np.clip(Vo[:, 0], 0, 300) * np.pi / 300
        out = r + 70.0 * (1 - np.clip(Vo[:, 1], 0, 288) / 288) ** 2          # wider towards the hem
        Xo = np.c_[150 - out * np.cos(th) + np.minimum(Vo[:, 0], 0) + np.maximum(Vo[:, 0] - 300, 0),
                   out * np.sin(th), Vo[:, 1]]
        (n, X, added), = TR.lay_added([('tee', Vn, Vo, To, Xo)])
        E = np.vstack([Tn[:, [0, 1]], Tn[:, [1, 2]], Tn[:, [2, 0]]])
        E = E[(Vn[E][:, :, 1] <= 0).all(1)]
        self.assertLess(float(np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1).max()), 35.0)

    def test_small_addition_keeps_the_plane(self):
        # a few millimetres added: within a mesh edge the plane carried on stays (a narrow strip widened 14 mm went
        # into the body laid straight)
        Vn, Tn = grid(-4.0, H)
        (n, X, added), = TR.lay_added([('panel', Vn, self.Vo, self.To, self.Xo)])
        self.assertLess(float(np.abs(X - TR.bind(Vn, self.Vo, self.To, self.Xo)).max()), 1e-6)

    def test_hem_sewn_to_a_follower_is_not_pulled_back(self):
        # a cuff (not laid here: fitted afterwards to the hem as laid) sewn along the new hem: the hem stays laid
        # straight, not pulled back onto the plane carried on (152 -> 182 crossings when it was)
        bottom = np.nonzero(np.isclose(self.Vn[:, 1], -LET))[0]
        pat = {'names': np.array(['panel', 'cuff']),
               'stitch': np.array([[0, v, 1, i] for i, v in enumerate(bottom)])}
        res = TR.lay_added([('panel', self.Vn, self.Vo, self.To, self.Xo)])
        X0 = res[0][1].copy()
        TR.close_added_seams(pat, res)
        self.assertEqual(float(np.abs(res[0][1] - X0).max()), 0.0)
        self.assertEqual(crossings(res[0][1], self.Tn), 0)

    def test_a_patch_sewn_on_a_line_inside_goes_with_the_cloth(self):
        # the leg's outline changed and the cloth under the line went 9 mm; the patch went nowhere, 9 mm off its line
        from ac9_cloth_sim.core import spec as S
        import copy

        def box(name, x0, y0, x1, y1, **k):
            c = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
            return dict(name=name, enabled=True, internals=[],
                        edges=[{'id': f'{name}{i}', 'pts': [c[i], c[(i + 1) % 4]]} for i in range(4)], **k)
        old = S.new_spec('patch')
        old['pieces'] = [box('leg', 0.0, 0.0, W, H), box('patch', 400.0, 48.0, 460.0, 96.0)]
        line = [[60.0, 48.0], [120.0, 48.0], [120.0, 96.0], [60.0, 96.0], [60.0, 48.0]]
        old['pieces'][0]['internals'] = [{'id': f'I{i}', 'kind': 'line', 'pts': [line[i], line[i + 1]]} for i in range(4)]
        old['seams'] = [{'id': f'S{i}', 'enabled': True,
                         'a': {'piece': 'patch', 'from': [f'patch{i}', 0.0], 'to': [f'patch{i}', 1.0], 'dir': 1},
                         'b': {'piece': 'leg', 'line': f'I{i}', 'from': 0.0, 'to': 1.0}} for i in range(4)]
        new = copy.deepcopy(old)
        new['pieces'][0] = dict(box('leg', 0.0, -LET, W, H), internals=old['pieces'][0]['internals'])
        self.assertEqual(TR.followers(old, new), [{'patch'}])
        self.assertEqual(TR.followers(old, copy.deepcopy(old)), [])          # the leg not edited: it stays
        Vp, Tp = grid(48.0, 96.0, 400.0, 460.0)
        Xp = np.c_[Vp[:, 0] - 340.0, np.full(len(Vp), -2.0), Vp[:, 1]]
        pat = {'names': np.array(['leg', 'patch'])}
        idx = {'flat': np.vstack([self.Vo, Vp]), 'F': np.vstack([self.To, Tp + len(self.Vo)]),
               'fp': np.r_[np.zeros(len(self.To), int), np.ones(len(Tp), int)], 'offs': np.array([0, len(self.Vo)])}
        X = np.vstack([np.c_[self.Vo[:, 0], np.zeros(len(self.Vo)), self.Vo[:, 1]], Xp])
        npat = {'names': pat['names'], 'V0': self.Vn, 'V1': Vp}
        cloth = np.c_[self.Vn[:, 0], np.zeros(len(self.Vn)), self.Vn[:, 1]] + [0.0, 3.0, 9.0]
        pos, rms = TR._follow(old, new, {'patch'}, {'patch'}, pat, idx, X, npat, None, {'leg': (self.Vn, self.Tn, cloth)})
        self.assertLess(float(np.abs(pos['patch'] - Xp - [0.0, 3.0, 9.0]).max()), 0.01)
        self.assertLess(rms, 0.01)
        # moved hardly at all it stays where it hung: a pocket shifted under 1 mm went through the front it touches
        keep, real, follow, go = TR.LINE_MOVED_MM, TR.outline_images, TR._follow, {}
        TR.outline_images = lambda old, new, name, Vb, *a, **k: Vb + [0.0, 9.0 if name == 'leg' else 0.0]
        (Vl, Tl, nl), (Vq, Tq, nq) = ring_first(self.Vn, self.Tn), ring_first(Vp, Tp)
        Xq = np.c_[Vq[:, 0] - 340.0, np.full(len(Vq), -2.0), Vq[:, 1]]
        npat = {'names': pat['names'], 'V0': Vl, 'V1': Vq, 'nb': np.array([nl, nq])}
        try:
            for TR.LINE_MOVED_MM in (0.0, 1e9):
                out, rep = TR._carry_material(old, new, pat, idx, X, npat, [Tl, Tq])
                go[TR.LINE_MOVED_MM] = float(np.abs(out['patch'] - Xq).max())
                self.assertEqual('patch' in rep['followed'], TR.LINE_MOVED_MM == 0.0)
            # the cloth under it bent too much for a whole move: it stays, and that is said
            TR.LINE_MOVED_MM = keep
            TR._follow = lambda *a: follow(*a) if a[-1] is None or len(a) < 10 else (None, 9.0)
            out, rep = TR._carry_material(old, new, pat, idx, X, npat, [Tl, Tq])
            self.assertIn('patch', rep['not_followed'])
            self.assertNotIn('patch', rep['followed'])
            self.assertLess(float(np.abs(out['patch'] - Xq).max()), 0.01)
        finally:
            TR.LINE_MOVED_MM, TR.outline_images, TR._follow = keep, real, follow
        self.assertGreater(go[0.0], keep)
        self.assertLess(go[1e9], 1e-6)

    def test_a_seam_line_far_sideways_does_not_fold_the_cloth(self):
        # the seams' straight line taken in over two mesh edges, 40 mm up and sideways, laid the cloth between over
        # itself, and the edit was refused (a jacket's hem let down 100 mm; the version before took it)
        from ac9_cloth_sim.core import spec as S
        import copy

        def leg(y0):
            c = [[0.0, y0], [W, y0], [W, H], [0.0, H]]
            sp = S.new_spec('leg')
            sp['pieces'] = [dict(name='leg', enabled=True, internals=[],
                                 edges=[{'id': f'E{i}', 'pts': [c[i], c[(i + 1) % 4]]} for i in range(4)])]
            return sp

        Vn, Tn, nb = ring_first(self.Vn, self.Tn)
        pat = {'names': np.array(['leg'])}
        idx = {'flat': self.Vo, 'F': self.To, 'fp': np.zeros(len(self.To), int), 'offs': np.array([0])}
        npat = {'names': pat['names'], 'V0': Vn, 'nb': np.array([nb])}
        real = TR.outline_images

        def far(old, new, name, Vb, skip=(), out_dir=None):
            psi = Vb.astype(float).copy()
            if out_dir is not None:
                psi += [-60.0, 40.0]
            return psi
        TR.outline_images = far
        try:
            Xs, rep = TR._carry(leg(0.0), leg(-LET), pat, idx, self.Xo, npat, [Tn], None, set())
        finally:
            TR.outline_images = real
        self.assertIn('seam_line_blend', rep['pieces']['leg'])               # 40 mm in 24 would fold: more slowly
        self.assertTrue(np.isfinite(Xs['leg']).all())

    def test_seam_through_added_cloth_closes(self):
        # two panels side by side, sewn along x = W / x = 0, both let down: the seam's added stitches meet
        Vb = self.Vo + [W, 0.0]
        Xb = hung(self.Vo) + [W, 0.0, 0.0]
        Vnb = self.Vn + [W, 0.0]
        a = np.nonzero(np.isclose(self.Vn[:, 0], W))[0]
        b = np.nonzero(np.isclose(self.Vn[:, 0], 0.0))[0]
        a, b = a[np.argsort(self.Vn[a, 1])], b[np.argsort(self.Vn[b, 1])]
        pat = {'names': np.array(['l', 'r']), 'stitch': np.array([[0, i, 1, j] for i, j in zip(a, b)])}
        res = TR.lay_added([('l', self.Vn, self.Vo, self.To, self.Xo), ('r', Vnb, Vb, self.To, Xb)],
                           links={('l', 'r')})
        old = np.linalg.norm(TR.bind(self.Vn, self.Vo, self.To, self.Xo)[a] - TR.bind(Vnb, Vb, self.To, Xb)[b], axis=1)
        TR.close_added_seams(pat, res)
        gap = np.linalg.norm(res[0][1][a] - res[1][1][b], axis=1)
        laid = (res[0][2][0][a] > 0) | (res[1][2][0][b] > 0)
        self.assertTrue(laid.any())
        self.assertLess(float(gap[laid].max()), 1e-6)            # the stitches laid straight meet
        # the rest, within a mesh edge of the old hem, is the plane carried on: 13.6 mm apart before, about 1 now
        self.assertLess(float(gap.max()), 0.2 * float(old.max()))

    def test_a_piece_nearby_not_sewn_keeps_its_own_direction(self):
        # a flat strip hung at 45 degrees next to the let-down panel, not sewn to it: laid as alone (79.7 mm off
        # when the direction was averaged over every piece)
        Vs_o, Ts = grid(0.0, 120.0, 0.0, 96.0)
        Vs_n, _ = grid(-LET, 120.0, 0.0, 96.0)
        r2 = 0.5 ** 0.5

        def strip(V):
            return np.c_[415.0 - V[:, 1] * r2, V[:, 0] - 48.0, 15.0 + V[:, 1] * r2]
        both = TR.lay_added([('panel', self.Vn, self.Vo, self.To, self.Xo), ('s', Vs_n, Vs_o, Ts, strip(Vs_o))])
        self.assertLess(float(np.linalg.norm(both[1][1] - strip(Vs_n), axis=1).max()), 1.0)

    def test_a_notch_filled_keeps_the_plane(self):
        # the top edge had a notch (a neckline) and the edit fills it: inside the outline's convex hull, so the plane
        # carried on (laid straight it went 17.8 -> 39.0 mm off on a cylinder)
        keep = ~((self.Vo[:, 0] > 96) & (self.Vo[:, 0] < 204) & (self.Vo[:, 1] > H - 72))
        idx = -np.ones(len(self.Vo), np.int64)
        idx[keep] = np.arange(keep.sum())
        To = idx[self.To[keep[self.To].all(1)]]
        Vo, Xo = self.Vo[keep], self.Xo[keep]
        (n, X, added), = TR.lay_added([('p', self.Vo, Vo, To, Xo)])
        self.assertLess(float(np.abs(X - TR.bind(self.Vo, Vo, To, Xo)).max()), 1e-6)


if __name__ == '__main__':
    res = unittest.main(argv=['x'], exit=False, verbosity=2).result
    out = {'ran': res.testsRun, 'failures': len(res.failures), 'errors': len(res.errors),
           'ok': res.wasSuccessful()}
    if len(args) > 1:
        json.dump(out, open(args[1], 'w', encoding='utf-8'))
    sys.exit(0 if res.wasSuccessful() else 1)
