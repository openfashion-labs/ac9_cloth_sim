# SPDX-License-Identifier: GPL-3.0-or-later
"""Cloth stuck through itself, let go again while Live runs (cfg 'unstick').

A pull can crush a tuck of slack until its triangles turn over and pass through their neighbors. Three things then hold
it for good, and none of the usual contact can open it:
  - self contact leaves out elements within two rings of each other, and these cross one or two rings apart;
  - the bending hysteresis is stuck at the turned-over angle, 100 times the hinge's own stiffness;
  - the body friction's anchors clamp the tuck where it lies, so not even a pull opens it.
So, at the head of a frame, only when an edge of a piece passes through a triangle of the same piece:
  1. the crossing points are moved so that the line where the two layers cut each other gets shorter; a move that
     would take a point through any other cloth is taken back;
  2. the crossing points and the sharp creases that run on from them, over seams too ("hot"), have their hinges held at
     the design angle instead of the stuck one, which turns the flap back;
  3. the points within `slip` rings of those slide over the body without friction, so that the slack can spread. Not
     while the cloth is dragged: a skirt pulled up then gathered in the tuck (creases over 120 degrees 29 -> 67). Not
     within `seam` rings of a seam either, unless the tuck lay there when it was found: self contact is off beside a
     seam, and the slack slid under it (up to 174 new crossing edges between the two panels).
Points hot no longer are given back after `hold` frames. Fold lines of the design and stitched points are left alone.
Without a crossing for `rest` frames, or after `tries` frames of work since the last grab, the friction comes back
everywhere (a tuck that the garment really wants must not slide forever) and only the creases still sharp stay held at
their design angle, until they open: given back as well, they turned over again and the whole cure started anew every
30 frames. A garment with no crossing is not touched at all.

Measured on pulled skirts (crossing edges inside a piece / hinges folded over 120 degrees, before and after): 10 mm
points 47 / 91 -> 0 / 27, another 65 / 97 -> 7 / 92, 6 mm points
69 / 271 -> 9 / 133, all at rest again. Untreated they stayed as they were,
pulled or not; the hinges are what matters most: without 2 the crossings came back within the frame.
Everything runs on the solver's device; what is read back is one count."""
import numpy as np
import warp as wp

# step: m a crossing point moves at most each time; repeat: times a frame; idle: frames between two looks while all is
# well; the others above
DEFAULTS = {'step': .001, 'repeat': 12, 'sharp_deg': 120., 'slip': 2, 'seam': 6, 'hold': 10,
            'idle': 2, 'tries': 60, 'rest': 30, 'grab_slide': False}
CAPACITY = 8192             # crossings (edge x triangle) kept per search; the rest wait for the next one
SLIDE = 4                   # fric_hit of a point that slides over the body (the body contact kernels test for 4)


def settings(value):
    """cfg 'unstick': false / None = off, true = the defaults, a table = over the defaults."""
    if not value:
        return None
    given = value if isinstance(value, dict) else {}
    unknown = set(given) - set(DEFAULTS)
    if unknown:
        raise ValueError('unstick: unknown ' + ', '.join(sorted(unknown)))
    return {**DEFAULTS, **given}


def topology(tri):
    """(edges (E, 2), their one or two triangles (E, 2), -1 = none)"""
    tri = np.asarray(tri, np.int64)
    e = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), 1)
    t = np.tile(np.arange(len(tri)), 3)
    edges, inv = np.unique(e, axis=0, return_inverse=True)
    order = np.argsort(inv.ravel(), kind='stable')
    n = np.bincount(inv.ravel(), minlength=len(edges))
    first = np.concatenate([[0], np.cumsum(n)[:-1]])
    adj = np.full((len(edges), 2), -1)
    adj[:, 0] = t[order[first]]
    adj[n > 1, 1] = t[order[first[n > 1] + 1]]
    return edges, adj


@wp.func
def _cut(q: wp.array(dtype=wp.vec3), i0: int, i1: int, t: wp.vec3i):
    # (1 if edge i0-i1 passes through triangle t, else 0; where along the edge, 0..1)
    a = q[t[0]]
    b = q[t[1]]
    c = q[t[2]]
    p = q[i0]
    r = q[i1]
    n = wp.cross(b - a, c - a)
    dp = wp.dot(p - a, n)
    dq = wp.dot(r - a, n)
    if not (dp * dq < 0.0):
        return wp.vec2(0.0, 0.0)
    s = dp / (dp - dq)
    x = p + s * (r - p)
    if (wp.dot(wp.cross(b - a, x - a), n) < 0.0 or wp.dot(wp.cross(c - b, x - b), n) < 0.0
            or wp.dot(wp.cross(a - c, x - c), n) < 0.0):
        return wp.vec2(0.0, 0.0)
    return wp.vec2(1.0, s)


