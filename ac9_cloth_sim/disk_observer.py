# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows disk counters in an owned process, independent of Blender's GIL.

No Blender import, kernel tracing, elevation, network, cache flush or drive scan.
Process I/O is across all devices; it is never attributed to a particular disk.
"""
import argparse
import ctypes
from ctypes import wintypes as W
import json
import hashlib
import os
from pathlib import Path
import re
import struct
import sys
import time
import traceback


class IoCounters(ctypes.Structure):
    _fields_=[(name,ctypes.c_uint64) for name in ('read_ops','write_ops','other_ops','read_bytes','write_bytes','other_bytes')]


def filetime(value):
    return (value.dwHighDateTime<<32)|value.dwLowDateTime


class WindowsCounters:
    def __init__(self, parent):
        self.k = ctypes.WinDLL('kernel32', use_last_error=True)
        self.k.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
        self.k.CreateFileW.restype = W.HANDLE
        self.k.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
        self.k.OpenProcess.restype = W.HANDLE
        self.k.CloseHandle.argtypes = [W.HANDLE]
        self.k.DeviceIoControl.argtypes = [W.HANDLE, W.DWORD, ctypes.c_void_p, W.DWORD,
                                          ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD), ctypes.c_void_p]
        self.k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
        self.k.GetProcessIoCounters.argtypes = [W.HANDLE,ctypes.POINTER(IoCounters)]
        self.k.GetProcessTimes.argtypes = [W.HANDLE,*([ctypes.POINTER(W.FILETIME)]*4)]
        self.k.GetSystemTimes.argtypes = [ctypes.POINTER(W.FILETIME)]*3
        self.parent = self.k.OpenProcess(0x100000 | 0x1000, False, parent)
        if not self.parent:
            raise OSError(ctypes.get_last_error(), 'Cannot observe parent')
        self.handles = {}

    def alive(self):
        return self.k.WaitForSingleObject(self.parent, 0) == 258

    def disk(self, drive):
        if not re.fullmatch('[A-Z]:', drive):
            return {'error': 'invalid_drive'}
        if drive not in self.handles:
            h = self.k.CreateFileW('\\\\.\\' + drive, 0, 3, None, 3, 0, None)
            if h == ctypes.c_void_p(-1).value:
                return {'error': 'open', 'winerror': ctypes.get_last_error()}
            self.handles[drive] = h
        buf = ctypes.create_string_buffer(128)
        returned = W.DWORD()
        if not self.k.DeviceIoControl(self.handles[drive], 0x70020, None, 0, buf, 128, ctypes.byref(returned), None):
            return {'error': 'performance', 'winerror': ctypes.get_last_error()}
        if returned.value < 64:
            return {'error': 'short_reply', 'bytes': returned.value}
        data = buf.raw
        return dict(read_bytes=struct.unpack_from('<q', data, 0)[0],
                    write_bytes=struct.unpack_from('<q', data, 8)[0],
                    read_time_100ns=struct.unpack_from('<q', data, 16)[0],
                    write_time_100ns=struct.unpack_from('<q', data, 24)[0],
                    idle_time_100ns=struct.unpack_from('<q', data, 32)[0],
                    read_count=struct.unpack_from('<I', data, 40)[0],
                    write_count=struct.unpack_from('<I', data, 44)[0],
                    queue_depth=struct.unpack_from('<I', data, 48)[0],
                    query_time_100ns=struct.unpack_from('<q', data, 56)[0])

    def process(self):
        values=[W.FILETIME() for _ in range(4)];io=IoCounters()
        if not self.k.GetProcessTimes(self.parent,*(ctypes.byref(v) for v in values)):
            return {'error':'process_times','winerror':ctypes.get_last_error()}
        row=dict(created_100ns=filetime(values[0]),cpu_100ns=filetime(values[2])+filetime(values[3]))
        if self.k.GetProcessIoCounters(self.parent,ctypes.byref(io)):
            row.update({name:getattr(io,name) for name,_ in IoCounters._fields_})
        else:
            row['io_error']=ctypes.get_last_error()
        return row

    def system(self):
        values=[W.FILETIME() for _ in range(3)]
        if not self.k.GetSystemTimes(*(ctypes.byref(v) for v in values)):
            return {'error':'system_times','winerror':ctypes.get_last_error()}
        return dict(idle_100ns=filetime(values[0]),total_100ns=filetime(values[1])+filetime(values[2]))

    def close(self):
        for h in [*self.handles.values(), self.parent]:
            self.k.CloseHandle(h)


def difference(before, after):
    if 'error' in before or 'error' in after:
        return None
    elapsed = (after['query_time_100ns'] - before['query_time_100ns']) / 1e7
    if elapsed <= 0:
        return None
    read = after['read_bytes'] - before['read_bytes']
    write = after['write_bytes'] - before['write_bytes']
    idle = (after['idle_time_100ns'] - before['idle_time_100ns']) / 1e7
    if min(read, write, idle) < 0:
        return None
    return dict(seconds=elapsed, read_bytes=read, write_bytes=write,
                read_bytes_s=read/elapsed, write_bytes_s=write/elapsed,
                busy_fraction=max(0., min(1., 1-idle/elapsed)), queue_depth=after['queue_depth'])


def session_ended(folder, parent):
    """Also honor an older recorder's OFF button when attached without reloading Blender."""
    files = list(Path(folder).glob('events_*.jsonl'))
    if not files:
        return False
    try:
        latest = max(files,key=lambda p:p.stat().st_mtime_ns)
        with latest.open('rb') as stream:
            stream.seek(max(0,latest.stat().st_size-3072))
            lines = stream.read(3072).decode('utf-8',errors='ignore').splitlines()
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get('event') == 'session_end' and row.get('pid') == parent:
                return True
    except OSError:
        pass
    return False


