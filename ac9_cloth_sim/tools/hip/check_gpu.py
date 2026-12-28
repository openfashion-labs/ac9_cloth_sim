# SPDX-License-Identifier: GPL-3.0-or-later
"""Check an existing Windows HIP worker in a clean subprocess; never fall back to CPU."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from build_windows_runtime import clean_environment


def worker_environment(worker, output):
    data = json.loads((worker/'build_report.json').read_text(encoding='utf-8'))
    python = (worker/('runtime/Scripts/python.exe' if sys.platform=='win32' else '.venv/hip/bin/python')).absolute()
    if Path(data['worker_python']).absolute() != python or not data.get('built'):
        raise ValueError('Use a worker produced by this kit.')
    sdk = Path(data['sdk']).resolve()
    env = clean_environment(output)
    import os
    env.update(HIP_PATH=str(sdk), WARP_ROCM_PATH=str(sdk), AC9_REQUIRE_HIP='1')
    env['PATH'] = str(sdk/'bin')+os.pathsep+env.get('PATH', '')
    return python, sdk, env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.absolute()
    if output.exists() and any(output.iterdir()):
        parser.error('Use a new empty output directory.')
    output.mkdir(parents=True, exist_ok=True)
    (output/'tmp').mkdir()
    worker = args.worker.absolute()
    python, sdk, env = worker_environment(worker, output)
    here = Path(__file__).resolve().parent
    data = json.loads((worker/'build_report.json').read_text(encoding='utf-8'))
    warp_root = Path(data.get('warp_root', str(worker/'warp')))
    checker = here/('check_windows_worker.py' if sys.platform=='win32' else 'check_linux_worker.py')
    subprocess.run([str(python), str(checker), '--warp-root', str(warp_root),
                    '--sdk', str(sdk), '--report', str(output/'worker-check.json')], env=env, check=True)
    subprocess.run([str(python), str(here.parents[1]/'tests/check_hip_tiles.py'),
                    '--expected-arch', data['arch'], '--report', str(output/'gpu-summary.json')], env=env, check=True)
    local = json.loads((output/'worker-check.json').read_text(encoding='utf-8'))
    # Public evidence omits account names and machine-local paths.
    summary = json.loads((output/'gpu-summary.json').read_text(encoding='utf-8'))
    summary.update(backend='hip', gpu_tested=True,
                   hip_runtime_version=local.get('hip_runtime_version'), newton_version=local['newton_version'])
    (output/'gpu-summary.json').write_text(json.dumps(summary, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
