# SPDX-License-Identifier: GPL-3.0-or-later
"""The mesher's inner loops (_lay, points_in_polygon, _pairs, the force sum in _relax and its 8-step block, the
segment index queries) through a native library when AC9_NATIVE_MESH_DLL names one: the same bits as the Python
(checked on a real garment, 54 arrays over 4 edits; any input it does not take, or any error, falls back to the
Python). The add-on ships one for Windows x64, native/ac9_mesh.dll built from native/native_mesh.rs
(tools/build_native_mesh.py, its hashes in native/BUILD.json), named by default in a Blender with a window
(speed_switches.py; user 2026-12-22, DECISIONS cloth-sim-native-mesh-dll-ship-2026-12-22). On a 49k-point garment
at 6 mm an edit's mesh 1.24-2.08 s -> 0.54-0.77 s."""
import ctypes as C
import time
import types
from pathlib import Path
import numpy as np


class NativeRejected(RuntimeError):
    pass


SHIPPED_KERNELS = ('lay', 'polygon', 'pairs', 'relax', 'segments')
DLL_NAME = 'ac9_mesh.dll'


SHIPPED = 'shipped'              # AC9_NATIVE_MESH_DLL=shipped: the add-on's own DLL, found by each process itself


def shipped_dll():
    """The add-on's own DLL (native/ac9_mesh.dll) or None when this copy has none."""
    p = Path(__file__).resolve().parents[1] / 'native' / DLL_NAME
    return str(p) if p.is_file() else None


