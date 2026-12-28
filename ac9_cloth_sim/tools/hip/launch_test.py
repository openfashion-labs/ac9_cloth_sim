# SPDX-License-Identifier: GPL-3.0-or-later
"""Launch the checked Windows HIP package in a new Blender profile."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import zipfile

from check_gpu import worker_environment


def extract_package(archive, target, platform=None):
    import tomllib
    with zipfile.ZipFile(archive) as package:
        entries = package.infolist()
        if len(entries)>10000 or sum(p.file_size for p in entries)>200_000_000:
            raise ValueError('Unexpected verification ZIP size.')
        for entry in entries:
            raw = entry.orig_filename
            path = PurePosixPath(raw)
            if path.is_absolute() or '..' in path.parts or '\\' in raw or ':' in raw or ((entry.external_attr>>16)&0o170000)==0o120000:
                raise ValueError('Unsafe verification ZIP entry.')
            if 'wheels' in path.parts or path.name=='runtime_contract.json':
                raise ValueError('Use the external-runtime Windows HIP ZIP.')
        manifest = tomllib.loads(package.read('blender_manifest.toml').decode('utf-8'))
        marker = json.loads(package.read('hip_runtime.json'))
        platform = platform or sys.platform
        expected = 'windows-x64' if platform=='win32' else 'linux-x64'
        if manifest.get('id')!='ac9_cloth_sim' or manifest.get('platforms')!=[expected] or manifest.get('wheels'):
            raise ValueError('Expected a wheel-free HIP extension for this OS.')
        policy = dict(version=2, backend='hip', platform='win32') if platform=='win32' else dict(version=1,backend='hip')
        if marker!=policy:
            raise ValueError('Expected the HIP-only marker for this OS.')
        package.extractall(target)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path, required=True)
    parser.add_argument('--blender', required=True)
    parser.add_argument('--addon-zip', type=Path, required=True)
    parser.add_argument('--work-dir', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform not in ('win32','linux'):
        parser.error('This launcher requires Windows x64 or Linux x86-64.')
    root = args.work_dir.absolute()
    if root.exists() and any(root.iterdir()):
        parser.error('Use a new empty work directory.')
    root.mkdir(parents=True, exist_ok=True)
    (root/'tmp').mkdir()
    addon = root/'profile/extensions/user_default/ac9_cloth_sim'
    archive = args.addon_zip.absolute()
    package_sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    manifest = extract_package(archive, addon)
    python, sdk, env = worker_environment(args.worker.absolute(), root)
    # Run the exact package's checker in the exact worker, before enabling Blender.
    subprocess.run([str(python), str(addon/'tools/hip/check_gpu.py'), '--worker', str(args.worker.absolute()),
                    '--output-dir', str(root/'gpu-check')], env=env, check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=package_sha:
        raise RuntimeError('The verification ZIP changed during the runtime check.')
    for key,name in (('BLENDER_USER_CONFIG','config'), ('BLENDER_USER_SCRIPTS','scripts'),
                     ('BLENDER_USER_EXTENSIONS','extensions')):
        path=root/'profile'/name
        path.mkdir(parents=True, exist_ok=True)
        env[key]=str(path)
    env['AC9_CLOTH_SIM_PYTHON']=str(python)
    launch=dict(work_dir=str(root), addon=str(addon), runtime_python=str(python),
                package_sha256=package_sha, package_version=manifest['version'], sdk=str(sdk))
    config=root/'launch.json'
    config.write_text(json.dumps(launch, indent=2)+'\n', encoding='utf-8')
    with (root/'blender.log').open('w', encoding='utf-8') as log:
        result=subprocess.run([args.blender,'--factory-startup','--disable-autoexec','--offline-mode',
            '--python-exit-code','1','--python',str(addon/'tools/cuda/bootstrap.py'),'--',str(config)],
            env=env, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        return result.returncode
    startup=json.loads((root/'blender-start.json').read_text(encoding='utf-8'))
    if startup.get('ok') is not True or startup.get('selected_python')!=str(python) or startup.get('package_sha256')!=package_sha:
        raise RuntimeError('Blender did not enable the checked package and Python.')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
