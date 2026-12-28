# SPDX-License-Identifier: GPL-3.0-or-later
"""The self-contact topological filters of Newton's TriMeshCollisionDetector, built with numpy instead of a Python loop.

Newton 1.6.0 builds the vertex-triangle and edge-edge "n-ring" filters (contacts between cloth elements a ring or two
apart on the mesh are not contacts) one vertex / one edge at a time in Python, then sorts every row into a CSR list.
On a 19 000-vertex T-shirt stage that took 3-6 s of every stage's start, every stage (each stage has its own model),
more than half of the wait before the cloth moved (experiments/sim_latency_2026-10-20). Here the same sets are made
from index arrays: for threshold 2 (the solver's default topo_filter) the lists come out identical, element for
element, to Newton's (sorted rows, int32), so the simulation does not change; any other threshold, or no adjacency, goes
to Newton's own code as before.

install(module) replaces the two builder methods of module.TriMeshCollisionDetector. Env AC9_NRING_CHECK=1 also runs
Newton's code and stops on the first difference (the test of this file).
"""
import os
import itertools

import numpy as np


def _entries(vals, offs):
    """(row, id, slot) of every entry of an interleaved (id, slot) CSR as Newton's MeshAdjacency stores it."""
    vals = np.asarray(vals, np.int64)
    offs = np.asarray(offs, np.int64)
    n = len(offs) - 1
    cnt = (offs[1:] - offs[:-1]) // 2
    row = np.repeat(np.arange(n, dtype=np.int64), cnt)
    flat = vals[offs[0]:offs[-1]]
    return row, flat[0::2], flat[1::2]


def _join(a_row, a_val, b_row, b_val, n_rows):
    """For every pair (r, x) of a and every (x, y) of b: (r, y). b is grouped by its row (sorted)."""
    order = np.argsort(b_row, kind='stable')
    b_row, b_val = b_row[order], b_val[order]
    cnt = np.bincount(b_row, minlength=n_rows)
    start = np.zeros(n_rows + 1, np.int64)
    np.cumsum(cnt, out=start[1:])
    rep = cnt[a_val]
    tot = int(rep.sum())
    own = np.repeat(a_row, rep)
    base = np.repeat(start[a_val], rep)
    step = np.arange(tot, dtype=np.int64) - np.repeat(np.cumsum(rep) - rep, rep)
    return own, b_val[base + step]


_RING = {}


def _one_ring(P, ei, vae, vae_off):
    """Pairs (v, u), u != v, of vertices sharing a collision edge (Newton's one_ring_vertices for every v), and the
    endpoint pairs (v, e) the ring came from (the entries with slot >= 2). Sorted and without repeats by a sort and a
    mask (np.unique's hashing: 0.117 s against 0.026 s on a real garment, Fable REVIEW_fable_edit_press4); made once
    for the two filters of one detector (the same arrays passed to both)."""
    key = (id(ei), id(vae), id(vae_off), P)
    hit = _RING.get('key') == key and _RING.get('refs') is not None and all(
        a is b for a, b in zip(_RING['refs'], (ei, vae, vae_off)))
    if not hit:
        _RING.clear()
        _RING.update(key=key, refs=(ei, vae, vae_off), out=_edge_one_ring(P, ei, vae, vae_off))
    return _RING['out']


def _csr(own, val, n_rows, width, extra=None):
    """Sorted unique (own, val) pairs as Newton's set_to_csr output (int32 flat values and offsets); extra = an
    external {row: set} map merged in, as Newton's builders do."""
    if extra:
        rr = np.fromiter((r for r, s in extra.items() for _ in s), np.int64)
        xx = np.fromiter((x for s in extra.values() for x in s), np.int64)
        own, val = np.r_[own, rr], np.r_[val, xx]
    key = np.sort(own * width + val)              # sort + drop repeats: np.unique's hashing took 3x as long
    key = key[np.r_[True, key[1:] != key[:-1]]] if len(key) else key
    rows = key // width
    offs = np.zeros(n_rows + 1, np.int32)
    np.cumsum(np.bincount(rows, minlength=n_rows), out=offs[1:])
    return (key % width).astype(np.int32), offs


def vertex_triangle(P, ei, vae, vae_off, vat, vat_off, tri_idx, extra=None):
    """Threshold 2: per vertex v, the triangles of v's one-ring vertices, less the triangles of v."""
    rv, ru, _, _ = _one_ring(P, ei, vae, vae_off)
    tv, tt, _ = _entries(vat, vat_off)
    own, t = _join(rv, ru, tv, tt, P)
    keep = (tri_idx[t] != own[:, None]).all(1)
    return _csr(own[keep], t[keep], P, max(len(tri_idx), 1), extra)


