# SPDX-License-Identifier: GPL-3.0-or-later
"""The self-contact n-ring filters (threshold 2) and the edge filter's symmetric closure, made on the GPU.

The same tables as nring_filter's numpy builders (and so Newton 1.6.0's): per row the sorted ids without repeats,
int32 values and offsets. On a real garment (49 591 particles, 148 218 edges) the numpy builders took 0.26 s
(vertex-triangle) + 0.69 s (edge-edge) + 0.43 s (the symmetric closure) of every model build
(experiments/claude_start_resume_2026-12-20). Here each table is: count the candidates of every row (a kernel), write
them as int64 keys row * width + id (a second kernel), radix-sort the keys, keep the first of each run. Repeats in the
candidates are harmless: the sort and the run test drop them, as np.unique does.

The rows are read straight from Newton's MeshAdjacency arrays (interleaved (id, slot) CSR): a vertex's one-ring is the
other endpoint of every collision edge it is an endpoint of (slot 2 or 3), as nring_filter._edge_one_ring makes it.
"""
import numpy as np
import warp as wp


@wp.func
def _other(ei: wp.array2d(dtype=wp.int32), f: int, slot: int):
    if slot == 2:
        return ei[f, 3]
    return ei[f, 2]


@wp.kernel
def _vt_rows(ei: wp.array2d(dtype=wp.int32), vae: wp.array(dtype=wp.int32), vae_off: wp.array(dtype=wp.int32),
             vat: wp.array(dtype=wp.int32), vat_off: wp.array(dtype=wp.int32), tri: wp.array2d(dtype=wp.int32),
             width: wp.int64, pos: wp.array(dtype=wp.int32), count: wp.array(dtype=wp.int32),
             keys: wp.array(dtype=wp.int64), write: int):
    v = wp.tid()
    n = int(0)
    at = int(0)
    if write != 0:
        at = pos[v]
    for j in range(vae_off[v], vae_off[v + 1], 2):
        slot = vae[j + 1]
        if slot < 2:
            continue
        x = _other(ei, vae[j], slot)
        if x == v or x < 0:
            continue
        for k in range(vat_off[x], vat_off[x + 1], 2):
            t = vat[k]
            if tri[t, 0] != v and tri[t, 1] != v and tri[t, 2] != v:
                if write != 0:
                    keys[at + n] = wp.int64(v) * width + wp.int64(t)
                n += 1
    if write == 0:
        count[v] = n


@wp.kernel
def _ee_rows(ei: wp.array2d(dtype=wp.int32), vae: wp.array(dtype=wp.int32), vae_off: wp.array(dtype=wp.int32),
             width: wp.int64, pos: wp.array(dtype=wp.int32), count: wp.array(dtype=wp.int32),
             keys: wp.array(dtype=wp.int64), write: int):
    e = wp.tid()
    a = ei[e, 2]
    b = ei[e, 3]
    n = int(0)
    at = int(0)
    if write != 0:
        at = pos[e]
    for side in range(2):
        v = a
        if side == 1:
            v = b
        for j in range(vae_off[v], vae_off[v + 1], 2):
            slot = vae[j + 1]
            if slot < 2:
                continue
            x = _other(ei, vae[j], slot)
            if x == a or x == b or x < 0:
                continue
            for k in range(vae_off[x], vae_off[x + 1], 2):
                if vae[k + 1] < 2:
                    continue
                g = vae[k]
                ok = True
                for c in range(4):
                    if ei[g, c] == a or ei[g, c] == b:
                        ok = False
                if ok:
                    if write != 0:
                        keys[at + n] = wp.int64(e) * width + wp.int64(g)
                    n += 1
    if write == 0:
        count[e] = n


@wp.kernel
def _put(rows: wp.array(dtype=wp.int64), vals: wp.array(dtype=wp.int64), width: wp.int64, base: int,
         keys: wp.array(dtype=wp.int64)):
    i = wp.tid()
    keys[base + i] = rows[i] * width + vals[i]


@wp.kernel
def _both_ways(vals: wp.array(dtype=wp.int32), offs: wp.array(dtype=wp.int32), n: wp.int64, total: int,
               keys: wp.array(dtype=wp.int64)):
    r = wp.tid()
    for j in range(offs[r], offs[r + 1]):
        keys[j] = wp.int64(r) * n + wp.int64(vals[j])
        keys[total + j] = wp.int64(vals[j]) * n + wp.int64(r)


@wp.kernel
def _first_of_run(keys: wp.array(dtype=wp.int64), flag: wp.array(dtype=wp.int32)):
    i = wp.tid()
    if i == 0 or keys[i] != keys[i - 1]:
        flag[i] = 1
    else:
        flag[i] = 0


@wp.kernel
def _table(keys: wp.array(dtype=wp.int64), flag: wp.array(dtype=wp.int32), at: wp.array(dtype=wp.int32),
           width: wp.int64, vals: wp.array(dtype=wp.int32), per_row: wp.array(dtype=wp.int32)):
    i = wp.tid()
    if flag[i] != 0:
        vals[at[i]] = wp.int32(keys[i] % width)
        wp.atomic_add(per_row, int(keys[i] / width), 1)


@wp.kernel
def _offsets(scan: wp.array(dtype=wp.int32), offs: wp.array(dtype=wp.int32)):
    r = wp.tid()
    offs[r + 1] = scan[r]


def _last(a):
    return int(a[a.shape[0] - 1:].numpy()[0])


INT32_MAX = 2 ** 31 - 1


