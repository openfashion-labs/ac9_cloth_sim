"""Which core a thread runs on (Windows), and keeping the edit-then-press helper threads on the fastest cores.

A 14th-generation Intel desktop has performance and efficiency cores; the efficiency ones ran the same numpy work
about 1.9 times slower (Fable REVIEW_fable_stage1_show.md B, 2026-12-21). AC9_PCORE=1 (on by default with a window,
speed_switches.py, user 2026-12-22): the calling thread is given the CPU sets of the fastest efficiency class -- a soft
preference read from the CPU's own description, as the solver's process_tree.prefer_fast_cores does for the solver,
with its rule: nothing on a CPU with one class, nor where the fast class is under half the CPU and under 8 logical
processors (a 2P+8E laptop would crowd them). AC9_PCORE_MASK (hex) still pins to a mask by hand (measuring).
cpu(): the logical processor the calling thread is on now (-1 off Windows)."""
import os
import sys

_FAST = []                  # [ids or None]: the fastest class's CPU set ids, read once (None: not to narrow)


def _k32():
    if sys.platform != 'win32':
        return None
    import ctypes
    k = ctypes.windll.kernel32
    k.GetCurrentThread.restype = ctypes.c_void_p
    k.SetThreadAffinityMask.restype = ctypes.c_size_t
    k.SetThreadAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    return k


def fast_sets(raw=None):
    """The CPU set ids of the fastest efficiency class when narrowing to them helps, else None. raw: the bytes of
    GetSystemCpuSetInformation (read here when not given; the tests give their own)."""
    if raw is None:
        if _FAST:
            return _FAST[0]
        raw = _read_sets()
        _FAST.append(fast_sets(raw) if raw is not None else None)
        return _FAST[0]
    sets, offset = [], 0
    while offset + 20 <= len(raw):
        size = int.from_bytes(raw[offset:offset + 4], 'little')
        if size < 20:
            break
        # SYSTEM_CPU_SET_INFORMATION: Size, Type, then CpuSet {Id @8, Group @12, LogicalProcessorIndex @14,
        # CoreIndex @15, LastLevelCacheIndex @16, NumaNodeIndex @17, EfficiencyClass @18}
        if int.from_bytes(raw[offset + 4:offset + 8], 'little') == 0:
            sets.append((int.from_bytes(raw[offset + 8:offset + 12], 'little'), raw[offset + 18]))
        offset += size
    classes = {c for _, c in sets}
    if len(classes) < 2:
        return None
    fastest = [i for i, c in sets if c == max(classes)]
    if len(fastest) * 2 < len(sets) and len(fastest) < 8:
        return None
    return fastest


def _read_sets():
    if sys.platform != 'win32':
        return None
    try:
        import ctypes
        from ctypes import wintypes as W
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.GetSystemCpuSetInformation.argtypes = [ctypes.c_void_p, W.ULONG, ctypes.POINTER(W.ULONG), W.HANDLE, W.ULONG]
        size = W.ULONG(0)
        k.GetSystemCpuSetInformation(None, 0, ctypes.byref(size), None, 0)
        if not size.value:
            return None
        buf = (ctypes.c_ubyte * size.value)()
        if not k.GetSystemCpuSetInformation(buf, size, ctypes.byref(size), None, 0):
            return None
        return bytes(buf)
    except Exception:                               # noqa: BLE001 -- left as it was
        return None


def pin_here():
    """AC9_PCORE=1: keep the calling thread on the fastest cores (see above). Returns what was applied, or None."""
    if os.environ.get('AC9_PCORE') != '1':
        return None
    try:
        if os.environ.get('AC9_PCORE_MASK'):
            k = _k32()
            if k is None:
                return None
            return k.SetThreadAffinityMask(k.GetCurrentThread(), int(os.environ['AC9_PCORE_MASK'], 16)) or None
        ids = fast_sets()
        if not ids:
            return None
        import ctypes
        from ctypes import wintypes as W
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.GetCurrentThread.restype = W.HANDLE
        k.SetThreadSelectedCpuSets.argtypes = [W.HANDLE, ctypes.POINTER(W.ULONG), W.ULONG]
        arr = (W.ULONG * len(ids))(*ids)
        return len(ids) if k.SetThreadSelectedCpuSets(k.GetCurrentThread(), arr, len(ids)) else None
    except Exception:                               # noqa: BLE001 -- a speed-up only
        return None


def cpu():
    try:
        k = _k32()
        return int(k.GetCurrentProcessorNumber()) if k is not None else -1
    except Exception:                               # noqa: BLE001
        return -1
