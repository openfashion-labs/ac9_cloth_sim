# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the built DLL is HIP-enabled, even without a visible AMD GPU."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import sys
import ctypes


def verify(warp_file, expected_root, hip_enabled, newton_version):
    expected = Path(expected_root).resolve()/'warp/__init__.py'
    if Path(warp_file).resolve() != expected:
        raise RuntimeError('A different Warp package was imported.')
    if not hip_enabled:
        raise RuntimeError('The loaded Warp DLL was not built with HIP support.')
    if newton_version != '1.6.0':
        raise RuntimeError('This worker requires Newton 1.6.0.')
    return dict(warp_file=str(expected), hip_enabled=True, newton_version=newton_version,
                gpu_tested=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--warp-root', type=Path, required=True)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    import warp
    import newton
    from warp._src import context
    warp.init()
    report = verify(warp.__file__, args.warp_root, bool(context.runtime.core.wp_is_hip_enabled()),
                    importlib.metadata.version('newton'))
    if sys.prefix == sys.base_prefix or not Path(newton.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError('Newton must import from the dedicated Python environment.')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint]
    kernel.GetModuleFileNameW.restype = ctypes.c_uint
    kernel.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    kernel.GetModuleHandleW.restype = ctypes.c_void_p
    handle = kernel.GetModuleHandleW('amdhip64_7.dll')
    if not handle:
        raise RuntimeError('Warp did not load the expected HIP runtime.')
    hip = ctypes.CDLL('amdhip64_7.dll', handle=handle)
    def loaded(library):
        value = ctypes.create_unicode_buffer(32768)
        if not kernel.GetModuleFileNameW(library._handle, value, len(value)):
            raise ctypes.WinError(ctypes.get_last_error())
        return Path(value.value).resolve()
    paths = dict(warp=loaded(context.runtime.core), hip=loaded(hip))
    expected = dict(warp=(args.warp_root/'warp/bin/warp.dll').resolve(),
                    hip=(args.sdk/'bin/amdhip64_7.dll').resolve())
    if paths != expected:
        raise RuntimeError('A DLL was loaded from outside the checked worker/SDK.')
    version = ctypes.c_int()
    hip.hipRuntimeGetVersion.argtypes = [ctypes.POINTER(ctypes.c_int)]
    hip.hipRuntimeGetVersion.restype = ctypes.c_int
    if hip.hipRuntimeGetVersion(ctypes.byref(version)) or version.value != context.runtime.core.wp_hip_runtime_version():
        raise RuntimeError('Warp and the loaded HIP runtime versions do not match.')
    if version.value//10_000_000 != 7 or version.value//100_000 % 100 != 2:
        raise RuntimeError('This worker requires HIP runtime 7.2.')
    report.update(ok=True, python=sys.executable, newton_file=newton.__file__,
                  loaded={k:str(v) for k,v in paths.items()}, hip_runtime_version=version.value,
                  devices=[str(x) for x in warp.get_devices()])
    if args.report.exists():
        raise RuntimeError('Use a new report path.')
    args.report.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
