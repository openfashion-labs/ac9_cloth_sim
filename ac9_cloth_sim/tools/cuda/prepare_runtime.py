# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare only a new private Linux CUDA environment; never install drivers or system packages."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

from check_runtime import PINS


def clean_environment(root):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(('PYTHON', 'PIP_', 'WARP_', 'HIP_', 'ROCM_', 'PM_', 'AC9_', 'NEWTON_', 'WP_'))}
    for name in ('TEMP', 'TMP', 'TMPDIR'):
        env[name] = str(root / 'tmp')
    env.update(PYTHONNOUSERSITE='1', PYTHONPYCACHEPREFIX=str(root / 'pycache'),
               PIP_CONFIG_FILE=os.devnull, PIP_REQUIRE_VIRTUALENV='1',
               PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_CACHE_DIR=str(root / 'pip-cache'),
               WARP_CACHE_PATH=str(root / 'kernel-cache'), CUDA_CACHE_PATH=str(root / 'cuda-cache'),
               XDG_CACHE_HOME=str(root / 'xdg-cache'))
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-dir', type=Path, required=True)
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'x86_64' or sys.version_info[:2] != (3, 12):
        parser.error('Run using an existing Linux x86-64 Python 3.12. No system installation is performed.')
    root = args.work_dir.absolute()
    if root.exists() and any(root.iterdir()):
        parser.error('Use a new empty work directory; existing environments are never modified.')
    root.mkdir(parents=True, exist_ok=True)
    (root / 'tmp').mkdir()
    env = clean_environment(root)
    venv = root / 'venv'
    subprocess.run([sys.executable, '-m', 'venv', '--copies', str(venv)], env=env, check=True)
    python = venv / 'bin/python'  # Preserve the venv path; resolving it may select the system interpreter.
    subprocess.run([str(python), '-m', 'pip', 'install', 'numpy==2.5.5',
                    *(f'{name}=={version}' for name, version in PINS.items())], env=env, check=True)
    report = root / 'runtime-check.json'
    subprocess.run([str(python), str(Path(__file__).with_name('check_runtime.py')), '--report', str(report)],
                   env=env, check=True)
    (root / 'runtime.json').write_text(json.dumps(dict(python=str(python), check=str(report),
                                                      backend='cuda', experimental=True), indent=2) + '\n',
                                     encoding='utf-8')
    print(str(python))


if __name__ == '__main__':
    main()
