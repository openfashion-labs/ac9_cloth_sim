# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild runs of read-in points as curves with handles (no bpy; user 2026-12-19).

A pattern read from DXF or SVG comes in as runs of many points: an outline edge between two corners holds every point
of the file, an internal line every point of its polyline. Rebuild as Curves turns each run into a few spans a person
can edit: a straight span where the points lie on a line, a cubic Bezier where they bend, and the run split at one of
its own points and fitted again where one curve does not keep within TOL_MM of them.

  plan(P, tol)                         the spans for one run of points (pure: indices into P, handles)
  trace_pieces(spec, names, tol)       every outline edge and internal line of the pieces (and their twins)
  trace_line(spec, name, lid, tol)     one internal line

What stays where it was:
  - the corners: a run's two ends stay its ends; a point where the run turns sharply (a kink, KINK_DEG) becomes a new
    corner and stays sharp; a point the run is split at to fit better becomes a smooth corner (its two handles on
    one line, draft.is_smooth), so the outline does not kink there;
  - every point held on the outline (seam ends, elastic, held lines, notches, pattern measure points: draft.point_refs)
    and every zipper: a split edge is restated through draft's own split (_split_at), a refitted span by projecting
    the held point onto the new span;
  - every stretch and notch on an internal line: the line is rebuilt through iline._edit with each new vertex named by
    its old point (an index), so refs.restate_line keeps them between the same points;
  - twins and a piece edited symmetrically: the mirror edge or line gets the mirror image of the same rebuild when its
    points are the mirror images of these, so the pair stays a pair.
A run already rebuilt (an edge with handles or two points, a line with vertices of its own) is left as it is, so
pressing the button again changes nothing.
"""
import numpy as np

from . import draft as D
from . import spec as S

TOL_MM = 0.1          # a rebuilt span keeps within this of every read-in point, and every point of it within this of
                      # the read-in polyline
KINK_DEG = 5.0        # a point turning more than this, and RATIO times more than the points either side, is a corner
KINK_RATIO = 3.0
KINK_WIDE = 3         # points either way a small turn is looked at over (_turns_there)
KINK_SAG = 0.5        # mm: a point is a corner also where a curve rounding it would leave the points by more than this
                      # (turn x the shorter side / 8: points too far apart to be read from a curve, a coarse polygon)
UNEVEN = 3.0          # points read from one curve lie at most about this many times farther apart than beside it
MIN_POINTS = 3        # a run of fewer points has nothing to rebuild
MIN_SPAN = D.MIN_EDGE  # mm: no span shorter than the shortest edge allowed (a kink or a split closer is not made)
MAX_AGAIN = 64        # splits added where the fewest do not join smoothly; more: the run is left as its points


# ---------------------------------------------------------------- one run of points (pure)

def _clean(P):
    """P without points repeated in a row, and the index in P of each point kept."""
    P = np.asarray(P, float)
    keep = np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-9]
    keep[-1] = True
    return P[keep], np.flatnonzero(keep)


def _turn(P):
    """The turn (deg) at each point of the open run P (0 at its ends)."""
    u = np.diff(P, axis=0)
    a = np.zeros(len(P))
    if len(P) < 3:
        return a
    u0, u1 = u[:-1], u[1:]
    n = np.linalg.norm(u0, axis=1) * np.linalg.norm(u1, axis=1)
    c = (u0 * u1).sum(1) / np.maximum(n, 1e-18)
    a[1:-1] = np.degrees(np.arccos(np.clip(c, -1.0, 1.0)))
    return a


def kinks(P):
    """Indices of the inner points of run P where it turns sharply: more than KINK_DEG, and KINK_RATIO times more than
    the points either side turn (a curve read at its points turns about as much at each; a corner turns at one)."""
    a = _turn(P)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    out = []
    for k in range(1, len(P) - 1):
        side = max(a[k - 1] if k - 1 > 0 else 0.0, a[k + 1] if k + 1 < len(P) - 1 else 0.0)
        if a[k] >= KINK_DEG and a[k] >= KINK_RATIO * side:
            # the point stands out from the two beside it by less than it may be off: a corner only if the run turns
            high = np.radians(a[k]) * seg[k - 1] * seg[k] / (seg[k - 1] + seg[k])
            if high > TOL_MM or _turns_there(P, k, a[k]):
                out.append(k)
        elif np.radians(a[k]) * min(seg[k - 1], seg[k]) / 8.0 > KINK_SAG:
            out.append(k)
    return out


def _turns_there(P, k, turn):
    """Whether the run still turns by at least half of `turn` more at point k than beside it, looked at over KINK_WIDE
    points either way: a small turn of one uneven point is not a corner. True where there are too few points."""
    m = KINK_WIDE
    if k - 2 * m < 0 or k + 2 * m > len(P) - 1:
        return True
    d = [_unit(P[i + m] - P[i]) for i in (k - 2 * m, k - m, k, k + m)]
    before, here, after = (abs(np.degrees(_angle(u, v))) for u, v in zip(d, d[1:]))
    return here - min(before, after) >= 0.5 * turn


def _tangent(P, k):
    """The unit direction of run P at inner point k: the derivative of the parabola through k and its neighbors."""
    a, b = P[k] - P[k - 1], P[k + 1] - P[k]
    l1, l2 = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    v = a * (l2 / (l1 * (l1 + l2))) + b * (l1 / (l2 * (l1 + l2)))
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else b / max(l2, 1e-12)


def _powers(p0, h0, h1, p1):
    """The cubic as p0 + t (c + t (b + t a)): (a, b, c)."""
    c = 3.0 * (h0 - p0)
    b = 3.0 * (h1 - h0) - c
    return p1 - p0 - c - b, b, c


def _bez(p0, h0, h1, p1, t):
    p0, h0, h1, p1 = (np.asarray(q, float) for q in (p0, h0, h1, p1))
    a, b, c = _powers(p0, h0, h1, p1)
    t = np.asarray(t, float)[:, None]
    return ((a * t + b) * t + c) * t + p0


_T64 = np.linspace(0.0, 1.0, 65)


def _place(p0, h0, h1, p1, s):
    """The parameter at the fractions s of the curve's length: where to start projecting points read along it."""
    d = np.diff(_bez(p0, h0, h1, p1, _T64), axis=0)
    cum = np.r_[0.0, np.cumsum(np.sqrt((d * d).sum(1)))]
    return np.interp(s, cum / max(cum[-1], 1e-12), _T64)


RIDGE = 0.05          # a weak pull of the handles to a third of the way (a run of few points fixes no curve)


