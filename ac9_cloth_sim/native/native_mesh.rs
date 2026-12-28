// SPDX-License-Identifier: GPL-3.0-or-later
// Private diagnostic C ABI. No crates and no allocations cross the ABI.
use std::{collections::BTreeMap, panic::{catch_unwind, AssertUnwindSafe}, slice};
const MAX: usize = 32_000_000;
type Cell = (i64, i64);

fn run(f: impl FnOnce() -> Result<(), i32>) -> i32 {
    match catch_unwind(AssertUnwindSafe(f)) { Ok(Ok(())) => 0, Ok(Err(c)) => c, Err(_) => -9 }
}
fn count(n: u64, width: usize) -> Result<usize, i32> {
    let n = usize::try_from(n).map_err(|_| -1)?;
    if n.checked_mul(width).filter(|x| *x <= MAX).is_none() { return Err(-1); }
    Ok(n * width)
}
unsafe fn rd<'a, T>(p: *const T, n: usize) -> Result<&'a [T], i32> {
    if n == 0 { return Ok(&[]); }
    if p.is_null() || (p as usize) % std::mem::align_of::<T>() != 0 { return Err(-1); }
    Ok(slice::from_raw_parts(p, n))
}
unsafe fn wr<'a, T>(p: *mut T, n: usize) -> Result<&'a mut [T], i32> {
    if n == 0 { return Ok(&mut []); }
    if p.is_null() || (p as usize) % std::mem::align_of::<T>() != 0 { return Err(-1); }
    Ok(slice::from_raw_parts_mut(p, n))
}
fn finite(a: &[f64]) -> Result<(), i32> {
    if a.iter().all(|v| v.is_finite()) { Ok(()) } else { Err(-2) }
}
fn cell(x: f64, gap: f64) -> Result<i64, i32> {
    let k = (x / gap).floor();
    if !k.is_finite() || k.abs() >= (1u64 << 55) as f64 { Err(-2) } else { Ok(k as i64) }
}

#[no_mangle]
pub unsafe extern "C" fn ac9_lay(c: *const f64, nc: u64, f: *const f64, nf: u64,
    gap: f64, fixed_gap: f64, out: *mut f64, capacity: u64, accepted: *mut u64) -> i32 {
    run(|| {
        let a = rd(c, count(nc, 2)?)?; let b = rd(f, count(nf, 2)?)?;
        let result = wr(out, count(capacity, 2)?)?; let number = wr(accepted, 1)?;
        number[0] = 0;
        if capacity < nc || !gap.is_finite() || gap <= 0.0 || !fixed_gap.is_finite() || fixed_gap < 0.0 { return Err(-1); }
        finite(a)?; finite(b)?;
        let mut cells: BTreeMap<Cell, Vec<(f64, f64, f64)>> = BTreeMap::new();
        let gf2 = fixed_gap * fixed_gap; let g2 = gap * gap;
        if !gf2.is_finite() || !g2.is_finite() { return Err(-2); }
        for q in b.chunks_exact(2) { cells.entry((cell(q[0], gap)?, cell(q[1], gap)?)).or_default().push((q[0], q[1], gf2)); }
        let mut n = 0;
        for q in a.chunks_exact(2) {
            let (cx, cy) = (cell(q[0], gap)?, cell(q[1], gap)?);
            let mut ok = true;
            'neighbours: for dx in -1..=1 { for dy in -1..=1 {
                if let Some(entries) = cells.get(&(cx + dx, cy + dy)) {
                    for &(x, y, limit) in entries {
                        let rx = x - q[0]; let ry = y - q[1];
                        if rx * rx + ry * ry < limit { ok = false; break 'neighbours; }
                    }
                }
            }}
            if ok { result[2*n] = q[0]; result[2*n+1] = q[1]; n += 1;
                cells.entry((cx, cy)).or_default().push((q[0], q[1], g2)); }
        }
        number[0] = n as u64; Ok(())
    })
}

#[no_mangle]
pub unsafe extern "C" fn ac9_polygon(q: *const f64, nq: u64, polygon: *const f64, np: u64,
    out: *mut u8, capacity: u64) -> i32 {
    run(|| {
        let points = rd(q, count(nq, 2)?)?; let p = rd(polygon, count(np, 2)?)?;
        let result = wr(out, count(capacity, 1)?)?;
        if capacity < nq { return Err(-1); } finite(points)?; finite(p)?;
        for (i, query) in points.chunks_exact(2).enumerate() {
            let mut hits = 0usize;
            for j in 0..np as usize {
                let k = (j + 1) % np as usize;
                let (ax, ay, bx, by) = (p[2*j], p[2*j+1], p[2*k], p[2*k+1]);
                // Keep the original separate multiply/divide/add order, no mul_add.
                let xint = ax + ((query[1] - ay) * (bx - ax)) / (by - ay);
                if ((ay > query[1]) != (by > query[1])) && query[0] < xint { hits += 1; }
            }
            result[i] = (hits % 2 == 1) as u8;
        }
        Ok(())
    })
}

