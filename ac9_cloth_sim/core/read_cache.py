# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded read-only file snapshots. Keep metadata checks; avoid repeat opens.

These caches never validate Blender ownership or a current pattern. Callers must
still do that with the cached raw data. Failed/unstable reads are never retained.
"""
from collections import OrderedDict
import os


def file_version(path):
    """Identity and change stamp, including replacement at the same path."""
    path = os.path.normcase(os.path.abspath(path))
    st = os.stat(path)
    return (path, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def _size(value):
    if isinstance(value, dict):
        return sum(_size(v) for v in value.values())
    if isinstance(value, (tuple, list)):
        return sum(_size(v) for v in value)
    if isinstance(value, str):
        return len(value.encode('utf-8'))
    if isinstance(value, (bytes, bytearray)):
        return len(value)
    return getattr(value, 'nbytes', 0)


class FileReadCache:
    def __init__(self, *, entries=8, byte_limit=64*1024*1024):
        self.entries, self.byte_limit = entries, byte_limit
        self._items = OrderedDict()
        self._bytes = 0

    def clear(self):
        self._items.clear()
        self._bytes = 0

    def _drop(self, path):
        previous = self._items.pop(path, None)
        if previous is not None:
            self._bytes -= previous[2]

    def read(self, path, loader, *, generation=None):
        path = os.path.normcase(os.path.abspath(path))
        try:
            before = file_version(path)
            previous = self._items.get(path)
            identity = (before, generation)
            if previous is not None and previous[0] == identity:
                self._items.move_to_end(path)
                return previous[1]
            self._drop(path)
            value = loader(path)
            if file_version(path) != before:
                raise OSError('Result changed while being read')
            size = _size(value)
            if size <= self.byte_limit:
                self._items[path] = (identity, value, size)
                self._bytes += size
                while len(self._items) > self.entries or self._bytes > self.byte_limit:
                    self._drop(next(iter(self._items)))
            return value
        except Exception:
            self._drop(path)
            raise