def _fit_rounds(P, t0, t1, iters=60):
    """Handles (h0, h1) of a cubic from P[0] to P[-1] fitted to P by turns (least squares, then each point's parameter
    by projection): slow to settle, so only a start for _fit, and the answer where the points do not decide a curve.
    t0 / t1: the unit direction the curve must leave P[0] / reach P[-1] along (handles on that ray), None: free. A weak
    pull (RIDGE) holds the handles at a third of the chord where the points do not decide them (three points)."""
    P = np.asarray(P, float)
    p0, p1 = P[0], P[-1]
    cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    L = max(cum[-1], 1e-12)
    t = cum / L
    g0, g1 = p0 + (p1 - p0) / 3.0, p0 + 2.0 * (p1 - p0) / 3.0
    h0, h1 = g0, g1
    for _ in range(iters):
        b0, b1, b2, b3 = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        R = P - np.outer(b0 + (b1 if t0 is not None else 0), p0) - np.outer(b3 + (b2 if t1 is not None else 0), p1)
        cols, prior = [], []
        z = np.zeros_like(b1)
        if t0 is not None:
            cols.append(np.outer(b1, t0).reshape(-1))
            prior.append(L / 3.0)
        else:
            cols += [np.stack([b1, z], 1).reshape(-1), np.stack([z, b1], 1).reshape(-1)]
            prior += [g0[0], g0[1]]
        if t1 is not None:
            cols.append(np.outer(b2, -t1).reshape(-1))
            prior.append(L / 3.0)
        else:
            cols += [np.stack([b2, z], 1).reshape(-1), np.stack([z, b2], 1).reshape(-1)]
            prior += [g1[0], g1[1]]
        A = np.vstack([np.stack(cols, 1), RIDGE * np.eye(len(cols))])
        y = np.r_[R.reshape(-1), RIDGE * np.asarray(prior)]
        sol = np.linalg.lstsq(A, y, rcond=None)[0]
        if t0 is not None:
            h0 = p0 + max(float(sol[0]), L * 1e-3) * t0
            i = 1
        else:
            h0 = np.array([sol[0], sol[1]])
            i = 2
        if t1 is not None:
            h1 = p1 - max(float(sol[i]), L * 1e-3) * t1
        else:
            h1 = np.array([sol[i], sol[i + 1]])
        t2 = _project(p0, h0, h1, p1, P, t)
        if np.abs(t2 - t).max() < 1e-7:
            break
        t = t2
    return h0, h1


LOOSE = 0.01          # mm (_fit_joined)
SETTLED = 1e-4        # a fit has settled when a round gains less than this part of what is left
FIT_POINTS = 60       # points a span is fitted to while the splits are looked for (its error is of them all)


def _fit(P, t0, t1):
    """Handles (h0, h1) of the cubic from P[0] to P[-1] nearest the points (_fit_joined of one span). Of a long run
    FIT_POINTS of the points, spread evenly, are enough to decide it. t0 / t1 as in _fit_rounds."""
    P = np.asarray(P, float)
    if len(P) > FIT_POINTS:
        P = P[np.linspace(0, len(P) - 1, FIT_POINTS).round().astype(int)]
    unknowns = (1 if t0 is not None else 2) + (1 if t1 is not None else 2)
    if 2 * (len(P) - 2) < unknowns + 1:                    # too few points to decide the curve
        return _fit_rounds(P, t0, t1)
    h0, h1 = _fit_rounds(P, t0, t1, iters=4)
    return _fit_joined([P], [h0], [h1], [t0, t1], [])[0]


def _fit_joined(runs, heads, tails, dirs, turns, iters=30):
    """The handles [(h0, h1)] of cubics fitted together, one direction either side of each split: least sum of
    squared distances, by damped Gauss-Newton on the distances across the curve (a point sliding along it costs
    nothing, so it settles in a few rounds; fitting by turns stops far from the best curve, and a run one curve keeps
    was split in four; Fable review 2026-12-25). Where the points leave the handles loose (others keep as close) they
    stay by the start: LOOSE (mm) of distance is what moving one a third of its span must gain. runs: the points of each span; heads / tails: the handles to start from
    (h0 / h1 of each); dirs: per split (the runs' two ends too) the direction there, None: free; turns: the splits
    whose direction is fitted too."""
    n = len(runs)
    size = [max(float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum()), 1e-12) for P in runs]
    big = float(np.mean(size))
    ang = {k: float(np.arctan2(dirs[k][1], dirs[k][0])) for k in turns}
    # the unknowns: per handle its length along the split's direction, or its place; per split in turns its angle
    # (as the arc it moves at `big`, so one damping serves them all)
    x, slot = [], {}
    for m in range(n):
        for side, h, q in ((0, heads[m], runs[m][0]), (1, tails[m], runs[m][-1])):
            slot[(m, side)] = len(x)
            if dirs[m + side] is None:
                x += [float(h[0]), float(h[1])]
            else:
                x.append(max(float(np.linalg.norm(np.asarray(h) - q)), size[m] * 1e-3))
    for k in turns:
        slot[k] = len(x)
        x.append(ang[k] * big)
    x = np.array(x)

    def direction(x, k):
        if k in ang:
            a = x[slot[k]] / big
            return np.array([np.cos(a), np.sin(a)])
        return dirs[k]

    def handles(x):
        out = []
        for m in range(n):
            hh = []
            for side, q, sg in ((0, runs[m][0], 1.0), (1, runs[m][-1], -1.0)):
                k = slot[(m, side)]
                hh.append(x[k:k + 2].copy() if dirs[m + side] is None else q + sg * x[k] * direction(x, m + side))
            out.append(tuple(hh))
        return out

    def off(x, ts, steps):
        hs = handles(x)
        ts = [_project(P[0], h[0], h[1], P[-1], P, t, steps=steps) for P, h, t in zip(runs, hs, ts)]
        rs = [P - _bez(P[0], h[0], h[1], P[-1], t) for P, h, t in zip(runs, hs, ts)]
        return hs, ts, rs, float(sum((q * q).sum() for q in rs))
    ts = []
    for P, L in zip(runs, size):
        ts.append(np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))] / L)
    ts = [_place(P[0], h[0], h[1], P[-1], t) for P, h, t in zip(runs, handles(x), ts)]
    hs, ts, rs, f = off(x, ts, 3)
    x0 = x.copy()
    pull = np.zeros(len(x))
    for (m, side) in [k for k in slot if isinstance(k, tuple)]:
        k = slot[(m, side)]
        pull[k:k + (2 if dirs[m + side] is None else 1)] = len(runs[m]) * (LOOSE / (size[m] / 3.0)) ** 2
    for k in turns:
        pull[slot[k]] = 0.0

    def held(x):
        return float((pull * (x - x0) ** 2).sum())
    lam = 1e-3
    for _ in range(iters):
        G, g = np.zeros((len(x), len(x))), np.zeros(len(x))
        for m, P in enumerate(runs):
            t, (h0, h1) = ts[m], hs[m]
            tt = t[:, None]
            V = (1 - tt) ** 2 * (h0 - P[0]) + 2 * (1 - tt) * tt * (h1 - h0) + tt * tt * (P[-1] - h1)
            N = np.stack([-V[:, 1], V[:, 0]], 1) / np.maximum(np.linalg.norm(V, axis=1), 1e-12)[:, None]
            cols, ks = [], []
            for side, b, sg in ((0, 3 * (1 - t) ** 2 * t, 1.0), (1, 3 * (1 - t) * t * t, -1.0)):
                k = slot[(m, side)]
                if dirs[m + side] is None:
                    cols += [b * N[:, 0], b * N[:, 1]]
                    ks += [k, k + 1]
                    continue
                u = direction(x, m + side)
                cols.append(sg * b * (N @ u))
                ks.append(k)
                if m + side in ang:
                    cols.append(sg * b * (N @ np.array([-u[1], u[0]])) * x[k] / big)
                    ks.append(slot[m + side])
            A = np.stack(cols, 1)
            G[np.ix_(ks, ks)] += A.T @ A
            g[ks] += A.T @ (N * rs[m]).sum(1)
        G += np.diag(pull)
        g += pull * (x0 - x)
        better = False
        for _try in range(8):
            y = x + np.linalg.solve(G + lam * np.eye(len(x)), g)
            for (m, side) in [k for k in slot if isinstance(k, tuple)]:
                if dirs[m + side] is not None:
                    k = slot[(m, side)]
                    y[k] = max(y[k], size[m] * 1e-3)
            h2, t2, r2, f2 = off(y, ts, 2)
            f2 += held(y)
            if f2 <= f:
                better = True
                break
            lam *= 10.0
        if not better:
            break
        settled = f - f2 <= SETTLED * f or f2 < 1e-10
        x, hs, ts, rs, f = y, h2, t2, r2, f2
        lam = max(lam * 0.2, 1e-9)
        if settled:
            break
    return hs