@wp.kernel
def _bounds(q: wp.array(dtype=wp.vec3), tri: wp.array(dtype=wp.vec3i), lo: wp.array(dtype=wp.vec3),
            hi: wp.array(dtype=wp.vec3)):
    i = wp.tid()
    t = tri[i]
    lo[i] = wp.min(wp.min(q[t[0]], q[t[1]]), q[t[2]])
    hi[i] = wp.max(wp.max(q[t[0]], q[t[1]]), q[t[2]])


@wp.kernel
def _search(bvh: wp.uint64, q: wp.array(dtype=wp.vec3), tri: wp.array(dtype=wp.vec3i), edges: wp.array(dtype=wp.vec2i),
            piece: wp.array(dtype=int), leave: wp.array(dtype=int), count: wp.array(dtype=int),
            pairs: wp.array(dtype=wp.vec2i)):
    # edges of a piece through triangles of the same piece, without a point in common and without a point left alone
    e = wp.tid()
    i0 = edges[e][0]
    i1 = edges[e][1]
    if leave[i0] + leave[i1] > 0:
        return
    query = wp.bvh_query_aabb(bvh, wp.min(q[i0], q[i1]), wp.max(q[i0], q[i1]))
    k = int(0)
    while wp.bvh_query_next(query, k):
        t = tri[k]
        if (piece[t[0]] != piece[i0] or leave[t[0]] + leave[t[1]] + leave[t[2]] > 0
                or t[0] == i0 or t[1] == i0 or t[2] == i0 or t[0] == i1 or t[1] == i1 or t[2] == i1):
            continue
        if _cut(q, i0, i1, t)[0] > 0.0:
            n = wp.atomic_add(count, 0, 1)
            if n < pairs.shape[0]:
                pairs[n] = wp.vec2i(e, k)


@wp.kernel
def _pull(q: wp.array(dtype=wp.vec3), tri: wp.array(dtype=wp.vec3i), edges: wp.array(dtype=wp.vec2i),
          adj: wp.array(dtype=wp.vec2i), count: wp.array(dtype=int), pairs: wp.array(dtype=wp.vec2i), step: float,
          move: wp.array(dtype=wp.vec3), weight: wp.array(dtype=float)):
    # the move that shortens the line where the edge's two triangles cut the triangle (intersection contour
    # minimization, Volino and Magnenat-Thalmann 2006), half to the edge and half, the other way, to the triangle
    i = wp.tid()
    if i >= wp.min(count[0], pairs.shape[0]):
        return
    e = pairs[i][0]
    t = tri[pairs[i][1]]
    i0 = edges[e][0]
    i1 = edges[e][1]
    hit = _cut(q, i0, i1, t)
    if hit[0] == 0.0:
        return
    s = hit[1]
    p = q[i0]
    r = q[i1]
    a = q[t[0]]
    b = q[t[1]]
    c = q[t[2]]
    n = wp.normalize(wp.cross(b - a, c - a))
    d = wp.normalize(r - p)
    en = wp.dot(d, n)
    if wp.abs(en) < 0.05:
        en = wp.where(en < 0.0, -0.05, 0.05)
    g = wp.vec3(0.0)
    for k in range(2):
        f = adj[e][k]
        if f >= 0:
            v = tri[f]
            u = wp.normalize(wp.cross(n, wp.normalize(wp.cross(q[v[1]] - q[v[0]], q[v[2]] - q[v[0]]))))
            into = (q[v[0]] + q[v[1]] + q[v[2]]) / 3.0 - 0.5 * (p + r)
            into = into - d * wp.dot(into, d)               # into that triangle, away from the edge
            if wp.dot(u, into) < 0.0:
                u = -u
            g = g + u - n * (wp.dot(d, u) / en)
    m = g * (step / wp.sqrt(wp.dot(g, g) + 0.25))
    x = p + s * (r - p)
    v0 = b - a
    v1 = c - a
    v2 = x - a
    d00 = wp.dot(v0, v0)
    d01 = wp.dot(v0, v1)
    d11 = wp.dot(v1, v1)
    den = d00 * d11 - d01 * d01
    if den <= 0.0:
        return
    wb = (d11 * wp.dot(v2, v0) - d01 * wp.dot(v2, v1)) / den
    wc = (d00 * wp.dot(v2, v1) - d01 * wp.dot(v2, v0)) / den
    wa = 1.0 - wb - wc
    wp.atomic_add(move, i0, m * (1.0 - s))
    wp.atomic_add(move, i1, m * s)
    wp.atomic_add(move, t[0], m * (-wa))
    wp.atomic_add(move, t[1], m * (-wb))
    wp.atomic_add(move, t[2], m * (-wc))
    wp.atomic_add(weight, i0, 1.0 - s)
    wp.atomic_add(weight, i1, s)
    wp.atomic_add(weight, t[0], wa)
    wp.atomic_add(weight, t[1], wb)
    wp.atomic_add(weight, t[2], wc)


