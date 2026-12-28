# SPDX-License-Identifier: GPL-3.0-or-later
"""Launch the Linux CUDA test ZIP in a new Blender profile after checking that exact package."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import subprocess
import sys
import zipfile

from prepare_runtime import clean_environment


def extract_package(archive, target):
    with zipfile.ZipFile(archive) as package:
        members = package.infolist()
        if len(members) > 10000 or sum(p.file_size for p in members) > 200_000_000:
            raise ValueError('Unexpected verification ZIP size.')
        for entry in members:
            raw_name = entry.orig_filename
            path = PurePosixPath(raw_name)
            if path.is_absolute() or '..' in path.parts or '\\' in raw_name or ':' in raw_name:
                raise ValueError('Unsafe ZIP path.')
            if ((entry.external_attr >> 16) & 0o170000) == 0o120000:
                raise ValueError('Linked ZIP entries are not accepted.')
            if ('wheels' in path.parts or 'native' in path.parts or
                    path.name in ('hip_runtime.json', 'runtime_contract.json') or
                    path.suffix.lower() in ('.dll', '.pyd', '.exe', '.so', '.dylib')):
                raise ValueError('This is not the standalone Linux CUDA verification ZIP.')
        import tomllib
        manifest = tomllib.loads(package.read('blender_manifest.toml').decode('utf-8'))
        if manifest.get('id') != 'ac9_cloth_sim' or manifest.get('platforms') != ['linux-x64'] or manifest.get('wheels'):
            raise ValueError('Expected a wheel-free Linux x64 test extension.')
        package.extractall(target)
    return manifest


def check_startup(root, launch):
    path = root / 'blender-start.json'
    if not path.is_file():
        raise RuntimeError('Blender did not write a startup result.')
    result = json.loads(path.read_text(encoding='utf-8'))
    if (result.get('ok') is not True or result.get('selected_python') != launch['runtime_python'] or
            result.get('package_sha256') != launch['package_sha256']):
        raise RuntimeError('Blender did not enable the checked package and Python; inspect its local startup record.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True)
    parser.add_argument('--python', type=Path, required=True, dest='runtime_python')
    parser.add_argument('--addon-zip', type=Path, required=True)
    parser.add_argument('--work-dir', type=Path, required=True)
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        parser.error('This launcher requires Linux x86-64.')
    root = args.work_dir.absolute()
    if root.exists() and any(root.iterdir()):
        parser.error('Use a new empty work directory; ordinary Blender profiles are never used.')
    root.mkdir(parents=True, exist_ok=True)
    profile = root / 'profile'
    addon = profile / 'extensions/user_default/ac9_cloth_sim'
    with args.addon_zip.open('rb') as package_file:
        package_sha = hashlib.file_digest(package_file, 'sha256').hexdigest()
    manifest = extract_package(args.addon_zip, addon)
    python = args.runtime_python.absolute()  # Do not resolve a venv executable to its base interpreter.
    env = clean_environment(root)
    for key, name in (('BLENDER_USER_CONFIG', 'config'), ('BLENDER_USER_SCRIPTS', 'scripts'),
                      ('BLENDER_USER_EXTENSIONS', 'extensions')):
        folder = profile / name
        folder.mkdir(parents=True, exist_ok=True)
        env[key] = str(folder)
    (root / 'tmp').mkdir()
    env['AC9_CLOTH_SIM_PYTHON'] = str(python)
    report = root / 'runtime-check.json'
    subprocess.run([str(python), str(addon / 'tools/cuda/check_runtime.py'), '--report', str(report)],
                   env=env, check=True)
    with args.addon_zip.open('rb') as package_file:
        if hashlib.file_digest(package_file, 'sha256').hexdigest() != package_sha:
            raise RuntimeError('The verification ZIP changed during the runtime check.')
    launch = dict(runtime_python=str(python), addon=str(addon), work_dir=str(root),
                  package_version=manifest['version'],
                  package_sha256=package_sha)
    config = root / 'launch.json'
    config.write_text(json.dumps(launch, indent=2) + '\n', encoding='utf-8')
    with (root / 'blender.log').open('w', encoding='utf-8') as log:
        rc = subprocess.run([args.blender, '--factory-startup', '--disable-autoexec', '--offline-mode',
                               '--python-exit-code', '1', '--python', str(addon / 'tools/cuda/bootstrap.py'),
                               '--', str(config)], env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    if rc:
        return rc
    check_startup(root, launch)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