#[no_mangle]
pub unsafe extern "C" fn ac9_pairs(p: *const f64, n: u64, radius: f64,
    out_i: *mut i64, out_j: *mut i64, capacity: u64, required: *mut u64) -> i32 {
    run(|| {
        let a = rd(p, count(n, 2)?)?;
        let left = wr(out_i, count(capacity, 1)?)?; let right = wr(out_j, count(capacity, 1)?)?;
        let size = wr(required, 1)?; size[0] = 0;
        if !radius.is_finite() || radius <= 0.0 || !(radius*radius).is_finite() { return Err(-1); }
        finite(a)?;
        if n < 2 { return Ok(()); }
        let mut coords = Vec::with_capacity(n as usize);
        let (mut min_x, mut min_y) = (i64::MAX, i64::MAX);
        for q in a.chunks_exact(2) { let xy = (cell(q[0], radius)?, cell(q[1], radius)?);
            min_x = min_x.min(xy.0); min_y = min_y.min(xy.1); coords.push(xy); }
        let mut cells: BTreeMap<Cell, Vec<usize>> = BTreeMap::new();
        let mut max_y = 0;
        for (i, xy) in coords.iter_mut().enumerate() { xy.0 -= min_x; xy.1 -= min_y;
            max_y = max_y.max(xy.1); cells.entry(*xy).or_default().push(i); }
        let k = max_y.checked_add(3).ok_or(-2)?;
        if coords.iter().any(|&(x,y)| x.checked_mul(k).and_then(|v| v.checked_add(y)).is_none()) { return Err(-2); }
        let mut found = 0usize;
        // NumPy _pairs concatenates dx,dy blocks; each block traverses i ascending,
        // then the stable-key j order (equal-cell j ascending).
        for dx in -1..=1 { for dy in -1..=1 {
            for (i, &(x,y)) in coords.iter().enumerate() {
                // Linear keys intentionally permit y wrapping just like the original.
                let query = (x*k+y).checked_add(dx*k+dy).ok_or(-2)?;
                if query < 0 { continue; }
                let target = (query/k, query%k);
                if let Some(js) = cells.get(&target) { for &j in js {
                    if i >= j { continue; }
                    let rx = a[2*i] - a[2*j]; let ry = a[2*i+1] - a[2*j+1];
                    if rx*rx+ry*ry < radius*radius {
                        if found < capacity as usize { left[found] = i as i64; right[found] = j as i64; }
                        found += 1;
                        if found > MAX { return Err(-3); }
                    }
                }}
            }
        }}
        size[0] = found as u64;
        if found > capacity as usize { return Err(1); }
        Ok(())
    })
}

#[no_mangle]
pub unsafe extern "C" fn ac9_accumulate(i: *const i64, j: *const i64, u: *const f64,
    pairs: u64, n: u64, out: *mut f64, capacity: u64) -> i32 {
    run(|| {
        let ii = rd(i, count(pairs, 1)?)?; let jj = rd(j, count(pairs, 1)?)?;
        let uu = rd(u, count(pairs, 2)?)?; let result = wr(out, count(capacity, 2)?)?;
        if capacity != n || ii.iter().chain(jj).any(|&v| v < 0 || v as u64 >= n) { return Err(-1); }
        finite(uu)?; result.fill(0.0);
        for t in 0..pairs as usize { let v = ii[t] as usize; result[2*v] += uu[2*t]; result[2*v+1] += uu[2*t+1]; }
        for t in 0..pairs as usize { let v = jj[t] as usize; result[2*v] += -uu[2*t]; result[2*v+1] += -uu[2*t+1]; }
        finite(result)?; Ok(())
    })
}