def _project(p0, h0, h1, p1, P, t, steps=3):
    """Each point's parameter on the curve, refined by Newton steps from t (kept in order, ends fixed)."""
    a, b, c = _powers(p0, h0, h1, p1)
    t = np.array(t, float)
    for _ in range(steps):
        tt = t[:, None]
        d = ((a * tt + b) * tt + c) * tt + p0 - P
        V = (3.0 * a * tt + 2.0 * b) * tt + c
        A = 6.0 * a * tt + 2.0 * b
        den = (V * V + d * A).sum(1)
        t = np.clip(t - (d * V).sum(1) / np.where(np.abs(den) > 1e-12, den, 1e-12), 0.0, 1.0)
        t[0], t[-1] = 0.0, 1.0
        t = np.maximum.accumulate(t)
    return t


def _dist(Q, P):
    """Distance from each point of Q to the polyline P."""
    return D._dist_to_polyline(np.asarray(Q, float), np.asarray(P, float))


def _point_errors(P, ctrl):
    """Per point of run P, how far the span through its ends (ctrl: handles, None: straight) is from the points: the
    larger of the point's own distance to the span and how far the span between it and its neighbors leaves the
    polyline beyond the bow a curve read at those points has there (the segment x the turn at its ends / 8: the
    sagitta of a circle through them; 0 on a straight run). Memory and time linear in the points."""
    P = np.asarray(P, float)
    n = len(P)
    if n <= 2:
        return np.zeros(n)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    p0, p1 = P[0], P[-1]
    if ctrl is None:
        L = float(np.linalg.norm(p1 - p0))
        if L < 1e-12:
            return np.linalg.norm(P - p0, axis=1)
        u = (p1 - p0) / L
        along = (P - p0) @ u
        fwd = np.abs((P - p0) @ np.array([-u[1], u[0]]))
        fwd = np.maximum(fwd, np.maximum(-along, 0.0) + np.maximum(along - L, 0.0))
        if np.all(np.diff(along) >= -1e-9):
            return fwd                                 # the points over the chord in order: it keeps by them
        t = np.clip(along / L, 0.0, 1.0)
        C = lambda x: p0 + np.outer(x, p1 - p0)
    else:
        h0, h1 = np.asarray(ctrl[0], float), np.asarray(ctrl[1], float)
        cum = np.r_[0.0, np.cumsum(seg)]
        t = _project(p0, h0, h1, p1, P, _place(p0, h0, h1, p1, cum / max(cum[-1], 1e-12)), steps=5)
        C = lambda x: _bez(p0, h0, h1, p1, x)
        fwd = np.linalg.norm(C(t) - P, axis=1)
    th = np.radians(_turn(P))
    th[0], th[-1] = th[1], th[-2]
    # a segment much longer than the ones beside it is a straight line drawn with two points, not a gap in a curve
    near = np.minimum(np.r_[np.inf, seg[:-1]], np.r_[seg[1:], np.inf])
    allow = np.minimum(seg, UNEVEN * near) * 0.5 * (th[:-1] + th[1:]) / 8.0
    worst = np.zeros(n - 1)
    a, v = P[:-1], np.diff(P, axis=0)
    ll = np.maximum((v * v).sum(1), 1e-20)
    for j in (0.2, 0.4, 0.5, 0.6, 0.8):            # the span between each two points, against their segment
        q = C(t[:-1] + j * (t[1:] - t[:-1]))
        w = np.clip(((q - a) * v).sum(1) / ll, 0.0, 1.0)
        worst = np.maximum(worst, np.linalg.norm(a + w[:, None] * v - q, axis=1))
    over = np.maximum(worst - allow, 0.0)
    e = fwd.copy()
    e[:-1] = np.maximum(e[:-1], over)
    e[1:] = np.maximum(e[1:], over)
    return e


def span_error(P, ctrl):
    """Largest distance (mm) between run P and the span through its ends (ctrl: its handles, None: straight), both
    ways (_point_errors)."""
    return float(_point_errors(P, ctrl).max())


def plan(P, tol=TOL_MM, ends=(None, None), keep=()):
    """The spans for one open run of points P (its ends stay): [(i0, i1, handles or None, smooth at i1)], i0 / i1
    indices into P, consecutive spans sharing an index. A kink is a sharp corner; between two kinks the fewest spans
    that keep within tol both ways (span_error), straight or cubic, one direction on both sides of each split (_Run).
    ends: the unit directions the run must leave its first point and reach its last along (a closed line's start,
    smooth), None: free. None when some part of the run keeps within tol of no span (too short to split, or uneven
    points): the run is then left as its points. keep: indices of P that must stay vertices (a vertex something is
    linked to), smooth there unless a kink."""
    P = np.asarray(P, float)
    Q, idx = _clean(P)
    if len(Q) < 2:
        return [(0, len(P) - 1, None, False)]
    cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
    kept = {int(np.searchsorted(idx, int(k), side='right')) - 1 for k in keep}
    kept = {k for k in kept if 0 < k < len(Q) - 1}
    bounds = [0]
    for k in sorted(kinks(Q)):               # a kink too close to the last corner or to the end is not one
        if k in kept or (cum[k] - cum[bounds[-1]] >= MIN_SPAN and cum[-1] - cum[k] >= MIN_SPAN):
            bounds.append(k)
    bounds.append(len(Q) - 1)
    out = []
    for a, b in zip(bounds, bounds[1:]):
        t0 = ends[0] if a == 0 else None
        t1 = ends[1] if b == len(Q) - 1 else None
        part = _Run(Q, cum, a, b, t0, t1, tol, [k for k in sorted(kept) if a < k < b]).plan()
        if part is None:
            return None
        out += part
    # the last span's end is a kink or the run's end: sharp
    return [(int(idx[i0]), int(idx[i1]), c, sm) for i0, i1, c, sm in out]