def loadable_copy(path):
    """A copy of the DLL outside the add-on's folder, named by its sha256, to load in its place. Windows keeps a
    loaded DLL locked until the process ends: loaded from the add-on's folder it would stop an update or a removal of
    the add-on while Blender (or a helper Blender) runs. The same DLL is copied once; a new one gets its own folder."""
    import hashlib, os, shutil, tempfile
    data = Path(path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    dest = Path(tempfile.gettempdir()) / 'ac9_cloth_sim_native' / digest[:16] / DLL_NAME
    if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == digest:
        return str(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(f'{DLL_NAME}.{os.getpid()}.part')
    shutil.copyfile(path, part)
    try:
        os.replace(part, dest)              # another process may have put the same bytes there first
    except OSError:
        part.unlink(missing_ok=True)
    if hashlib.sha256(dest.read_bytes()).hexdigest() != digest:
        raise NativeRejected('the copy of the DLL differs')
    return str(dest)


def chosen_dll(value):
    """The DLL to load for AC9_NATIVE_MESH_DLL's value: None for unset, '' or '0' (the Python mesher); for 'shipped'
    a copy of the add-on's own (None when this copy has none); else the path given (development)."""
    if value in (None, '', '0'):
        return None
    if value == SHIPPED:
        own = shipped_dll()
        return loadable_copy(own) if own else None
    return value


class Events(list):
    """The calls' records (kind, time, fallback): the install's first, then the last KEEP calls. Every mesh of a
    session adds some hundreds; kept whole, a long session would grow without end."""
    KEEP = 4000

    def append(self, item):
        super().append(item)
        if len(self) > 2 * self.KEEP:
            head = [e for e in self[:64] if e.get('kind') in ('install', 'relax_block_check')]
            self[:] = head + self[-self.KEEP:]


def install(module, dll_path, *, kernels=('lay', 'polygon', 'pairs', 'relax')):
    """Return (restore, events). Use restore in caller's finally block.

    Formula/norm/step stay NumPy. Rust handles pair enumeration and ordered
    scatter addition; cancellation is checked at the original 8-step boundaries.
    DLL build must use panic=unwind; callers retain buffers for every ABI call.
    """
    chosen = set(kernels)
    if chosen - {'lay','polygon','pairs','relax','segments'}:
        raise ValueError('Unknown kernel')
    originals = {n:getattr(module,n) for n in ('_lay','points_in_polygon','_pairs','_relax','seg_index')}
    # Function objects retain their defining globals, so calling the saved
    # _relax alone would still dispatch to the installed Rust _pairs. Clone
    # only its namespace; never temporarily mutate the shared module globals.
    original_relax = originals['_relax']
    fallback_globals = dict(original_relax.__globals__)
    fallback_globals.update(originals)
    fallback_relax = types.FunctionType(original_relax.__code__, fallback_globals,
                                        original_relax.__name__, original_relax.__defaults__,
                                        original_relax.__closure__)
    fallback_relax.__kwdefaults__ = (None if original_relax.__kwdefaults__ is None
                                    else dict(original_relax.__kwdefaults__))
    events = Events()
    lib = C.CDLL(str(Path(dll_path).resolve()))
    pd, pi, pb = C.POINTER(C.c_double), C.POINTER(C.c_int64), C.POINTER(C.c_uint8)
    pu, u64 = C.POINTER(C.c_uint64), C.c_uint64
    lib.ac9_lay.argtypes = [pd,u64,pd,u64,C.c_double,C.c_double,pd,u64,pu]
    lib.ac9_polygon.argtypes = [pd,u64,pd,u64,pb,u64]
    lib.ac9_pairs.argtypes = [pd,u64,C.c_double,pi,pi,u64,pu]
    lib.ac9_accumulate.argtypes = [pi,pi,pd,u64,u64,pd,u64]
    for name in ('ac9_lay','ac9_polygon','ac9_pairs','ac9_accumulate'):
        getattr(lib,name).restype = C.c_int32
    # Keep v1 DLLs usable when the optional extension is not selected.
    if 'segments' in chosen:
        lib.ac9_segments.argtypes = [pd,u64,pd,pd,pd,u64,pd,C.c_double,C.c_int64,pi,pi,u64,pd,u64]
        lib.ac9_segments.restype = C.c_int32
    # the relax block (8 steps between two pair measures in one call): a DLL that has it, with the segment queries
    has_block = 'relax' in chosen and 'segments' in chosen and hasattr(lib, 'ac9_relax_block')
    if has_block:
        lib.ac9_relax_block.argtypes = [pd,u64,pd,u64,pi,pi,u64,pd,C.c_double,C.c_double,u64,
                                        pd,pd,pd,u64,pd,C.c_double,C.c_int64,pi,pi,u64]
        lib.ac9_relax_block.restype = C.c_int32

    def ptr(a, dtype):
        return a.ctypes.data_as(dtype)

    def xy(a):
        a = np.asarray(a)
        if a.dtype != np.float64 or a.ndim != 2 or a.shape[1] != 2:
            raise NativeRejected('Expected float64 (N,2)')
        if not np.isfinite(a).all() or a.size > 32_000_000:
            raise NativeRejected('Nonfinite or oversized coordinates')
        return np.ascontiguousarray(a)

    def checked(code):
        if code != 0:
            raise NativeRejected('Rust status %d' % code)

    def invoke(kind, function, counts):
        start = time.perf_counter_ns()
        try:
            value = function()
        except NativeRejected as exc:
            events.append(dict(kind=kind,elapsed_ns=time.perf_counter_ns()-start,
                               fallback=True,reason=str(exc),**counts))
            raise
        events.append(dict(kind=kind,elapsed_ns=time.perf_counter_ns()-start,
                           fallback=False,**counts))
        return value

    def lay(cand, fixed, gap, gap_fixed=None):
        def compute():
            a,b = xy(cand),xy(fixed)
            out = np.empty_like(a); accepted = C.c_uint64()
            checked(lib.ac9_lay(ptr(a,pd),len(a),ptr(b,pd),len(b),gap,
                                gap if gap_fixed is None else gap_fixed,
                                ptr(out,pd),len(out),C.byref(accepted)))
            if accepted.value > len(out): raise NativeRejected('Invalid accepted count')
            return out[:accepted.value].copy()
        try:
            value = invoke('lay',compute,dict(candidates=len(cand),fixed=len(fixed)))
            events[-1]['accepted'] = len(value)
            return value
        except NativeRejected:
            return originals['_lay'](cand,fixed,gap,gap_fixed)

    def polygon(Q,P):
        def compute():
            a,b = xy(Q),xy(P); out = np.empty(len(a),np.uint8)
            checked(lib.ac9_polygon(ptr(a,pd),len(a),ptr(b,pd),len(b),ptr(out,pb),len(out)))
            return out.astype(bool)
        try:
            return invoke('polygon',compute,dict(points=len(Q),vertices=len(P)))
        except NativeRejected:
            return originals['points_in_polygon'](Q,P)

    def native_pairs(P,r):
        a = xy(P); capacity = min(max(len(a)*32,1),16_000_000)
        for attempt in range(2):
            left = np.empty(capacity,np.int64); right = np.empty(capacity,np.int64)
            required = C.c_uint64()
            code = lib.ac9_pairs(ptr(a,pd),len(a),r,ptr(left,pi),ptr(right,pi),capacity,C.byref(required))
            if code == 1 and attempt == 0 and required.value <= 16_000_000:
                capacity = required.value
                continue
            checked(code)
            if required.value > capacity: raise NativeRejected('Pair capacity invalid')
            return left[:required.value].copy(),right[:required.value].copy()
        raise NativeRejected('Pair capacity exhausted')

    def pairs(P,r):
        try:
            value = invoke('pairs',lambda:native_pairs(P,r),dict(points=len(P)))
            events[-1]['pairs'] = len(value[0])
            return value
        except NativeRejected:
            return originals['_pairs'](P,r)

    def accumulated(I,J,u,n):
        def compute():
            ii,jj = np.ascontiguousarray(I),np.ascontiguousarray(J)
            uu = xy(u)
            if ii.dtype != np.int64 or jj.dtype != np.int64 or ii.ndim != 1 or jj.shape != ii.shape or len(uu) != len(ii):
                raise NativeRejected('Pair/force layout mismatch')
            out = np.empty((n,2),np.float64)
            checked(lib.ac9_accumulate(ptr(ii,pi),ptr(jj,pi),ptr(uu,pd),len(ii),n,ptr(out,pd),n))
            return out
        return invoke('accumulate',compute,dict(pairs=len(I),points=n))

    def closure_values(function):
        if not isinstance(function,types.FunctionType):
            raise NativeRejected('Unsupported segment query function')
        return dict(zip(function.__code__.co_freevars,
                        (cell.cell_contents for cell in (function.__closure__ or ()))))

    def segments(A,B,rmax):
        # The original factory still builds its own exact stable index. Only its
        # query closure is replaced; do not independently regenerate the keys.
        started = time.perf_counter_ns()
        reference = originals['seg_index'](A,B,rmax)
        try:
            outer = closure_values(reference)
            if '_query' not in outer:
                if np.asarray(A).size != 0:
                    raise NativeRejected('Segment query closure unavailable')
                events.append(dict(kind='segments_factory',fallback=False,empty=True,
                                   elapsed_ns=time.perf_counter_ns()-started))
                return reference
            values = closure_values(outer['_query'])
            if not {'A','D','ll','o0','K','segs','keys'} <= values.keys() or 'c' not in outer:
                raise NativeRejected('Segment query closure contract mismatch')
            aa,dd = xy(values['A']),xy(values['D'])
            lengths = np.ascontiguousarray(values['ll'])
            origin = np.ascontiguousarray(values['o0'])
            ids = np.ascontiguousarray(values['segs'])
            keys = np.ascontiguousarray(values['keys'])
            if (dd.shape != aa.shape or lengths.dtype != np.float64 or lengths.shape != (len(aa),)
                or origin.dtype != np.float64 or origin.shape != (2,)
                or ids.dtype != np.int64 or keys.dtype != np.int64 or ids.ndim != 1
                or keys.shape != ids.shape or ids.size > 32_000_000):
                raise NativeRejected('Segment index dtype or shape mismatch')
            radius,key_width = float(outer['c']),int(values['K'])
        except NativeRejected as exc:
            events.append(dict(kind='segments_factory',fallback=True,reason=str(exc),
                               elapsed_ns=time.perf_counter_ns()-started))
            return reference
        events.append(dict(kind='segments_factory',fallback=False,segments=len(aa),entries=len(ids),
                           elapsed_ns=time.perf_counter_ns()-started))
        def query(Q):
            def compute():
                points = xy(Q); out = np.empty(len(points),np.float64)
                checked(lib.ac9_segments(ptr(points,pd),len(points),ptr(aa,pd),ptr(dd,pd),ptr(lengths,pd),
                                        len(aa),ptr(origin,pd),radius,key_width,ptr(ids,pi),ptr(keys,pi),
                                        len(ids),ptr(out,pd),len(out)))
                return out
            try:
                return invoke('segments',compute,dict(points=len(Q),segments=len(aa),entries=len(ids)))
            except NativeRejected:
                return reference(Q)
        query.native_index = (aa, dd, lengths, origin, radius, key_width, ids, keys)
        return query

    def relax(Vfix,Vg,h,feat,iters=None,dt=None):
        iterations = module.RELAX_ITERS if iters is None else iters
        delta = module.RELAX_DT if dt is None else dt
        started = time.perf_counter_ns()
        try:
            fixed,current = xy(Vfix),xy(Vg)
            if len(current) == 0 or iterations <= 0:
                events.append(dict(kind='relax',fallback=False,iterations=0,points=len(Vg),
                                   elapsed_ns=time.perf_counter_ns()-started))
                return Vg
            nf = len(fixed)
            feat_q = module.seg_index(feat[0],feat[1],3.0*h)
            near_q = module.seg_index(feat[0],feat[1],0.5*h)
            index = getattr(near_q, 'native_index', None) if has_block else None
            if index is not None:
                current = np.array(current, np.float64, order='C')
                aa, dd, lengths, origin, radius, key_width, ids, keys = index
                for it in range(0, iterations, 8):
                    module._check_stop()  # Stopped deliberately propagates.
                    P = np.vstack([fixed,current])
                    I,J = module._pairs(P,2.0*h)
                    I = np.ascontiguousarray(I, np.int64); J = np.ascontiguousarray(J, np.int64)
                    Dm = np.ascontiguousarray(feat_q(current), np.float64)
                    steps = min(8, iterations - it)
                    def block():
                        checked(lib.ac9_relax_block(ptr(fixed,pd),nf,ptr(current,pd),len(current),
                                                    ptr(I,pi),ptr(J,pi),len(I),ptr(Dm,pd),float(h),float(delta),
                                                    steps,ptr(aa,pd),ptr(dd,pd),ptr(lengths,pd),len(aa),
                                                    ptr(origin,pd),radius,key_width,ptr(ids,pi),ptr(keys,pi),
                                                    len(ids)))
                    invoke('relax_block', block, dict(points=len(current), pairs=len(I), steps=steps))
            for it in range(iterations if index is None else 0):
                P = np.vstack([fixed,current])
                if it % 8 == 0:
                    module._check_stop()  # Stopped deliberately propagates.
                    I,J = module._pairs(P,2.0*h)
                    Dm = feat_q(current)
                dv = P[I]-P[J]
                d = np.maximum(np.linalg.norm(dv,axis=1),1e-9)
                r = d/h
                f = np.where(r<1.5,1.25*r**3-2.375*r**2+1.125,0.0)
                u = dv/d[:,None]*f[:,None]
                F = accumulated(I,J,u,len(P))
                step = delta*h*F[nf:]
                sn = np.linalg.norm(step,axis=1)
                step *= (np.minimum(sn,0.25*h)/np.maximum(sn,1e-12))[:,None]
                new = current+step
                risky = np.nonzero(Dm-0.25*h*(it%8+1)<0.55*h)[0]
                good = np.ones(len(current),bool)
                if len(risky):
                    good[risky] = near_q(new[risky]) >= np.minimum(0.5*h,near_q(current[risky]))-1e-9
                current = np.where(good[:,None],new,current)
        except NativeRejected as exc:
            events.append(dict(kind='relax',fallback=True,reason=str(exc),elapsed_ns=time.perf_counter_ns()-started))
            # Original input objects are unmodified; never retry from partial output.
            return fallback_relax(Vfix,Vg,h,feat,iterations,delta)
        events.append(dict(kind='relax',fallback=False,iterations=int(iterations),
                           points=len(Vg),elapsed_ns=time.perf_counter_ns()-started))
        return current

    replacements = {'lay':('_lay',lay),'polygon':('points_in_polygon',polygon),
                    'pairs':('_pairs',pairs),'relax':('_relax',relax),'segments':('seg_index',segments)}
    for kernel in chosen:
        name,function = replacements[kernel]
        setattr(module,name,function)
    if has_block:
        # the block computes the steps in Rust: before it is used, a small relax through it and through the Python
        # path must give the same bits, else the block is left out (the Python steps run). Fable
        # REVIEW_fable_relax_block.md, must 1 before shipping.
        same = False
        mark = len(events)
        try:
            same = block_self_check(relax, fallback_relax)
            # the same bits are not enough: the block must have run, not fallen back to Python (Fable
            # REVIEW_fable_dawn.md, optional 1)
            ran = [e for e in events[mark:] if e.get('kind') == 'relax_block' and not e.get('fallback')]
            fell = [e for e in events[mark:] if e.get('fallback')]
            same = bool(same and ran and not fell)
        except Exception as exc:                   # noqa: BLE001 -- any failure: not used
            events.append(dict(kind='relax_block_check', error=repr(exc)[:200]))
        if not same:
            has_block = False
        events.append(dict(kind='relax_block_check', same=bool(same)))
    events.append(dict(kind='install',dll=str(Path(dll_path).resolve()),kernels=sorted(chosen),
                       force_formula='original_numpy',contour_pruning=False,block=bool(has_block)))
    def restore():
        for name,value in originals.items():
            setattr(module,name,value)
    return restore,events


def self_check_input():
    """A square of side 24 (h 2): its border as the fixed points and the features, a jittered grid inside (a fixed
    sequence, so every run checks the same numbers), some points close to the border so the near check is taken."""
    h = 2.0
    t = np.arange(0.0, 24.0, h)
    border = np.vstack([np.c_[t, 0 * t], np.c_[0 * t + 24, t], np.c_[24 - t, 0 * t + 24], np.c_[0 * t, 24 - t]])
    g = np.arange(1.0, 23.5, 1.7)
    X, Y = np.meshgrid(g, g)
    inner = np.c_[X.ravel(), Y.ravel()]
    k = np.arange(len(inner), dtype=np.float64)
    inner = inner + 0.37 * np.c_[np.sin(k * 1.3), np.cos(k * 0.7)]
    inner = np.clip(inner, 0.3, 23.7)
    A = border
    B = np.roll(border, -1, axis=0)
    return border, inner, h, (A, B)


def block_self_check(relax, fallback_relax):
    """True when relax (the block path) and fallback_relax (Python) give the same bits on self_check_input, both
    for a whole number of blocks and for a last short one."""
    fixed, inner, h, feat = self_check_input()
    for iters in (16, 13):
        a = relax(fixed, inner.copy(), h, feat, iters=iters)
        b = fallback_relax(fixed, inner.copy(), h, feat, iters)
        a, b = np.asarray(a), np.asarray(b)
        if a.shape != b.shape or a.tobytes() != b.tobytes() or np.array_equal(a, inner):
            return False
    return True