#[no_mangle]
pub unsafe extern "C" fn ac9_segments(q: *const f64, nq: u64,
    a: *const f64, d: *const f64, ll: *const f64, ns: u64,
    origin: *const f64, c: f64, k: i64,
    segments: *const i64, keys: *const i64, entries: u64,
    out: *mut f64, capacity: u64) -> i32 {
    run(|| {
        let queries = rd(q, count(nq, 2)?)?;
        let starts = rd(a, count(ns, 2)?)?; let delta = rd(d, count(ns, 2)?)?;
        let lengths = rd(ll, count(ns, 1)?)?; let o = rd(origin, 2)?;
        let ids = rd(segments, count(entries, 1)?)?; let sorted = rd(keys, count(entries, 1)?)?;
        let result = wr(out, count(capacity, 1)?)?;
        if capacity != nq || k < 4 || !c.is_finite() || c <= 0.0
            || lengths.iter().any(|&v| v <= 0.0)
            || ids.iter().any(|&v| v < 0 || v as u64 >= ns)
            || sorted.windows(2).any(|w| w[0] > w[1]) { return Err(-1); }
        for values in [queries, starts, delta, lengths, o] { finite(values)?; }
        seg_query(queries, starts, delta, lengths, o, c, k, ids, sorted, result)
    })
}

fn seg_query(queries: &[f64], starts: &[f64], delta: &[f64], lengths: &[f64], o: &[f64], c: f64, k: i64,
    ids: &[i64], sorted: &[i64], result: &mut [f64]) -> Result<(), i32> {
    let nq = queries.len() / 2;
        result.fill(c);
        let mut qc = Vec::with_capacity(nq);
        for point in queries.chunks_exact(2) {
            let x = cell(point[0]-o[0], c)?.checked_add(1).ok_or(-2)?;
            let y = cell(point[1]-o[1], c)?.checked_add(1).ok_or(-2)?;
            qc.push((x,y));
        }
        for dx in -1i64..=1 { for dy in -1i64..=1 {
            for (i, &(x,y)) in qc.iter().enumerate() {
                if y < 0 || y > k-2 || x < 0 { continue; }
                let key = x.checked_mul(k).and_then(|v| v.checked_add(y))
                    .and_then(|v| dx.checked_mul(k).and_then(|offset| v.checked_add(offset)))
                    .and_then(|v| v.checked_add(dy)).ok_or(-2)?;
                let lo = sorted.partition_point(|&v| v < key);
                let hi = sorted.partition_point(|&v| v <= key);
                for &id in &ids[lo..hi] {
                    let j = id as usize;
                    let tx = (queries[2*i]-starts[2*j])*delta[2*j];
                    let ty = (queries[2*i+1]-starts[2*j+1])*delta[2*j+1];
                    let raw_t = (tx+ty)/lengths[j];
                    if !raw_t.is_finite() { return Err(-2); }
                    let t = raw_t.clamp(0.0,1.0);
                    let vx = (starts[2*j]+t*delta[2*j])-queries[2*i];
                    let vy = (starts[2*j+1]+t*delta[2*j+1])-queries[2*i+1];
                    let distance = (vx*vx+vy*vy).sqrt();
                    if !distance.is_finite() { return Err(-2); }
                    if distance < result[i] { result[i] = distance; }
                }
            }
        }}
    Ok(())
}

extern "C" { fn pow(x: f64, y: f64) -> f64; }