def _plan_ring(P, tol, keep=()):
    """plan of a closed line P (its first point again at the end) that goes on through its start without turning
    sharply: one direction there too. The one its points show; where that needs more spans than the line left free
    there, the middle of the two it takes then (three points show a direction badly where they are uneven)."""
    P = np.asarray(P, float)
    n = len(P) - 1
    Q, _ = _clean(P)
    d = _tangent(np.vstack([Q[-2 if np.linalg.norm(Q[-2] - Q[0]) > 1e-9 else -3], Q[0], Q[1]]), 1)
    got = [plan(P, tol, (d, d), keep=keep)]
    free = plan(P, tol, keep=keep)
    if free is not None and (got[0] is None or len(got[0]) > len(free)):
        (_, b, c, _), (i, _, e, _) = free[0], free[-1]
        u = _unit(c[0] - P[0]) if c is not None else _chord_dir(P, 0, b)
        v = _unit(P[n] - e[1]) if e is not None else _chord_dir(P, i, n)
        d = _unit(u + v)
        got.append(plan(P, tol, (d, d), keep=keep))
    got = [pl for pl in got if pl is not None]
    return min(got, key=len) if got else None


BACK = 64             # points a split is moved back at most (_Run.chain)
SEARCH = 9            # places tried at a time when a split is moved, ever finer round the best
EVEN = 0.3            # how much uneven spans count against a split's place, beside its error over tol: where the
                      # points do not say where to split (noise), the spans come out about as long as each other
SHORT = 0.03          # of its span: a handle shorter than this
CRUSHED = 0.3         # of the handle the span takes when left free: shorter, and a bent split is a corner
LINE_BEND = 2.0       # deg between a straight span and the free curve beside it: may be a corner (its direction is sure)
BEND_DEG = 10.0       # the directions either side of a split differing by this count as much as an error of tol