@wp.kernel
def _step(q: wp.array(dtype=wp.vec3), inv_mass: wp.array(dtype=float), move: wp.array(dtype=wp.vec3),
          weight: wp.array(dtype=float), seed: wp.array(dtype=int)):
    i = wp.tid()
    if weight[i] > 0.0:
        seed[i] = 1
        if inv_mass[i] > 0.0:
            q[i] = q[i] + move[i] / wp.max(weight[i], 1e-6)
    move[i] = wp.vec3(0.0)
    weight[i] = 0.0


@wp.kernel
def _new_cut(bvh: wp.uint64, q: wp.array(dtype=wp.vec3), before: wp.array(dtype=wp.vec3), tri: wp.array(dtype=wp.vec3i),
             edges: wp.array(dtype=wp.vec2i), piece: wp.array(dtype=int), near: wp.array(dtype=int),
             count: wp.array(dtype=int), back: wp.array(dtype=int)):
    # what crosses now and did not before the moves: with another piece, or with cloth away from the tangle. Within the
    # tangle (near) the line passes from triangle to triangle on its way out, which is no new crossing
    e = wp.tid()
    i0 = edges[e][0]
    i1 = edges[e][1]
    query = wp.bvh_query_aabb(bvh, wp.min(q[i0], q[i1]), wp.max(q[i0], q[i1]))
    k = int(0)
    while wp.bvh_query_next(query, k):
        t = tri[k]
        if t[0] == i0 or t[1] == i0 or t[2] == i0 or t[0] == i1 or t[1] == i1 or t[2] == i1:
            continue
        if piece[t[0]] == piece[i0] and near[i0] + near[i1] + near[t[0]] + near[t[1]] + near[t[2]] == 5:
            continue
        if _cut(q, i0, i1, t)[0] > 0.0 and _cut(before, i0, i1, t)[0] == 0.0:
            wp.atomic_add(count, 0, 1)
            back[i0] = 1
            back[i1] = 1
            back[t[0]] = 1
            back[t[1]] = 1
            back[t[2]] = 1


@wp.kernel
def _take_back(q: wp.array(dtype=wp.vec3), before: wp.array(dtype=wp.vec3), back: wp.array(dtype=int),
               count: wp.array(dtype=int), every: int):
    i = wp.tid()
    if back[i] == 1 or (every == 1 and count[0] > 0):
        q[i] = before[i]


@wp.kernel
def _spread(edges: wp.array(dtype=wp.vec2i), a: wp.array(dtype=int), b: wp.array(dtype=int)):
    e = wp.tid()
    if a[edges[e][0]] == 1:
        b[edges[e][1]] = 1
    if a[edges[e][1]] == 1:
        b[edges[e][0]] = 1


@wp.kernel
def _creases(q: wp.array(dtype=wp.vec3), tri: wp.array(dtype=wp.vec3i), edges: wp.array(dtype=wp.vec2i),
             adj: wp.array(dtype=wp.vec2i), leave: wp.array(dtype=int), limit: float, sharp: wp.array(dtype=int)):
    e = wp.tid()
    if adj[e][1] < 0 or leave[edges[e][0]] + leave[edges[e][1]] > 0:
        return
    a = tri[adj[e][0]]
    b = tri[adj[e][1]]
    na = wp.normalize(wp.cross(q[a[1]] - q[a[0]], q[a[2]] - q[a[0]]))
    nb = wp.normalize(wp.cross(q[b[1]] - q[b[0]], q[b[2]] - q[b[0]]))
    if wp.dot(na, nb) < limit:
        sharp[edges[e][0]] = 1
        sharp[edges[e][1]] = 1