/// Up to 8 steps of pattern_build._relax between two pair measures, the same operations in the same order
/// (the force r^3 through the C runtime's pow, as numpy's power; no fused multiply-add).
#[no_mangle]
pub unsafe extern "C" fn ac9_relax_block(fixed: *const f64, nf: u64, current: *mut f64, ng: u64,
    i: *const i64, j: *const i64, pairs: u64, dm: *const f64,
    h: f64, dt: f64, steps: u64,
    a: *const f64, d: *const f64, ll: *const f64, ns: u64,
    origin: *const f64, c: f64, k: i64, segments: *const i64, keys: *const i64, entries: u64) -> i32 {
    run(|| {
        let fx = rd(fixed, count(nf, 2)?)?; let vg = wr(current, count(ng, 2)?)?;
        let ii = rd(i, count(pairs, 1)?)?; let jj = rd(j, count(pairs, 1)?)?;
        let dmv = rd(dm, count(ng, 1)?)?;
        let starts = rd(a, count(ns, 2)?)?; let delta = rd(d, count(ns, 2)?)?;
        let lengths = rd(ll, count(ns, 1)?)?; let o = rd(origin, 2)?;
        let ids = rd(segments, count(entries, 1)?)?; let sorted = rd(keys, count(entries, 1)?)?;
        let n = (nf + ng) as usize; let nf = nf as usize; let ng = ng as usize;
        if steps > 8 || !h.is_finite() || h <= 0.0 || k < 4 || !c.is_finite() || c <= 0.0
            || ii.iter().chain(jj).any(|&v| v < 0 || v as usize >= n)
            || ids.iter().any(|&v| v < 0 || v as u64 >= ns)
            || sorted.windows(2).any(|w| w[0] > w[1]) { return Err(-1); }
        for values in [fx, &*vg, dmv, starts, delta, lengths, o] { finite(values)?; }
        let three = std::hint::black_box(3.0f64);
        let hstep = dt * h; let cap = 0.25 * h; let quarter = 0.25 * h; let near = 0.55 * h; let half = 0.5 * h;
        let mut p = vec![0.0f64; 2 * n];
        let mut force = vec![0.0f64; 2 * n];
        let mut u = vec![0.0f64; 2 * ii.len()];
        let mut newp = vec![0.0f64; 2 * ng];
        for s in 0..steps as usize {
            p[..2 * nf].copy_from_slice(fx); p[2 * nf..].copy_from_slice(vg);
            for t in 0..ii.len() {
                let (x, y) = (ii[t] as usize, jj[t] as usize);
                let dx = p[2 * x] - p[2 * y]; let dy = p[2 * x + 1] - p[2 * y + 1];
                let dist = (dx * dx + dy * dy).sqrt().max(1e-9);
                let r = dist / h;
                let f = if r < 1.5 { 1.25 * pow(r, three) - 2.375 * (r * r) + 1.125 } else { 0.0 };
                u[2 * t] = dx / dist * f; u[2 * t + 1] = dy / dist * f;
            }
            force.fill(0.0);
            for t in 0..ii.len() { let v = ii[t] as usize; force[2 * v] += u[2 * t]; force[2 * v + 1] += u[2 * t + 1]; }
            for t in 0..jj.len() { let v = jj[t] as usize; force[2 * v] += -u[2 * t]; force[2 * v + 1] += -u[2 * t + 1]; }
            let mut risky = Vec::new();
            let limit = quarter * ((s % 8 + 1) as f64);
            for g in 0..ng {
                let mut sx = hstep * force[2 * (nf + g)]; let mut sy = hstep * force[2 * (nf + g) + 1];
                let sn = (sx * sx + sy * sy).sqrt();
                let scale = sn.min(cap) / sn.max(1e-12);
                sx *= scale; sy *= scale;
                newp[2 * g] = vg[2 * g] + sx; newp[2 * g + 1] = vg[2 * g + 1] + sy;
                if dmv[g] - limit < near { risky.push(g); }
            }
            if !risky.is_empty() {
                let mut qn = Vec::with_capacity(2 * risky.len()); let mut qo = Vec::with_capacity(2 * risky.len());
                for &g in &risky { qn.extend_from_slice(&newp[2 * g..2 * g + 2]); qo.extend_from_slice(&vg[2 * g..2 * g + 2]); }
                let mut dn = vec![0.0f64; risky.len()]; let mut dold = vec![0.0f64; risky.len()];
                seg_query(&qn, starts, delta, lengths, o, c, k, ids, sorted, &mut dn)?;
                seg_query(&qo, starts, delta, lengths, o, c, k, ids, sorted, &mut dold)?;
                let mut keep = vec![true; ng];
                for (m, &g) in risky.iter().enumerate() { keep[g] = dn[m] >= half.min(dold[m]) - 1e-9; }
                for g in 0..ng { if keep[g] { vg[2 * g] = newp[2 * g]; vg[2 * g + 1] = newp[2 * g + 1]; } }
            } else {
                vg.copy_from_slice(&newp);
            }
        }
        Ok(())
    })
}

#[no_mangle]
pub unsafe extern "C" fn ac9_unique_edges(input: *const u64, n: u64,
    out_keys: *mut u64, out_counts: *mut u64, capacity: u64, used: *mut u64) -> i32 {
    run(|| {
        let packed = rd(input, count(n, 1)?)?;
        let keys = wr(out_keys, count(capacity, 1)?)?;
        let counts = wr(out_counts, count(capacity, 1)?)?;
        let size = wr(used, 1)?; size[0] = 0;
        if packed.iter().any(|&v| (v >> 32) > (v & 0xffff_ffff)) { return Err(-1); }
        let mut sorted = packed.to_vec();
        sorted.sort_unstable();
        let unique = sorted.iter().enumerate()
            .filter(|&(i,v)| i == 0 || *v != sorted[i-1]).count();
        size[0] = unique as u64;
        if unique > capacity as usize { return Err(1); }
        let mut cursor = 0usize;
        for (i,&value) in sorted.iter().enumerate() {
            if i == 0 || value != sorted[i-1] {
                keys[cursor] = value; counts[cursor] = 1; cursor += 1;
            } else {
                counts[cursor-1] = counts[cursor-1].checked_add(1).ok_or(-2)?;
            }
        }
        Ok(())
    })
}