class _Run:
    """The stretch Q[a..b] between two corners, planned: the fewest spans, their splits where the points say, and one
    direction at each split.

    1. how many: from either end the longest span that keeps within tol, again and again. Both ways give the fewest
       spans, and split n lies between the two ways' n-th.
    2. where: each split moved in that range to where the spans beside it keep closest to the points and leave it in
       about one direction (a split of the drawing, or where a straight line meets a curve, is found again).
    3. the direction at each split: between the ones the two spans take when left free, the one both keep by. A
       curve beside a straight span leaves along it.
    A stretch with no such plan is split once more where it failed. forced: points that must be splits."""

    def __init__(self, Q, cum, a, b, t0, t1, tol, forced=()):
        self.Q, self.cum, self.a, self.b, self.tol = Q, cum, a, b, tol
        self.ends = {a: t0, b: t1}
        self.forced = list(forced)
        self.spans, self.costs, self.bent = {}, {}, {}

    # one span

    def curve(self, i, j, ti, tj):
        R = self.Q[i:j + 1]
        c = _fit(R, ti, tj)
        return self.error(R, c), c

    def error(self, R, c):
        """span_error, inf where a handle is so short that the curve turns at once beside the point (it keeps a
        direction there in name only)."""
        least = SHORT * float(np.linalg.norm(np.diff(R, axis=0), axis=1).sum())
        if min(np.linalg.norm(c[0] - R[0]), np.linalg.norm(R[-1] - c[1])) < least:
            return np.inf
        return span_error(R, c)

    def span(self, i, j):
        """(error, handles or None) of the best span from i to j, free at the splits; error inf: none allowed."""
        got = self.spans.get((i, j))
        if got is None:
            got = self.spans[(i, j)] = self._span(i, j)
        return got

    def _span(self, i, j):
        ti, tj = self.ends.get(i), self.ends.get(j)
        if self.cum[j] - self.cum[i] < MIN_SPAN and not self.whole(i, j):
            return np.inf, None
        R = self.Q[i:j + 1]
        if float(np.linalg.norm(R[-1] - R[0])) > 1e-9:
            u = _chord_dir(self.Q, i, j)
            if len(R) == 2 or (_along(u, ti) and _along(u, tj)):
                e = span_error(R, None)
                if e <= self.tol:
                    return e, None
        return self.curve(i, j, ti, tj) if len(R) > 2 else (np.inf, None)

    def as_curve(self, i, j):
        """A straight span as a curve (its handles a third of the way where two points hold it)."""
        got = self.bent.get((i, j))
        if got is None:
            got = self.bent[(i, j)] = self.curve(i, j, self.ends.get(i), self.ends.get(j))
        return got

    def whole(self, i, j):
        """Whether i..j is all there is between two points that must be vertices (its length was not chosen)."""
        ks = [self.a] + self.forced + [self.b]
        return (i, j) in zip(ks, ks[1:])

    def leaves(self, i, j, at_end):
        """The direction the free span i..j has at its end (at_end) or its start."""
        c = self.span(i, j)[1]
        if c is None:
            return _chord_dir(self.Q, i, j)
        return _unit(self.Q[j] - c[1] if at_end else c[0] - self.Q[i])

    # 1. how many

    def reach(self, i, end):
        """The farthest point from i toward end that a span keeps within tol to and that leaves nothing too short
        to be a span, None: not even the nearest."""
        sg = 1 if end > i else -1

        def ok(j):
            if j != end and abs(self.cum[end] - self.cum[j]) < MIN_SPAN:
                return False
            return self.span(min(i, j), max(i, j))[0] <= self.tol
        if ok(end):
            return end
        near, far, n = None, end, abs(end - i)
        while n > 1:                                      # halving from the end until one keeps
            n = (n + 1) // 2 if n > 2 else 1
            j = i + sg * n
            if abs(self.cum[j] - self.cum[i]) < MIN_SPAN:
                break
            if ok(j):
                near = j
                break
            far = j
        if near is None:                                  # the nearest far enough to be a span; the very next point
            j = i + sg
            while j != far and abs(self.cum[j] - self.cum[i]) < MIN_SPAN:
                j += sg
            near = next((q for q in (j, i + sg) if q != far and ok(q)), None)
        if near is None:
            return None
        while abs(far - near) > 1:
            m = (near + far) // 2
            near, far = (m, far) if ok(m) else (near, m)
        return near

    def chain(self, i, end):
        """The splits from i to end, each span as long as keeps. Where nothing goes on from a split (the longest span
        took the start of a small rounding, and too little of it is left) the split is moved back."""
        sg, at = 1 if end > i else -1, [i]
        while at[-1] != end:
            j = self.reach(at[-1], end)
            if j is None and len(at) > 1:
                k = at.pop()
                for k in range(k - sg, max(k - BACK, at[-1] + 1) - 1 if sg > 0 else min(k + BACK, at[-1] - 1) + 1, -sg):
                    if self.span(min(at[-1], k), max(at[-1], k))[0] <= self.tol:
                        j = self.reach(k, end)
                        if j is not None:
                            at.append(k)
                            break
            if j is None:
                return None
            at.append(j)
        return sorted(at[1:-1])

    # 2. where

    def cost(self, i, k, j):
        """How badly k splits i..j (inf: a span beyond tol). A curve beside a straight span is fitted along it."""
        got = self.costs.get((i, k, j))
        if got is not None:
            return got
        (e1, c1), (e2, c2) = self.span(i, k), self.span(k, j)
        out = np.inf
        if max(e1, e2) <= self.tol:
            u, v = self.leaves(i, k, True), self.leaves(k, j, False)
            bend, uneven, more = abs(np.degrees(_angle(u, v))), 0.0, 0.0
            if bend >= KINK_DEG:                          # a corner
                bend = 0.5 * BEND_DEG
            elif (c1 is None) != (c2 is None):
                a = self.curve(k, j, u, self.ends.get(j))[0] if c1 is None else \
                    self.curve(i, k, self.ends.get(i), v)[0]
                if a <= self.tol:
                    e1, e2, bend = (e1, a, 0.0) if c1 is None else (a, e2, 0.0)
                else:                                     # not along it: a curve on both sides
                    m = (i, k) if c1 is None else (k, j)
                    e, c = self.as_curve(*m)
                    w = _unit(self.Q[k] - c[1]) if c1 is None else _unit(c[0] - self.Q[k])
                    bend = abs(np.degrees(_angle(w, v) if c1 is None else _angle(u, w)))
                    e1, e2 = (e, e2) if c1 is None else (e1, e)
                    c1, c2 = c1 or c, c2 or c
                    more = 0.5
            if c1 is not None and c2 is not None:
                a, b = self.cum[k] - self.cum[i], self.cum[j] - self.cum[k]
                uneven = 1.0 - 2.0 * min(a, b) / (a + b)
            out = float(max(e1, e2) / self.tol + EVEN * uneven + bend / BEND_DEG + more)
        self.costs[(i, k, j)] = out
        return out

    def place(self, cuts, i0, j0, lo, hi):
        """The splits of i0..j0 moved within lo..hi, each to its best place between its neighbors, until none
        moves."""
        cuts = list(cuts)
        for sweep in range(4):
            was = list(cuts)
            for n, k0 in enumerate(was):
                i = cuts[n - 1] if n else i0
                j = cuts[n + 1] if n + 1 < len(cuts) else j0
                l, h = max(lo[n], i + 1), min(hi[n], j - 1)
                best, bk = self.cost(i, k0, j), k0
                if sweep and np.isfinite(best):           # only its neighbors moved: near where it is
                    near = max((h - l) // 4 ** sweep, 4)
                    l, h = max(l, k0 - near), min(h, k0 + near)
                while h >= l:
                    cand = sorted(set(np.linspace(l, h, min(h - l + 1, SEARCH)).round().astype(int).tolist()))
                    for k in cand:
                        c = self.cost(i, k, j)
                        if c < best:
                            best, bk = c, k
                    step = int(np.diff(cand).max()) if len(cand) > 1 else 1
                    if step <= 1 or not np.isfinite(best):
                        break
                    l, h = max(l, bk - step + 1), min(h, bk + step - 1)
                cuts[n] = bk
            if cuts == was:
                break
        return cuts

    def splits(self, i, j):
        """The splits of i..j (no forced point between), None: it keeps within tol of no spans."""
        if self.span(i, j)[0] <= self.tol:
            return []
        F, B = self.chain(i, j), self.chain(j, i)
        if F is None and B is None:
            return None
        if F is None or B is None or len(F) != len(B):    # (a longer span may keep where a shorter does not)
            if B is None or (F is not None and len(F) < len(B)):
                B = [k + 1 for k in [i] + F[:-1]]
            else:
                F = [k - 1 for k in B[1:] + [j]]
            lo, hi = B, F
        else:
            lo, hi = [min(x) for x in zip(F, B)], [max(x) for x in zip(F, B)]
        mid = [(x + y) // 2 for x, y in zip(lo, hi)]

        def total(c):
            ks = [i] + c + [j]
            return round(sum(self.cost(*k) for k in zip(ks, ks[1:], ks[2:])), 6)
        # from between: the same plan whichever way the points run
        got = self.place(mid, i, j, lo, hi)
        if not np.isfinite(total(got)):
            got = min([self.place(c, i, j, lo, hi) for c in (F, B)], key=total)
        return got

    # 3. the directions

    def join(self, cuts, curved=frozenset(), sharp=frozenset()):
        """(spans, None) for the splits, one direction at each, or (None, the span that failed). curved: spans made
        curves though straight ones keep (the curve beside them does not leave along them). sharp: splits that are
        corners no single point showed (the two sides leave in clearly different directions, and one direction would
        crush a handle or not keep)."""
        Q, tol = self.Q, self.tol
        ks = [self.a] + cuts + [self.b]
        n = len(ks) - 1
        free = [self.span(i, j) for i, j in zip(ks, ks[1:])]
        for m in curved:
            free[m] = self.as_curve(ks[m], ks[m + 1])
        for m in range(n):
            if free[m][0] > tol:
                return None, m
        line = [c is None for _, c in free]
        tan = [self.ends[self.a]] + [None] * (n - 1) + [self.ends[self.b]]        # tan[m]: at ks[m]
        smooth, bent = [False] * (n + 1), []
        turns = []
        for m in range(1, n):
            u = _chord_dir(Q, ks[m - 1], ks[m]) if line[m - 1] else _unit(Q[ks[m]] - free[m - 1][1][1])
            v = _chord_dir(Q, ks[m], ks[m + 1]) if line[m] else _unit(free[m][1][0] - Q[ks[m]])
            smooth[m] = _along(u, v) if line[m - 1] and line[m] else m not in sharp
            if not smooth[m]:                             # each side free
                continue
            if abs(np.degrees(_angle(u, v))) >= (KINK_DEG if line[m - 1] == line[m] else LINE_BEND):
                bent.append(m)
            if line[m - 1] != line[m]:
                tan[m] = u if line[m - 1] else v
            elif not line[m]:
                tan[m] = _unit(u + v)
                turns.append(m)
        cur = list(free)
        m = 0
        while m < n:                                      # the curves in a row that join smoothly, together
            if line[m]:
                m += 1
                continue
            e = m
            while e < n and not line[e] and (e == m or smooth[e]):
                e += 1
            hs = _fit_joined([Q[ks[q]:ks[q + 1] + 1] for q in range(m, e)], [free[q][1][0] for q in range(m, e)],
                             [free[q][1][1] for q in range(m, e)], tan[m:e + 1],
                             [q - m for q in turns if m < q < e])
            for q, h in zip(range(m, e), hs):
                cur[q] = (self.error(Q[ks[q]:ks[q + 1] + 1], h), h)
            m = e
        crushed = [m for m in bent if any(
            c is not None and np.linalg.norm(c[1 - e] - Q[ks[m]]) < CRUSHED * np.linalg.norm(f[1 - e] - Q[ks[m]])
            for e, c, f in ((0, cur[m - 1][1], free[m - 1][1]), (1, cur[m][1], free[m][1])))]
        if crushed:
            return self.join(cuts, curved, sharp | set(crushed))
        for m in range(n):
            if cur[m][0] > tol:
                corner = [k for k in (m, m + 1) if k in bent]
                if corner:
                    return self.join(cuts, curved, sharp | set(corner))
                near = [q for q, k in ((m - 1, m), (m + 1, m + 1)) if 0 <= q < n and line[q] and smooth[k]
                        and q not in curved and ks[q + 1] - ks[q] >= 2]
                if near and not line[m]:                  # it does not leave along the straight span beside it
                    out, _ = self.join(cuts, curved | set(near), sharp)
                    if out is not None:
                        return out, None
                return None, m
        return [(ks[m], ks[m + 1], cur[m][1], smooth[m + 1]) for m in range(n)], None

    def plan(self):
        ks = [self.a] + self.forced + [self.b]
        cuts = []
        for i, j in zip(ks, ks[1:]):
            c = self.splits(i, j)
            if c is None:
                return None
            cuts += c + [j]
        cuts = cuts[:-1]
        for _ in range(MAX_AGAIN):
            out, bad = self.join(cuts)
            if out is not None:
                curves = [s for s in out if s[2] is not None]
                jitter = len(curves) > 8 and sum(j - i for i, j, _, _ in curves) < 4 * len(curves)
                return None if jitter else out            # (a curve for every three points: no shape in them)
            ks = [self.a] + cuts + [self.b]               # split the span that failed once more, all placed anew
            i, j = ks[bad], ks[bad + 1]
            k = int(np.searchsorted(self.cum, 0.5 * (self.cum[i] + self.cum[j])))
            k = min(max(k, i + 1), j - 1)
            if j - i < 2 or min(self.cum[k] - self.cum[i], self.cum[j] - self.cum[k]) < MIN_SPAN:
                return None
            cuts = sorted(cuts + [k])
            ks = [self.a] + cuts + [self.b]
            lo = [q if q in self.forced else p + 1 for p, q in zip(ks, cuts)]
            hi = [q if q in self.forced else p - 1 for p, q in zip(ks[2:], cuts)]
            cuts = self.place(cuts, self.a, self.b, lo, hi)
        return None


def _unit(v):
    return v / max(float(np.linalg.norm(v)), 1e-12)


def _angle(u, v):
    """The signed angle (rad) from u to v."""
    return float(np.arctan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))


ALONG_DEG = 0.5       # a straight span lies along a direction within this


def _along(u, t):
    return t is None or float(np.dot(u, t)) >= np.cos(np.radians(ALONG_DEG))


def _chord_dir(Q, i0, i1):
    v = Q[i1] - Q[i0]
    return v / max(float(np.linalg.norm(v)), 1e-12)


# ---------------------------------------------------------------- a piece's outline

def _mirror_plan(pl, n, M, rev):
    """Plan pl of a run of n points as the mirror run gets it (its points M of these, backwards when rev)."""
    def h(c):
        if c is None:
            return None
        m = np.asarray(M(np.asarray(c, float)), float)
        return (m[1], m[0]) if rev else (m[0], m[1])
    if not rev:
        return [(i0, i1, h(c), sm) for i0, i1, c, sm in pl]
    smooth = {i1 for i0, i1, c, sm in pl if sm}
    out = [(n - 1 - i1, n - 1 - i0, h(c), False) for i0, i1, c, sm in reversed(pl)]
    return [(i0, i1, c, (n - 1 - i1) in smooth) for i0, i1, c, _ in out]


def _mirrors(PA, PB, M, rev, tol):
    """Whether run PB is run PA mirrored by M (backwards when rev) within tol: the ends on each other and every point
    of either within tol of the other's polyline (the points themselves may differ: a twin read at other points)."""
    A = np.asarray(M(np.asarray(PA, float)), float)
    B = np.asarray(PB, float)
    if rev:
        A = A[::-1]
    if np.linalg.norm(A[0] - B[0]) > tol or np.linalg.norm(A[-1] - B[-1]) > tol:
        return False
    return float(max(_dist(A, B).max(), _dist(B, A).max())) <= tol


def _mirror_run(P, M, rev):
    Q = np.asarray(M(np.asarray(P, float)), float)
    return Q[::-1] if rev else Q


def _self_plan(P, M, tol):
    """The plan of a run that is its own mirror image across the center line (an edge across it), or None (left as
    its points). The half up to the middle of its length fitted (the middle put on the line), the other half its
    mirror image. The middle a smooth corner unless the run turns sharply there; one span when one keeps the whole
    run within tol. Returns (points, plan): the points the mirror of the half's, within tol of P."""
    P, _ = _clean(np.asarray(P, float))
    cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    s = 0.5 * cum[-1]
    j = int(np.searchsorted(cum, s, side='right')) - 1          # P[j] at or before the middle
    mid = np.array([np.interp(s, cum, P[:, 0]), np.interp(s, cum, P[:, 1])])
    mid = 0.5 * (mid + np.asarray(M(mid[None])[0], float))      # on the center line
    H = np.vstack([P[:j + 1] if s - cum[j] > 1e-6 else P[:j], mid[None]])
    H, _ = _clean(H)
    if len(H) < 2:
        return None
    m = len(H) - 1
    P2 = np.vstack([H, np.asarray(M(H[:-1]), float)[::-1]])
    if not _mirrors(P, P2, lambda x: x, False, tol):
        return None
    whole = plan(P2, tol)
    if whole is not None and len(whole) == 1:                    # one span keeps it (made exactly symmetric)
        c = whole[0][2]
        if c is None:
            return P2, whole
        h0 = 0.5 * (np.asarray(c[0], float) + np.asarray(M(np.asarray(c[1], float)[None])[0], float))
        h1 = np.asarray(M(h0[None])[0], float)
        if span_error(P2, (h0, h1)) <= tol:
            return P2, [(0, len(P2) - 1, (h0, h1), False)]
    k0 = max(0, m - 2)
    window = P2[k0:m + 3]
    sharp = (m - k0) in kinks(window)
    half = plan(H, tol)
    if half is None:
        return None
    tan = _unit(P2[m + 1] - P2[m - 1])
    smooth_mid = False
    if not sharp:
        i0, i1, c, _ = half[-1]
        if c is None:
            smooth_mid = _along(_chord_dir(H, i0, i1), tan)
        else:                                        # its last span reaches the line across it: the mirror goes on
            along = plan(H, tol, (None, tan))
            if along is not None:                    # (None: a corner no single point showed)
                half, smooth_mid = along, True
    other = _mirror_plan(half, m + 1, M, True)                  # P2[m:] is the half's mirror image, backwards
    full = list(half)
    full[-1] = full[-1][:3] + (smooth_mid,)
    full += [(m + a, m + b, cc, sm) for a, b, cc, sm in other]
    if max(span_error(P2[a:b + 1], cc) for a, b, cc, _ in full) > tol:
        return None
    return P2, full


def _edge_from(P, i0, i1, c):
    e = {'pts': D._r(P[[i0, i1]])}
    if c is not None:
        e['ctrl'] = D._r(np.asarray(c, float))
        D.refresh_curve(e)
    return e


def _apply_edges(spec, pc, plans):
    """Rebuild piece pc's edges: plans {edge index: (points, plan)} (the points: the edge's own, or with the middle
    put in, every one on its polyline). Every point held on the outline keeps its place: on the span its old place
    falls in, projected onto the span's new points. Returns {old edge id: [new edge ids]}."""
    from . import zippers
    name = pc['name']
    old = {e['id']: np.asarray(e['pts'], float) for e in pc['edges']}
    rebuilt = {pc['edges'][k]['id'] for k in plans}
    if pc.get('bom'):
        # a BOM piece's seams are made again from the BOM's lines, by the read-in edge's id and a fraction of it: its
        # two ends are held on the outline (point_refs moves them with the edits that split, join or move edges) so
        # the fraction is found on the spans the edge became (core/bom_to_spec.bom_edge_t). An edit that puts new
        # edges between the two ends (a dart) moves the fraction along, as it does on an edge not rebuilt
        ends = pc['bom'].setdefault('ends', {})
        for eid in rebuilt:
            ends.setdefault(eid, [[eid, 0.0], [eid, 1.0]])
    held = []
    for get, put in D.point_refs(spec, name):
        eid, t = get()
        if eid in rebuilt:
            held.append((put, eid, float(t)))
    new_edges, ids, spans_of = [], {}, {}
    taken = {e['id'] for e in pc['edges']}
    for k, e in enumerate(pc['edges']):
        if k not in plans:
            new_edges.append(e)
            continue
        P, pl = plans[k]
        made = []
        for j, (i0, i1, c, sm) in enumerate(pl):
            ne = _edge_from(P, i0, i1, c)
            if j == 0:
                ne = dict({x: v for x, v in e.items() if x not in ('pts', 'ctrl')}, **ne)
            else:
                nid = _free_id(pc, taken)
                ne['id'] = nid
                if pl[j - 1][3]:
                    ne['smooth'] = True
            if j == 0:
                ne['id'] = e['id']
            made.append(ne)
        new_edges += made
        ids[e['id']] = [x['id'] for x in made]
        cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        spans_of[e['id']] = [(cum[i0], cum[i1], x) for (i0, i1, _, _), x in zip(pl, made)]
    pc['edges'] = new_edges
    for put, eid, t in held:
        P0 = old[eid]
        cum0 = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P0, axis=0), axis=1))]
        spans = spans_of[eid]
        if t <= 1e-9:
            put(spans[0][2]['id'], 0.0)
            continue
        if t >= 1.0 - 1e-9:
            put(spans[-1][2]['id'], 1.0)
            continue
        s = t * cum0[-1]
        q = np.array([np.interp(s, cum0, P0[:, 0]), np.interp(s, cum0, P0[:, 1])])
        j = next((j for j, (a, b, _) in enumerate(spans) if s < b - 1e-9), len(spans) - 1)
        e = spans[j][2]
        pos, _ = _project_on(e['pts'], q)
        L = S.polyline_len(e['pts'])
        put(e['id'], min(max(pos / L if L > 0 else 0.0, 0.0), 1.0))
    zippers.replace_edges(spec, name, ids)
    return ids


