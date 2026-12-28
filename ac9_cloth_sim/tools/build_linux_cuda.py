# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a Linux NVIDIA verification ZIP; the solver stays in a dedicated external Python."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib

from build_linux_hip import copy_guides, stage_source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    output = args.output_dir.absolute()
    if output.resolve().is_relative_to(source.resolve()):
        parser.error('The output directory must be outside the add-on source.')
    manifest = tomllib.loads((source / 'blender_manifest.toml').read_text(encoding='utf-8'))
    manifest.pop('wheels', None)
    build = manifest.pop('build', {})
    manifest.update(platforms=['linux-x64'], name='AC9 Cloth Sim (Linux CUDA Test)')
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"{manifest['id']}-{manifest['version']}-linux-cuda-test.zip"
    if archive.exists():
        parser.error('Use a new output directory; an existing test package is never overwritten.')
    with tempfile.TemporaryDirectory(dir=output) as temp:
        stage = Path(temp) / source.name
        stage_source(source, stage)
        (stage / 'hip_runtime.json').unlink(missing_ok=True)
        # Ship only the verification entry points, not unrelated build tools.
        for folder, directories, files in os.walk(stage / 'tools', topdown=False):
            current = Path(folder)
            if current.is_relative_to(stage / 'tools/cuda'):
                continue
            for name in files:
                (current / name).unlink()
            for name in directories:
                child = current / name
                if child != stage / 'tools/cuda':
                    child.rmdir()
        notices = stage / 'THIRD_PARTY_NOTICES.txt'
        components = ''
        if notices.is_file():
            header, components = notices.read_text(encoding='utf-8').split('\n\n', 1)
            if 'It bundles these Python packages' not in header:
                raise ValueError('Review the updated notices before packaging Linux CUDA.')
        else:
            components = ('Modified Newton 1.6.0 kernels are included under Apache-2.0.\n'
                          'See solver/newton_patch/LICENSE and NOTICE, native_tile_reduce.py,\n'
                          'and the source headers for attribution.\n')
        notices.write_text('AC9 Cloth Sim is GPL-3.0-or-later (LICENSE). This Linux CUDA test extension\n'
                           'uses an external environment with Newton 1.6.0 and NVIDIA Warp 1.17.0.\n'
                           'No Python wheels or NVIDIA driver are bundled in this extension.\n\n' + components,
                           encoding='utf-8')
        copy_guides(source.parent / 'docs', stage, 'linux-cuda-testing', 'LINUX_CUDA_TEST')
        excludes = build.setdefault('paths_exclude_pattern', [])
        excludes[:] = [p for p in excludes if p != '/tools/']
        excludes.append('/native/')
        (stage / 'blender_manifest.toml').write_text(
            ''.join(f'{key} = {json.dumps(value, ensure_ascii=False)}\n' for key, value in manifest.items())
            + '\n[build]\n' + ''.join(f'{key} = {json.dumps(value)}\n' for key, value in build.items()),
            encoding='utf-8')
        env = dict(os.environ)
        for key, name in (('BLENDER_USER_CONFIG', 'config'), ('BLENDER_USER_SCRIPTS', 'scripts'),
                          ('BLENDER_USER_EXTENSIONS', 'extensions')):
            folder = Path(temp) / 'profile' / name
            folder.mkdir(parents=True)
            env[key] = str(folder)
        cli = [args.blender, '-b', '--factory-startup', '--disable-autoexec', '--offline-mode',
               '-noaudio', '--command', 'extension']
        package = Path(temp) / archive.name
        subprocess.run([*cli, 'build', '--source-dir', str(stage), '--output-filepath', str(package)], env=env, check=True)
        subprocess.run([*cli, 'validate', str(package)], env=env, check=True)
        package.replace(archive)
    print(str(archive))


if __name__ == '__main__':
    main()
