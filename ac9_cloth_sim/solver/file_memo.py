"""A file's digest kept for as long as the file is the same file (2026-12-21, experiments/claude_start_resume_2026-12-20).

A press made ready ahead sends the same idx/avatar files the build was made from (hard links of them): both processes
hashed them whole at the build (Blender's request fingerprint; the worker's fingerprint, structure key and ready
inputs) and hashed them again at the press, about 0.1 s of the press. A digest is kept under the file's identity
(device, file id, size, modified time in ns): a hard link has the same identity, a file written again does not. A
file system without file ids (st_ino 0) is never kept; see YOUNG_S for what else is not. AC9_FILE_MEMO=0: never kept. AC9_VERIFY_FILE_MEMO=1: a kept
digest is made again and compared (the result says which differed, in MISMATCHES)."""
import os

_MEMO = {}
_LIMIT = 256
MISMATCHES = []


# Fable REVIEW_fable_stage1_show A.1: an NTFS modified time advances by the clock's tick (1-15.6 ms), so a file
# written again in the same tick keeps its identity (103 of 300 same-size rewrites did), and np.memmap writes never
# move it. Kept only: .npz files (the job's inputs: written once by the preparation and closed, never written again;
# frames are .npy and memmapped), on NTFS / ReFS (FAT and network drives give made-up or reused file ids), on
# Windows, and once the file is YOUNG_S old (written well before this tick).
YOUNG_S = 0.05
_FS = {}


def _fs_ok(path):
    import sys
    if sys.platform != 'win32':
        return False
    root = os.path.splitdrive(os.path.abspath(path))[0]
    if root.startswith('\\\\'):
        return False
    ok = _FS.get(root)
    if ok is None:
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(64)
            got = ctypes.windll.kernel32.GetVolumeInformationW(root + '\\', None, 0, None, None, None, buf, 64)
            ok = bool(got) and buf.value.upper() in ('NTFS', 'REFS')
        except Exception:                           # noqa: BLE001
            ok = False
        _FS[root] = ok
    return ok


def identity(path):
    try:
        s = os.stat(path)
    except OSError:
        return None
    if not s.st_ino:
        return None
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)


def _keepable(path, ident):
    import time
    return (str(path).lower().endswith('.npz') and _fs_ok(path)
            and time.time_ns() - ident[3] > YOUNG_S * 1e9)


def _mark(event, **fields):
    try:
        import lifecycle_trace
        lifecycle_trace.mark(event, **fields)
    except Exception:                               # noqa: BLE001
        try:
            from . import lifecycle_trace as _lt
            _lt.mark(event, **fields)
        except Exception:                           # noqa: BLE001
            pass


_SEEN = set()
_LOCK = __import__('threading').Lock()


def kept(kind, path, make):
    """make(path), or the value it gave for this same file before. A dict is given as a copy."""
    if os.environ.get('AC9_FILE_MEMO') == '0':
        return make(path)
    ident = identity(path)
    if os.environ.get('AC9_FILE_MEMO_INVENTORY') == '1':
        # which files pass here (Fable REVIEW_fable_stage1_show A.1 must 2): one mark per kind and file name
        name = os.path.basename(str(path))
        if (kind, name) not in _SEEN:
            _SEEN.add((kind, name))
            _mark('file_memo_seen', kind=str(kind), name=name[-80:],
                  keepable=bool(ident is not None and _keepable(path, ident)))
    if ident is None:
        return make(path)
    key = (kind,) + ident
    with _LOCK:
        value = _MEMO.get(key)
    if value is None:
        value = make(path)
        if identity(path) == ident and _keepable(path, ident):   # not written while it was read, nor just before
            with _LOCK:                             # the carry and preparation threads call here too
                _MEMO[key] = value
                while len(_MEMO) > _LIMIT:
                    _MEMO.pop(next(iter(_MEMO)))
    elif os.environ.get('AC9_VERIFY_FILE_MEMO') == '1':
        again = make(path)
        if again != value:
            MISMATCHES.append((kind, str(path)))
            with _LOCK:
                _MEMO[key] = value = again
            _mark('file_memo_mismatch', kind=str(kind), path=str(path)[-160:])   # read by the runs that check
    return dict(value) if isinstance(value, dict) else value