def run(control_path, token, duration=43200, interval=.5):
    control_path = Path(control_path)
    control = json.loads(control_path.read_text(encoding='utf-8'))
    if control.get('token') != token or type(control.get('parent')) is not int:
        raise ValueError('Unowned observer control')
    folder = control_path.parent
    counters = WindowsCounters(control['parent'])
    stream = None
    part = 0
    previous = {}
    prefix='disk_'+hashlib.sha256(token.encode('utf-8')).hexdigest()[:12]
    source_drive = Path(__file__).resolve().drive.upper()
    started = time.perf_counter()
    try:
        while time.perf_counter()-started < duration and counters.alive():
            try:
                current = json.loads(control_path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                # A replaced or unreadable control is not permission to keep observing indefinitely.
                break
            if current.get('token') != token or current.get('stop'):
                break
            if session_ended(folder,control['parent']):
                break
            drives = sorted({source_drive, *current.get('drives', [])})
            drives = [d for d in drives if isinstance(d, str) and re.fullmatch('[A-Z]:', d)][:8]
            row = dict(event='disk_sample', pid=os.getpid(), parent=control['parent'],
                       wall_ns=time.time_ns(), monotonic_ns=time.perf_counter_ns(), drives={})
            row['process']=counters.process()
            row['process_io_scope']='all devices, including cached I/O; not attributed to any physical disk'
            row['system_cpu']=counters.system()
            for drive in drives:
                raw = counters.disk(drive)
                row['drives'][drive] = dict(counters=raw, delta=difference(previous.get(drive, {}), raw)
                                             if drive in previous else None)
                previous[drive] = raw
            if stream is None or stream.tell() >= 4*1024*1024:
                if stream is not None:
                    stream.close()
                    part += 1
                stream = (folder / f'{prefix}_{part % 2}.jsonl').open('w', encoding='utf-8')
            row['part'] = part
            stream.write(json.dumps(row, ensure_ascii=True)+'\n')
            stream.flush()
            # Wait on the parent handle: no busy polling and prompt exit after Blender quits.
            if counters.k.WaitForSingleObject(counters.parent, int(interval*1000)) != 258:
                break
    finally:
        if stream is not None:
            stream.close()
        counters.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--control', required=True)
    parser.add_argument('--token', required=True)
    parser.add_argument('--duration', type=float, default=43200)
    args = parser.parse_args()
    if os.name != 'nt':
        raise RuntimeError('Disk counters require Windows')
    try:
        run(args.control, args.token, duration=max(1, min(args.duration, 43200)))
    except Exception:
        control = json.loads(Path(args.control).read_text(encoding='utf-8'))
        if control.get('token') == args.token:
            (Path(args.control).parent/'disk_error.json').write_text(
                json.dumps({'error':traceback.format_exc(),'wall_ns':time.time_ns()}),encoding='utf-8')
        raise


if __name__ == '__main__':
    main()
