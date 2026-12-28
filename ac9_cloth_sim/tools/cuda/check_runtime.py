# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a dedicated Linux NVIDIA runtime and AC9's actual reduction kernels."""
import argparse
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import runpy
import sys
import traceback

PINS = {'warp-lang': '1.17.0', 'newton': '1.6.0'}


def validate(info):
    if info['system'] != 'Linux' or info['machine'] != 'x86_64':
        raise RuntimeError('This verification kit requires Linux x86-64.')
    if tuple(info['python_version']) != (3, 12):
        raise RuntimeError('Use a dedicated Python 3.12 environment.')
    if not info['isolated_python']:
        raise RuntimeError('Use the private virtual environment, not the system interpreter.')
    if info['versions'] != PINS:
        raise RuntimeError('Use the pinned Warp 1.17.0 and Newton 1.6.0 packages.')
    prefix = Path(info['prefix']).resolve()
    for path in info['modules'].values():
        if not Path(path).resolve().is_relative_to(prefix):
            raise RuntimeError('A physics package was imported from outside the dedicated environment.')
    if not info['is_cuda'] or info['is_hip']:
        raise RuntimeError('A visible NVIDIA CUDA device is required; CPU and HIP are not accepted.')


def check(report):
    import warp as wp
    import newton
    wp.config.kernel_cache_dir = str(report.parent / 'kernel-cache')
    wp.init()
    device = wp.get_device()
    info = dict(system=platform.system(), machine=platform.machine(),
                python_version=list(sys.version_info[:2]), prefix=sys.prefix,
                isolated_python=sys.prefix != sys.base_prefix,
                versions={name: importlib.metadata.version(name) for name in PINS},
                modules={'warp': wp.__file__, 'newton': newton.__file__},
                is_cuda=bool(getattr(device, 'is_cuda', False)),
                is_hip=bool(getattr(device, 'is_hip', False)), device=str(device),
                device_name=getattr(device, 'name', None), kernel_release=platform.release(),
                cuda_driver=wp.get_cuda_driver_version(), cuda_toolkit=wp.get_cuda_toolkit_version(),
                wsl='microsoft' in platform.release().lower())
    validate(info)
    addon = Path(__file__).resolve().parents[2]
    solver = addon / 'solver'
    sys.path.insert(0, str(solver))
    try:
        runpy.run_path(str(solver / 'newton_vbd.py'), init_globals={'_AC9_PREWARM': True})
    except SystemExit as exc:
        if exc.code not in (0, None):
            raise
    import native_experimental_packed as packed
    import native_experimental_small_tiles as tiles
    spec = importlib.util.spec_from_file_location('_ac9_cuda_tile_check', addon / 'tests/check_hip_tiles.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    for width in (2, 4, 8):
        module.check_width(width, getattr(tiles, f'sum_{width}_vec'),
                           getattr(tiles, f'sum_{width}_mat'), device)
    module.check_width(16, packed.half_sum_vec, packed.half_sum_mat, device)
    wp.synchronize_device(device)
    info.update(ok=True, widths=[2, 4, 8, 16], vectors_checked=120, matrices_checked=120,
                array_equal=True, garment_quality_checked=False)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    report = args.report.absolute()
    if report.exists():
        parser.error('Use a new report path; an earlier result is never overwritten.')
    report.parent.mkdir(parents=True, exist_ok=True)
    try:
        if os.environ.get('AC9_REQUIRE_HIP') == '1' or os.environ.get('AC9_ALLOW_CPU') == '1':
            raise RuntimeError('Run through the Linux CUDA test launcher with a clean child environment.')
        result = check(report)
    except BaseException:
        result = dict(ok=False, error=traceback.format_exc(), garment_quality_checked=False)
    report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    if result['ok']:
        private_keys = {'prefix', 'modules'}
        public = {key: value for key, value in result.items() if key not in private_keys}
        report.with_name(report.stem + '-summary.json').write_text(
            json.dumps(public, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