@wp.kernel
def _hot(seed: wp.array(dtype=int), near: wp.array(dtype=int), sharp: wp.array(dtype=int), hot: wp.array(dtype=int)):
    i = wp.tid()
    if seed[i] == 1 or (sharp[i] == 1 and (hot[i] == 1 or near[i] == 1)):
        hot[i] = 1
    else:
        hot[i] = 0


@wp.kernel
def _ages(hot: wp.array(dtype=int), near: wp.array(dtype=int), keep: wp.array(dtype=int), hold: int,
          turn: wp.array(dtype=int), slide: wp.array(dtype=int)):
    i = wp.tid()
    turn[i] = wp.where(hot[i] == 1, hold, wp.max(turn[i] - 1, 0))
    slide[i] = wp.where(near[i] == 1 and keep[i] == 0, hold, wp.max(slide[i] - 1, 0))


@wp.kernel
def _except(mask: wp.array(dtype=int), keep: wp.array(dtype=int)):
    i = wp.tid()
    if mask[i] == 1:
        keep[i] = 0


@wp.kernel
def _write_slide(slide: wp.array(dtype=int), hit: wp.array(dtype=int)):
    i = wp.tid()
    if slide[i] > 0:
        hit[i] = SLIDE
    elif hit[i] == SLIDE:
        hit[i] = 0                      # touches again without an anchor: it is anchored where it is then


@wp.kernel
def _write_held(turn: wp.array(dtype=int), hinges: wp.array(dtype=wp.vec4i), held: wp.array(dtype=int)):
    i = wp.tid()
    h = hinges[i]
    held[i] = wp.where(turn[h[0]] + turn[h[1]] + turn[h[2]] + turn[h[3]] > 0, 1, 0)