def edge_edge(P, ei, vae, vae_off, extra=None):
    """Threshold 2: per edge (v0, v1), the edges that have an endpoint among v0's and v1's one-ring vertices (other
    than v0, v1), less every edge v0 or v1 belongs to (any of its four slots)."""
    E = len(ei)
    rv, ru, epv, epe = _one_ring(P, ei, vae, vae_off)
    v0, v1 = ei[:, 2].astype(np.int64), ei[:, 3].astype(np.int64)
    keys = _edge_edge_keys(P,ei,rv,ru,epv,epe,v0,v1)
    if keys is not None:
        return _edge_csr(keys,E,extra)
    ids = np.arange(E, dtype=np.int64)
    oe, w = _join(np.r_[ids, ids], np.r_[v0, v1], rv, ru, P)
    k = (w != v0[oe]) & (w != v1[oe])
    oe, w = oe[k], w[k]
    own, g = _join(oe, w, epv, epe, P)
    eg = ei[g]
    keep = ~((eg == v0[own][:, None]) | (eg == v1[own][:, None])).any(1)
    return _csr(own[keep], g[keep], E, max(E, 1), extra)


def _edge_one_ring(P,ei,vae,vae_off):
    v,e,slot=_entries(vae,vae_off);endpoint=slot>=2;v,e=v[endpoint],e[endpoint]
    u=np.r_[ei[e,2],ei[e,3]];vv=np.r_[v,v];keep=vv!=u
    keys=np.sort(vv[keep]*P+u[keep])
    if len(keys):keys=keys[np.r_[True,keys[1:]!=keys[:-1]]]
    return keys//P,keys%P,v,e


def _edge_edge_keys(P,ei,rv,ru,epv,epe,v0,v1):
    """Bounded row-local unions avoid expanding and globally sorting repeated joins."""
    E=len(ei)
    if not P or not E or max(P,E)>np.iinfo(np.int32).max:return None
    if np.any(v0<0) or np.any(v1<0) or np.any(v0>=P) or np.any(v1>=P):return None
    nr=np.bincount(rv,minlength=P);ne=np.bincount(epv,minlength=P)
    wn=int(nr.max(initial=0));we=int(ne.max(initial=0))
    if not wn or not we or 2*wn*we>256 or (P+1)*max(wn,we)>8_000_000:return None
    neighbors=np.full((P+1,wn),P,np.int32);edges=np.full((P+1,we),E,np.int32)
    starts=np.r_[0,np.cumsum(nr)];slots=np.arange(len(ru))-np.repeat(starts[:-1],nr)
    neighbors[rv,slots]=ru
    starts=np.r_[0,np.cumsum(ne)];slots=np.arange(len(epe))-np.repeat(starts[:-1],ne)
    edges[epv,slots]=epe
    values=[]
    for begin in range(0,E,2048):
        end=min(begin+2048,E);a=v0[begin:end];b=v1[begin:end]
        nodes=np.concatenate((neighbors[a],neighbors[b]),axis=1)
        nodes[(nodes==a[:,None])|(nodes==b[:,None])]=P
        nodes.sort(axis=1)
        duplicate=nodes[:,1:]==nodes[:,:-1];nodes[:,1:][duplicate]=P
        candidates=edges[nodes].reshape(end-begin,-1);candidates.sort(axis=1)
        valid=candidates<E
        valid[:,1:]&=candidates[:,1:]!=candidates[:,:-1]
        own=np.repeat(np.arange(end-begin),valid.sum(axis=1));g=candidates[valid].astype(np.intp)
        aa=a[own];bb=b[own];keep=np.ones(len(g),bool)
        for column in range(4):
            v=ei[g,column];keep&=(v!=aa)&(v!=bb)
        values.append((own[keep]+begin)*E+g[keep])
    return np.concatenate(values)