def _free_id(pc, taken):
    k = len(taken) + 1
    while f"E{k}" in taken:
        k += 1
    taken.add(f"E{k}")
    return f"E{k}"


def _project_on(P, q):
    """(arc length along polyline P of the point nearest q, its distance)."""
    P = np.asarray(P, float)
    v = np.diff(P, axis=0)
    ll = (v * v).sum(1)
    t = np.clip(((q - P[:-1]) * v).sum(1) / np.maximum(ll, 1e-20), 0.0, 1.0)
    d = np.linalg.norm(P[:-1] + t[:, None] * v - q, axis=1)
    k = int(d.argmin())
    cum = np.r_[0.0, np.cumsum(np.sqrt(ll))]
    return float(cum[k] + t[k] * np.sqrt(ll[k])), float(d[k])


def _runs(pc):
    """Indices of the edges with read-in points to rebuild (no handles, MIN_POINTS or more points)."""
    return [k for k, e in enumerate(pc['edges']) if not e.get('ctrl') and len(e['pts']) >= MIN_POINTS]


def can_trace(pc):
    """Whether piece pc has anything to rebuild: an edge or an internal line of read-in points."""
    if _runs(pc):
        return True
    return any(line_traceable(pc, it['id']) for it in pc.get('internals') or [])


def line_traceable(pc, lid):
    """Whether internal line lid of piece pc gets rebuilt: line_can_trace, and not its own mirror image (such a line
    is left as its points: one rebuilt alone would not stay symmetric)."""
    if not line_can_trace(D.internal(pc, lid)):
        return False
    return D.self_mirror_line(pc, lid)[0] != lid