def _fits(total):
    """The counts are scanned in int32 (warp's array_scan): a total past int32 would wrap and corrupt the table
    silently, so it is refused here (the caller falls back to numpy)."""
    if total > INT32_MAX:
        raise OverflowError(f'nring_gpu: {total} entries do not fit an int32 scan')


def _sorted_table(keys, count, n_rows, width, device):
    """keys[:count] (an int64 array of 2 * count) as the sorted table without repeats: (vals, offs) int32 arrays."""
    if count == 0:
        return wp.zeros(0, dtype=wp.int32, device=device), wp.zeros(n_rows + 1, dtype=wp.int32, device=device)
    dummy = wp.empty(2 * count, dtype=wp.int32, device=device)
    end_bit = max(int(n_rows * width - 1).bit_length(), 1)
    wp.utils.radix_sort_pairs(keys, dummy, count, 0, end_bit)
    flag = wp.empty(count, dtype=wp.int32, device=device)
    wp.launch(_first_of_run, dim=count, inputs=[keys, flag], device=device)
    at = wp.empty(count, dtype=wp.int32, device=device)
    wp.utils.array_scan(flag, at, inclusive=False)
    n_out = _last(at) + _last(flag)
    vals = wp.empty(n_out, dtype=wp.int32, device=device)
    per_row = wp.zeros(n_rows, dtype=wp.int32, device=device)
    wp.launch(_table, dim=count, inputs=[keys, flag, at, wp.int64(width), vals, per_row], device=device)
    scan = wp.empty(n_rows, dtype=wp.int32, device=device)
    wp.utils.array_scan(per_row, scan, inclusive=True)
    offs = wp.zeros(n_rows + 1, dtype=wp.int32, device=device)
    wp.launch(_offsets, dim=n_rows, inputs=[scan, offs], device=device)
    return vals, offs


def _extra_arrays(extra):
    """An external {row: ids} map (nring_filter's ext) as int64 row and id arrays."""
    import itertools
    if not extra:
        return None
    counts = np.fromiter(map(len, extra.values()), np.int64, count=len(extra))
    rows = np.repeat(np.fromiter(extra, np.int64, count=len(extra)), counts)
    vals = np.fromiter(itertools.chain.from_iterable(extra.values()), np.int64, count=int(counts.sum()))
    return rows, vals


def _rows_table(kernel, inputs, n_rows, width, extra, device):
    count = wp.empty(n_rows, dtype=wp.int32, device=device)
    pos = wp.empty(n_rows, dtype=wp.int32, device=device)
    none = wp.empty(1, dtype=wp.int64, device=device)
    wp.launch(kernel, dim=n_rows, inputs=inputs + [wp.int64(width), pos, count, none, 0], device=device)
    cand = int(count.numpy().astype(np.int64).sum())         # in int64 on the host, before any int32 scan
    ext = _extra_arrays(extra)
    n_ext = len(ext[0]) if ext is not None else 0
    total = cand + n_ext
    _fits(2 * total)                                           # the sort's buffer holds twice the keys
    wp.utils.array_scan(count, pos, inclusive=False)
    keys = wp.empty(max(2 * total, 2), dtype=wp.int64, device=device)
    wp.launch(kernel, dim=n_rows, inputs=inputs + [wp.int64(width), pos, count, keys, 1], device=device)
    if n_ext:
        wp.launch(_put, dim=n_ext, inputs=[wp.array(ext[0], dtype=wp.int64, device=device),
                                           wp.array(ext[1], dtype=wp.int64, device=device),
                                           wp.int64(width), cand, keys], device=device)
    return _sorted_table(keys, total, n_rows, width, device)


def _dev(a, device, dtype=wp.int32):
    return wp.array(np.ascontiguousarray(np.asarray(a), dtype=np.int32), dtype=dtype, device=device)


def vertex_triangle(P, ei, vae, vae_off, vat, vat_off, tri, extra, device):
    """Threshold 2 vertex-triangle filter as (vals, offs) warp int32 arrays on device."""
    T = len(tri)
    inputs = [wp.array(np.ascontiguousarray(ei, np.int32), dtype=wp.int32, ndim=2, device=device),
              _dev(vae, device), _dev(vae_off, device), _dev(vat, device), _dev(vat_off, device),
              wp.array(np.ascontiguousarray(tri, np.int32), dtype=wp.int32, ndim=2, device=device)]
    return _rows_table(_vt_rows, inputs, P, max(T, 1), extra, device)


def edge_edge(ei, vae, vae_off, extra, device):
    """Threshold 2 edge-edge filter as (vals, offs) warp int32 arrays on device."""
    E = len(ei)
    inputs = [wp.array(np.ascontiguousarray(ei, np.int32), dtype=wp.int32, ndim=2, device=device),
              _dev(vae, device), _dev(vae_off, device)]
    return _rows_table(_ee_rows, inputs, E, max(E, 1), extra, device)


def symmetric(vals, offs, device):
    """The symmetric closure of a square table (n rows, ids < n): (vals, offs, added)."""
    n = offs.shape[0] - 1
    total = vals.shape[0]
    if total == 0 or n == 0:
        return vals, offs, 0
    _fits(4 * total)
    keys = wp.empty(4 * total, dtype=wp.int64, device=device)
    wp.launch(_both_ways, dim=n, inputs=[vals, offs, wp.int64(n), total, keys], device=device)
    v2, o2 = _sorted_table(keys, 2 * total, n, n, device)
    return v2, o2, int(v2.shape[0] - total)