def _edge_csr(keys,n_rows,extra):
    """Same sorted CSR as _csr, with row-local base keys and C-level external iteration."""
    if extra:
        if not isinstance(extra,dict) or any(not isinstance(v,(set,list,tuple,np.ndarray)) for v in extra.values()):
            return _csr(keys//n_rows,keys%n_rows,n_rows,n_rows,extra)
        counts=np.fromiter(map(len,extra.values()),np.int64,count=len(extra))
        rows=np.repeat(np.fromiter(extra,np.int64,count=len(extra)),counts)
        vals=np.fromiter(itertools.chain.from_iterable(extra.values()),np.int64,count=int(counts.sum()))
        keys=np.r_[keys,rows*n_rows+vals]
        keys.sort()
        if len(keys):keys=keys[np.r_[True,keys[1:]!=keys[:-1]]]
    elif len(keys) and not (keys[1:]>keys[:-1]).all():
        # _edge_edge_keys gives them by row in order, each row sorted without repeats: checked, not sorted again
        keys.sort();keys=keys[np.r_[True,keys[1:]!=keys[:-1]]]
    offsets=np.zeros(n_rows+1,np.int32)
    np.cumsum(np.bincount(keys//n_rows,minlength=n_rows),out=offsets[1:])
    return (keys%n_rows).astype(np.int32),offsets


def install(tmc):
    """Replace the two filter builders of tmc.TriMeshCollisionDetector (tmc = newton._src.geometry.tri_mesh_collision)."""
    import warp as wp
    D = tmc.TriMeshCollisionDetector
    if getattr(D, '_ac9_nring', False):
        return
    orig_vt, orig_ee = D._build_vertex_triangle_filter, D._build_edge_edge_filter
    check = os.environ.get('AC9_NRING_CHECK') == '1'

    def _same(a, b, what):
        a = (a[0].numpy(), a[1].numpy()) if a[0] is not None else None
        if a is None or not (np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])):
            if os.environ.get('AC9_NRING_DUMP'):         # a check run: both tables kept to read the difference
                import time as _t
                np.savez(os.path.join(os.environ['AC9_NRING_DUMP'], f'nring_{what[:4]}_{_t.time_ns()}.npz'),
                         newton_vals=a[0] if a else np.zeros(0), newton_offs=a[1] if a else np.zeros(0),
                         ours_vals=b[0], ours_offs=b[1])
            raise RuntimeError(f"nring_filter: {what} differs from Newton's")

    conv = {}

    def gpu(self, ext):
        # nring_gpu.py on a CUDA detector (the same tables, 1.4 s -> 0.06 s on a real garment); AC9_NRING_GPU=0 = numpy
        if os.environ.get('AC9_NRING_GPU', '1') == '0' or not str(self.device).startswith('cuda'):
            return None
        if ext and (not isinstance(ext, dict) or
                    any(not isinstance(v, (set, list, tuple, np.ndarray)) for v in ext.values())):
            return None
        import nring_gpu
        return nring_gpu

    def failed(self, exc):
        # a GPU table that could not be made (no memory, a kernel that did not build, too many entries): the numpy
        # builders make it instead, and the run log says so (Fable REVIEW_fable_edit_press5 must 1). A check run stops.
        if check:
            raise exc
        self._ac9_nring_fallback = f'{type(exc).__name__}: {exc}'[:300]

    def ei64(ei):
        # the same int64 copy for both filters of one detector, so _one_ring is made once
        if conv.get('raw') is not ei:
            conv.clear(); conv.update(raw=ei, out=np.asarray(ei, np.int64))
        return conv['out']

    def vt(self, thr, ext, adjacency):
        if thr != 2 or adjacency is None:
            return orig_vt(self, thr, ext, adjacency)
        ei, vae, vae_off, vat, vat_off = adjacency
        G = gpu(self, ext)
        if G is not None:
            try:
                va, oa = G.vertex_triangle(self.model.particle_count, ei, vae, vae_off, vat, vat_off,
                                           self.model.tri_indices.numpy(), ext, self.device)
            except Exception as exc:                  # noqa: BLE001 -- any failure: the numpy builder below
                failed(self, exc)
                G = None
        if G is not None:
            if check:
                orig_vt(self, thr, ext, adjacency)
                _same((self.vertex_triangle_filtering_list, self.vertex_triangle_filtering_list_offsets),
                      (va.numpy(), oa.numpy()), 'vertex-triangle filter (GPU)')
            self.vertex_triangle_filtering_list, self.vertex_triangle_filtering_list_offsets = va, oa
            return
        flat, offs = vertex_triangle(self.model.particle_count, ei64(ei), vae, vae_off, vat, vat_off,
                                     self.model.tri_indices.numpy().astype(np.int64), ext)
        if check:
            orig_vt(self, thr, ext, adjacency)
            _same((self.vertex_triangle_filtering_list, self.vertex_triangle_filtering_list_offsets), (flat, offs),
                  'vertex-triangle filter')
        self.vertex_triangle_filtering_list = wp.array(flat, dtype=wp.int32, device=self.device)
        self.vertex_triangle_filtering_list_offsets = wp.array(offs, dtype=wp.int32, device=self.device)

    def ee(self, thr, ext, adjacency):
        if thr != 2 or adjacency is None:
            return orig_ee(self, thr, ext, adjacency)
        ei, vae, vae_off, _, _ = adjacency
        G = gpu(self, ext)
        if G is not None:
            try:
                va, oa = G.edge_edge(ei, vae, vae_off, ext, self.device)
            except Exception as exc:                  # noqa: BLE001 -- any failure: the numpy builder below
                failed(self, exc)
                G = None
        if G is not None:
            if check:
                orig_ee(self, thr, ext, adjacency)
                _same((self.edge_filtering_list, self.edge_filtering_list_offsets), (va.numpy(), oa.numpy()),
                      'edge-edge filter (GPU)')
            self.edge_filtering_list, self.edge_filtering_list_offsets = va, oa
            return
        flat, offs = edge_edge(self.model.particle_count, ei64(ei), vae, vae_off, ext)
        if check:
            orig_ee(self, thr, ext, adjacency)
            _same((self.edge_filtering_list, self.edge_filtering_list_offsets), (flat, offs), 'edge-edge filter')
        self.edge_filtering_list = wp.array(flat, dtype=wp.int32, device=self.device)
        self.edge_filtering_list_offsets = wp.array(offs, dtype=wp.int32, device=self.device)

    D._build_vertex_triangle_filter, D._build_edge_edge_filter = vt, ee
    D._ac9_nring = True


def restore_fold_contacts(detector, bound, pieces, vertex_extra=None, edge_extra=None):
    """Remove mesh-neighbor exclusions across a dependent fold, preserving seam exclusions.

The folded sides can be near on the original flat topology but are independent
collision surfaces. Incident primitives remain excluded by Newton itself.
"""
    import warp as wp
    bound, pieces = np.asarray(bound, bool), np.asarray(pieces, int)
    # particles after the cloth's (the seams' Pull Round targets) are in no piece and bound to nothing (2026-11-01:
    # their rows made the arrays disagree and stopped every run with a one-layer fold and a seam pulled round)
    n_extra = max(int(detector.model.particle_count) - len(bound), 0)
    bound, pieces = np.r_[bound, np.zeros(n_extra, bool)], np.r_[pieces, -np.ones(n_extra, int)]
    tri = detector.model.tri_indices.numpy()
    edge = detector.model.edge_indices.numpy()[:, 2:4]
    report = {}
    for kind, val_attr, off_attr, n, width, extra in (
        ('vertex_triangle', 'vertex_triangle_filtering_list', 'vertex_triangle_filtering_list_offsets',
         len(bound), len(tri), vertex_extra),
        ('edge_edge', 'edge_filtering_list', 'edge_filtering_list_offsets', len(edge), len(edge), edge_extra)):
        values_array = getattr(detector, val_attr)
        offsets_array = getattr(detector, off_attr)
        values = values_array.numpy() if values_array is not None else np.zeros(0, np.int32)
        offsets = offsets_array.numpy() if offsets_array is not None else np.zeros(n + 1, np.int32)
        rows = np.repeat(np.arange(n), np.diff(offsets))
        if kind == 'vertex_triangle':
            same = (pieces[rows] >= 0) & (pieces[rows] == pieces[tri[values, 0]])
            cross = bound[rows] != bound[tri[values]].any(1)
        else:
            same = (pieces[edge[rows, 0]] >= 0) & (pieces[edge[rows, 0]] == pieces[edge[values, 0]])
            cross = bound[edge[rows]].any(1) != bound[edge[values]].any(1)
        keep = ~(same & cross)
        flat, off = _csr(rows[keep], values[keep], n, max(width, 1), extra)
        setattr(detector, val_attr, wp.array(flat, dtype=wp.int32, device=detector.device))
        setattr(detector, off_attr, wp.array(off, dtype=wp.int32, device=detector.device))
        report[kind + '_restored'] = int(len(values) - len(flat))
    return report


def unique_edges(F):
    """The triangles' edges, each once as (low, high) rows in order: what np.unique(np.sort(edges, 1), axis=0) gives,
    byte for byte, by one int64 key per edge (np.unique on rows sorts views of void: 0.11 s on 49k points, 2026-12-20)."""
    F = np.asarray(F)
    E = np.sort(np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 1)
    if not len(E):
        return E
    n = int(E.max()) + 1
    k = np.sort(E[:, 0].astype(np.int64) * n + E[:, 1])
    k = k[np.r_[True, k[1:] != k[:-1]]]             # np.unique itself took 0.19 s on 291k keys here (numpy 2.5)
    return np.stack([k // n, k % n], 1).astype(E.dtype)


def symmetrize_edge_filter(detector):
    """Make the detector's final edge-edge filter symmetric: if g is in e's row, e goes into g's row (2026-12-02).

Newton's n-ring edge filter takes out of edge e's row every edge that has an endpoint of e in ANY of its four slots,
opposite vertices too, so an edge g whose opposite vertex is e's endpoint is missing from e's row while e stays in
g's. The detector records (e, g) from e's thread only and the force goes to e's two points only (the reaction relies
on (g, e) being listed too), so such a pair pushed one side with nothing pushing back: a dress's plackets climbed
162 mm after gravity, the cloth-cloth forces summed to 3.4x the garment's weight (experiments/op_waist_gather_2026-12-02,
Fable docs/reviews/REVIEW_fable_edge_filter_symmetry_2026-12-02.md). The pairs are spoke and rim of one vertex's fan,
~5 mm apart at rest, the near neighbors the vertex-triangle filter already leaves out: both sides now skip them.
Runs on the final table (after restore_fold_contacts), so every path that reads it (Native 3, colors, Accurate) and
every filter builder (fast or Newton's) gets it. Returns {'added', 'entries', 's'} for the run log; added = the
one-sided entries found (0 when the table was symmetric)."""
    import time
    import warp as wp
    t = time.perf_counter()
    vals_a, offs_a = detector.edge_filtering_list, detector.edge_filtering_list_offsets
    if vals_a is None or offs_a is None:
        return {'added': 0, 'entries': 0, 's': 0.0}
    # the table this made last time, unchanged (the resident worker's begin runs this again on the kept detector,
    # 0.2 s on 49k points): the same answer as then. The table is only ever replaced, never written into.
    done = getattr(detector, '_ac9_symmetric', None)
    if done is not None and done[0] is vals_a and done[1] is offs_a:
        return {'added': 0, 'entries': done[2]['entries'], 's': round(time.perf_counter() - t, 4)}   # as a run again
    gpu_out = None
    if os.environ.get('AC9_NRING_GPU', '1') != '0' and str(detector.device).startswith('cuda'):
        import nring_gpu                          # the same closure on the GPU (0.43 s -> 0.02 s on a real garment)
        try:
            gpu_out = nring_gpu.symmetric(vals_a, offs_a, detector.device)
        except Exception as exc:                  # noqa: BLE001 -- any failure: the numpy closure below
            if os.environ.get('AC9_NRING_CHECK') == '1':
                raise
            detector._ac9_nring_fallback = f'{type(exc).__name__}: {exc}'[:300]
    if gpu_out is not None:
        v2, o2, added = gpu_out
        if os.environ.get('AC9_NRING_CHECK') == '1':      # a check run: the numpy closure, byte for byte
            cv, co = vals_a.numpy().astype(np.int64), offs_a.numpy().astype(np.int64)
            cn = len(co) - 1
            cr = np.repeat(np.arange(cn, dtype=np.int64), np.diff(co))
            ck = np.unique(np.r_[cr * cn + cv, cv * cn + cr])
            co2 = np.zeros(cn + 1, np.int32)
            np.cumsum(np.bincount(ck // cn, minlength=cn), out=co2[1:])
            if not (np.array_equal(v2.numpy(), (ck % cn).astype(np.int32)) and np.array_equal(o2.numpy(), co2)):
                raise RuntimeError("nring_filter: the GPU symmetric closure differs from numpy's")
        if added:
            detector.edge_filtering_list, detector.edge_filtering_list_offsets = v2, o2
        out = {'added': added, 'entries': int(v2.shape[0]), 's': round(time.perf_counter() - t, 4)}
        try:
            detector._ac9_symmetric = (detector.edge_filtering_list, detector.edge_filtering_list_offsets, dict(out))
        except AttributeError:
            pass
        return out
    vals = vals_a.numpy().astype(np.int64)
    offs = offs_a.numpy().astype(np.int64)
    n = len(offs) - 1
    rows = np.repeat(np.arange(n, dtype=np.int64), np.diff(offs))
    key = np.sort(np.r_[rows * n + vals, vals * n + rows])
    key = key[np.r_[True, key[1:] != key[:-1]]] if len(key) else key
    added = int(len(key) - len(vals))
    if added:
        out = np.zeros(n + 1, np.int32)
        np.cumsum(np.bincount(key // n, minlength=n), out=out[1:])
        detector.edge_filtering_list = wp.array((key % n).astype(np.int32), dtype=wp.int32, device=detector.device)
        detector.edge_filtering_list_offsets = wp.array(out, dtype=wp.int32, device=detector.device)
    out = {'added': added, 'entries': int(len(key)), 's': round(time.perf_counter() - t, 4)}
    try:
        detector._ac9_symmetric = (detector.edge_filtering_list, detector.edge_filtering_list_offsets, dict(out))
    except AttributeError:
        pass
    return out