def line_can_trace(it):
    """Whether internal line it is a run of read-in points to rebuild: not its own vertices already, not a line of few
    points (its points are its vertices to drag, iline.editable) or of vertices placed by hand."""
    from . import iline as IL
    if it.get('seam_authored_vertices') is True:
        return False
    N, _, _, own = IL.shape(it)
    return not own and len(N) > IL.DENSE


def _outline_plans(spec, name, tol, done):
    """{piece: {edge index: (points, plan)}} for piece name's outline and its mirror images (the twin, across the
    center line): a mirror edge gets the mirror image of this one's plan when its points lie on the mirror image of
    these (within TWIN_TOL), and neither is rebuilt when they do not (a pair stays a pair). Runs that keep within tol
    of no spans (plan None) are left as their points; their number is `kept`."""
    pc = D.piece(spec, name)
    out = {name: {}}
    kept = 0
    tw, cmap, Mt = D.twin_corner_map(spec, name)
    smap = D.symmetric_edit(pc)
    Ms = D.self_reflect(pc) if smap else None
    pb = D.piece(spec, tw) if cmap else None
    if pb is not None:
        out[tw] = {}
    runs_a = set(_runs(pc))
    tol_m = min(D.TWIN_TOL, tol)
    for k in sorted(runs_a):
        if k in out[name]:
            continue
        P = np.asarray(pc['edges'][k]['pts'], float)
        ks, rs = D._twin_edge(pc, pc, smap, k) if smap else (None, None)
        if ks == k:
            r = _self_plan(P, Ms, tol) if _mirrors(P, P, Ms, True, tol_m) else None
            if r is None:
                kept += 1
            else:
                out[name][k] = r
            continue
        if ks is not None:
            Q = np.asarray(pc['edges'][ks]['pts'], float)
            if ks not in runs_a or not _mirrors(P, Q, Ms, rs, tol_m):
                kept += 1 + (ks in runs_a)
                out[name][ks] = None
                continue
        pl = plan(P, tol)
        if pl is None:
            kept += 1 + (ks is not None)
            if ks is not None:
                out[name][ks] = None
            continue
        out[name][k] = (P, pl)
        if ks is not None:
            out[name][ks] = (_mirror_run(P, Ms, rs), _mirror_plan(pl, len(P), Ms, rs))
    out[name] = {k: v for k, v in out[name].items() if v is not None}
    if pb is not None:
        runs_b = set(_runs(pb))
        paired = set()
        for k in range(len(pc['edges'])):
            kb, rev = D._twin_edge(pc, pb, cmap, k)
            if kb is None:
                continue
            paired.add(kb)
            if kb not in runs_b and k not in out[name]:
                continue
            if k not in out[name] or kb not in runs_b:
                # one of the pair has points to rebuild, the other not (or not here): both left as they are
                if k in out[name]:
                    del out[name][k]
                kept += 1
                continue
            P, pl = out[name][k]
            Q = np.asarray(pb['edges'][kb]['pts'], float)
            if _mirrors(np.asarray(pc['edges'][k]['pts'], float), Q, Mt, rev, tol_m):
                out[tw][kb] = (_mirror_run(P, Mt, rev), _mirror_plan(pl, len(P), Mt, rev))
            else:
                del out[name][k]
                kept += 2
        for kb in sorted(runs_b - paired):
            Q = np.asarray(pb['edges'][kb]['pts'], float)
            pl = plan(Q, tol)
            if pl is None:
                kept += 1
            else:
                out[tw][kb] = (Q, pl)
    plans = {n: p for n, p in out.items() if p and n not in done}
    return plans, kept


