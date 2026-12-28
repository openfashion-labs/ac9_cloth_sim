# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the Linux HIP source worker before running the product GPU kernels."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import sys
import os


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--warp-root',type=Path,required=True)
    parser.add_argument('--sdk',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    if args.report.exists():
        parser.error('Use a new report path.')
    import warp
    import newton
    if sys.platform!='linux' or sys.version_info[:2]!=(3,12) or sys.prefix==sys.base_prefix:
        raise RuntimeError('Use the dedicated Linux Python 3.12 environment.')
    if Path(warp.__file__).resolve()!=(args.warp_root/'warp/__init__.py').resolve():
        raise RuntimeError('A different Warp source was imported.')
    if not Path(newton.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError('Newton must import from the dedicated environment.')
    if importlib.metadata.version('newton')!='1.6.0' or importlib.metadata.version('warp-lang') not in ('1.17.0','1.17.0+rocm7.2.amd0'):
        raise RuntimeError('Use the pinned Newton and AMD Warp versions.')
    warp.init()
    from warp._src import context
    if Path(os.environ.get('WARP_ROCM_PATH','')).resolve()!=args.sdk.resolve():
        raise RuntimeError('A different HIP SDK was selected.')
    library = Path(context.runtime.core._name).resolve()
    if not library.is_relative_to((args.warp_root/'warp/bin').resolve()):
        raise RuntimeError('The Warp library loaded from outside the checked source worker.')
    marker_root, marker_version = context.read_rocm_marker(str(library)+'.rocm')
    if Path(marker_root).resolve()!=args.sdk.resolve() or marker_version!='7.2' or context.runtime.hip_version!=(7,2):
        raise RuntimeError('The build SDK marker and loaded HIP runtime must match 7.2.')
    if not warp.get_device().is_hip:
        raise RuntimeError('A visible HIP device is required; CPU and NVIDIA are not accepted.')
    args.report.write_text(json.dumps(dict(ok=True,newton_version='1.6.0',
        python=sys.executable,warp_file=warp.__file__,newton_file=newton.__file__,gpu_tested=False,
        hip_runtime_version=context.runtime.core.wp_hip_runtime_version()),indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