class Unstick:
    """tri: triangles; piece: each point's piece; leave: points left alone (stitched, near a fold line);
    inv_mass: the solver's; fric_hit: the friction anchor's state or None; hinges / held: the bending hysteresis'
    hinges (vec4i) and its array that holds them at the design angle, or None."""

    def __init__(self, tri, piece, leave, inv_mass, fric_hit=None, hinges=None, held=None, value=True, device=None,
                 links=None):
        self.set = settings(value)
        self.device = wp.get_device(device)
        count = len(piece)
        edges, adj = topology(tri)
        ints = lambda a, kind=int: wp.array(np.asarray(a, np.int32), dtype=kind, device=self.device)
        zero = lambda n, kind=int: wp.zeros(n, dtype=kind, device=self.device)
        self.n, self.ne, self.nt = count, len(edges), len(tri)
        self.tri, self.edges, self.adj = ints(tri, wp.vec3i), ints(edges, wp.vec2i), ints(adj, wp.vec2i)
        self.piece, self.leave = ints(piece), ints(leave)
        self.inv_mass, self.fric_hit, self.hinges, self.held = inv_mass, fric_hit, hinges, held
        self.links = ints(np.concatenate([edges, np.asarray(links, np.int64).reshape(-1, 2)]) if links is not None
                          else edges, wp.vec2i)
        self.lo, self.hi, self.bvh = zero(self.nt, wp.vec3), zero(self.nt, wp.vec3), None
        self.count, self.pairs = zero(1), zero(CAPACITY, wp.vec2i)
        self.before, self.move, self.weight = zero(count, wp.vec3), zero(count, wp.vec3), zero(count, float)
        self.seed, self.sharp, self.hot, self.turn, self.slide = (zero(count) for _ in range(5))
        self.a, self.b, self.near = zero(count), zero(count), zero(count)
        self.on, self.left, self.quiet, self.next, self.parked = False, self.set['tries'], 0, 0, 0
        self.rows = []                  # [frame, crossings found]; of the frames it worked, the last 2000
        # points near a seam keep their friction: self contact is off beside a seam, and slack that slid there was
        # pinched under it
        self.by_seam, self.keep = zero(count), zero(count)
        if links is not None and len(links):
            sewn = np.zeros(count, np.int32)
            sewn[np.asarray(links, np.int64).ravel()] = 1
            if self.set['seam']:
                wp.copy(self.by_seam, self._grown(ints(sewn), self.set['seam']))
        self._write()                   # a continued run may bring points that were sliding when it was saved

    def _run(self, kernel, dim, *inputs):
        wp.launch(kernel, dim=dim, inputs=list(inputs), device=self.device)

    def _tree(self, q):
        self._run(_bounds, self.nt, q, self.tri, self.lo, self.hi)
        if self.bvh is None:
            self.bvh = wp.Bvh(self.lo, self.hi)
        else:
            self.bvh.refit()

    def _find(self, q):
        self._tree(q)
        self.count.zero_()
        self._run(_search, self.ne, self.bvh.id, q, self.tri, self.edges, self.piece, self.leave, self.count, self.pairs)

    def _grown(self, mask, rings):
        a, b = self.a, self.b
        wp.copy(a, mask)
        for _ in range(rings):
            wp.copy(b, a)
            self._run(_spread, self.links.shape[0], self.links, a, b)
            a, b = b, a
        return a

    def _draw_out(self, q):
        """The moves that shorten the crossing lines, without a new crossing."""
        wp.copy(self.before, q)
        self.seed.zero_()
        for k in range(self.set['repeat']):
            if k:
                self._find(q)
            self._run(_pull, CAPACITY, q, self.tri, self.edges, self.adj, self.count, self.pairs, self.set['step'],
                      self.move, self.weight)
            self._run(_step, self.n, q, self.inv_mass, self.move, self.weight, self.seed)
        wp.copy(self.near, self._grown(self.seed, 2))
        rounds = 4
        back = self.sharp               # free until the creases are looked for
        for k in range(rounds):
            self._tree(q)
            self.count.zero_()
            back.zero_()
            self._run(_new_cut, self.ne, self.bvh.id, q, self.before, self.tri, self.edges, self.piece,
                      self.near, self.count, back)
            self._run(_take_back, self.n, q, self.before, self._grown(back, k), self.count, int(k == rounds - 1))

    def _let_go(self, q, slide, first):
        s = self.set
        self._creased(q)
        for _ in range(16 if first else 4):     # along the crease; it goes on in the next frames
            near = self._grown(self.hot, 2)
            self._run(_hot, self.n, self.seed, near, self.sharp, self.hot)
        if first:
            # a tuck that lay across a seam when it was found may slide there
            wp.copy(self.keep, self.by_seam)
            self._run(_except, self.n, self._grown(self.hot, s['slip']), self.keep)
        self._run(_ages, self.n, self.hot, self._grown(self.hot, s['slip']), self.keep, s['hold'], self.turn, self.slide)
        if not slide:
            self.slide.zero_()
        self._write()

    def _write(self):
        if self.fric_hit is not None:
            self._run(_write_slide, self.n, self.slide, self.fric_hit)
        if self.held is not None:
            self._run(_write_held, self.held.shape[0], self.turn, self.hinges, self.held)

    def _creased(self, q):
        self.sharp.zero_()
        self._run(_creases, self.ne, q, self.tri, self.edges, self.adj, self.leave,
                  float(np.cos(np.radians(self.set['sharp_deg']))), self.sharp)

    def _park(self, q):
        """The friction back; the creases still sharp stay held, the others are given back."""
        self.seed.zero_()
        self._creased(q)
        self._run(_hot, self.n, self.seed, self.hot, self.sharp, self.hot)
        wp.copy(self.turn, self.hot)
        self.slide.zero_()
        self._write()
        self.on, self.quiet, self.parked = False, 0, 1

    def stop(self):
        """Give everything back at once."""
        if self.on or self.parked:
            for a in (self.hot, self.turn, self.slide):
                a.zero_()
            self._write()
            self.on, self.quiet, self.parked = False, 0, 0

    def frame(self, f, q, grabbed=False):
        """At the head of frame f. q: the solver's positions, moved in place. Returns the crossings found (or None:
        not looked)."""
        if grabbed:
            self.left = self.set['tries']
        if not self.on and f < self.next:
            return None
        self.next = f + self.set['idle']
        if self.parked and not self.on:
            self.parked += 1
            if self.parked % 10 == 0:
                self._park(q)
        if self.left <= 0:
            return None
        self._find(q)
        n = int(self.count.numpy()[0])
        if not n and not self.on:
            return 0
        first, self.on = not self.on, True
        self.quiet = 0 if n else self.quiet + 1
        self.left -= 1
        self.rows.append([int(f), n])
        del self.rows[:-2000]
        if self.left <= 0 or self.quiet > self.set['rest']:
            self._park(q)
            return n
        if n:
            self._draw_out(q)
        else:
            self.seed.zero_()
        self._let_go(q, not grabbed or self.set['grab_slide'], first)
        return n