def _plan_stats(plans):
    pts = sum(len(P) for P, _ in plans.values())
    spans = sum(len(pl) for _, pl in plans.values())
    err = max([span_error(P[i0:i1 + 1], c) for P, pl in plans.values() for i0, i1, c, _ in pl] or [0.0])
    return pts, spans, err


# ---------------------------------------------------------------- internal lines

def _hold_vertices(it):
    """Mark internal line it's vertices its own when it was rebuilt straight only (iline.set_shape stores no vertices
    then), so it is not read as points again: pressing the button twice changes nothing."""
    from . import iline as IL
    if it.get('nodes') is not None:
        return
    N, C, closed, _ = IL.shape(it)
    P, idx = IL.sample(N, C, closed)
    it['pts'] = D._r(P)
    it['nodes'] = [int(i) for i in idx]
    it['ctrl'] = [None] * len(C)


def trace_line(spec, name, lid, tol=TOL_MM):
    """Rebuild internal line lid of piece name (and its mirror lines, iline._edit) from its read-in points. Returns
    (pieces changed, points before, vertices after, largest error mm), 'kept' when its points keep within tol of no
    spans (left as they are), or None when it has nothing to rebuild."""
    from . import iline as IL
    pc = D.piece(spec, name)
    it = D.internal(pc, lid)
    if not line_can_trace(it):
        return None
    ms, _ = D.self_mirror_line(pc, lid)
    if ms == lid:                                    # its own mirror image: not kept so here (left as its points)
        return 'kept'
    N, _, closed, _ = IL.shape(it)
    run = np.vstack([N, N[:1]]) if closed else N
    start_smooth = False
    if closed and len(N) >= 3:
        # a closed line goes on through its start: smooth there (one tangent) unless it turns sharply at it
        ring = np.vstack([N[-2:], N[:3]])
        start_smooth = 2 not in kinks(ring)
    linked = {int(k) for f in ('boundary_nodes', 'vertex_groups') for k in (it.get(f) or {})}
    pl = _plan_ring(run, tol, keep=linked) if start_smooth else plan(run, tol, keep=linked)
    if pl is None:
        return 'kept'
    n = len(N)
    verts = [i0 for i0, _, _, _ in pl] + ([] if closed else [pl[-1][1]])
    newN = run[verts]
    newC = [None if c is None else np.asarray(c, float) for _, _, c, _ in pl]
    order = [int(v) % n for v in verts]
    smooth = {k + 1 for k, (_, _, _, sm) in enumerate(pl) if sm}
    if closed:
        smooth = {k % len(verts) for k in smooth} | ({0} if start_smooth else set())
    err = max(span_error(run[i0:i1 + 1], c) for i0, i1, c, _ in pl)
    mirrors = [(nm, l2) for nm, l2, _ in D.mirror_lines(spec, name, lid)]

    def fn(N0, C0, cl, R):
        return newN.copy(), list(newC)
    changed = IL._edit(spec, name, lid, fn, flags=lambda sm, N1, R: smooth, indices=order)
    for nm, l2 in [(name, lid)] + mirrors:
        _hold_vertices(D.internal(D.piece(spec, nm), l2))
    return changed, len(run) - (1 if closed else 0), len(verts), err


def trace_lines(spec, pairs, tol=TOL_MM):
    """Rebuild the internal lines [(piece, line id)] (each with its mirror lines). Returns as trace_pieces."""
    rep = {'pieces': [], 'runs': 0, 'points': 0, 'spans': 0, 'error': 0.0, 'kept': 0}
    for n, lid in pairs:
        closed = bool(D.internal(D.piece(spec, n), lid).get('closed'))
        r = trace_line(spec, n, lid, tol)
        if r is None:
            continue
        if r == 'kept':
            rep['kept'] += 1
            continue
        ch, a, b, err = r
        rep['pieces'] += ch
        rep['runs'] += 1
        rep['points'] += a
        rep['spans'] += b if closed else b - 1
        rep['error'] = max(rep['error'], err)
    rep['pieces'] = list(dict.fromkeys(rep['pieces']))
    return rep


# ---------------------------------------------------------------- a piece

def _pairs_kept(spec, names):
    """For each piece: (whether it has a twin matched corner for corner, whether it is edited symmetrically)."""
    return {n: (D.twin_corner_map(spec, n)[1] is not None, D.symmetric_edit(D.piece(spec, n)) is not None)
            for n in names}


def trace_pieces(spec, names, tol=TOL_MM):
    """Rebuild every outline edge and internal line of read-in points of the pieces `names` and their twins (a pair is
    edited together; a piece edited symmetrically on both sides of its center line). Returns {'pieces': [changed],
    'runs': n, 'points': before, 'spans': after, 'error': largest mm, 'kept': runs left as their points}. Each piece and its twin are rebuilt on a copy, taken only when the pair and the
    symmetry are still there afterwards (else left as they were, counted in kept)."""
    import copy
    todo, groups = [], []
    for name in names:
        g = [n for n in (name, D.twin_of(spec, name)) if n is not None and n not in todo]
        todo += g
        if g:
            groups.append(g)
    changed = []
    rep = {'runs': 0, 'points': 0, 'spans': 0, 'error': 0.0, 'kept': 0}
    for g in groups:
        work = copy.deepcopy(spec)
        before = _pairs_kept(work, g)
        r = {'runs': 0, 'points': 0, 'spans': 0, 'error': 0.0, 'kept': 0}
        ch = []
        outline_done = set()
        for name in g:
            pc = D.piece(work, name)
            if name not in outline_done:
                plans, kept = _outline_plans(work, name, tol, outline_done)
                r['kept'] += kept
                for nm, pp in plans.items():
                    pts, spans, err = _plan_stats(pp)
                    r['runs'] += len(pp)
                    r['points'] += pts
                    r['spans'] += spans
                    r['error'] = max(r['error'], err)
                    _apply_edges(work, D.piece(work, nm), pp)
                    ch.append(nm)
                outline_done |= set(plans) | {name}
            for it in list(pc.get('internals') or []):
                closed = bool(it.get('closed'))
                res = trace_line(work, name, it['id'], tol)     # a mirror line traced with its own is no longer one
                if res is None:
                    continue
                if res == 'kept':
                    r['kept'] += 1
                    continue
                c2, a, b, err = res
                r['runs'] += 1
                r['points'] += a
                r['spans'] += b if closed else b - 1
                r['error'] = max(r['error'], err)
                ch += c2
        after = _pairs_kept(work, g)
        if any(before[n][i] and not after[n][i] for n in g for i in (0, 1)):
            rep['kept'] += r['runs'] + r['kept']
            continue
        spec.clear()                                 # seams, notches, measure points, zippers came along
        spec.update(work)
        for x in ('runs', 'points', 'spans', 'kept'):
            rep[x] += r[x]
        rep['error'] = max(rep['error'], r['error'])
        changed += ch
    rep['pieces'] = list(dict.fromkeys(changed))
    return rep
