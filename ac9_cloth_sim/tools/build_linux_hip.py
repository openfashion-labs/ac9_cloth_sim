# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the Linux HIP Blender extension for an external Newton runtime."""
import argparse
import fnmatch
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib

GUIDES_URL = 'https://github.com/openfashion-labs/ac9_cloth_sim/blob/main/docs/'
BUNDLED_BLEND_FILES = frozenset(('workspace.blend', 'avatar.blend'))


def stage_source(source, stage):
    """Copy individual files, never follow a link or descend into the staging area."""
    source, stage = source.resolve(), stage.resolve()
    if stage.is_relative_to(source):
        raise ValueError('The package output must be outside the add-on source')
    ignore = shutil.ignore_patterns('__pycache__', 'wheels', '.*', '*.blend[1-9]', '*.zip', 'runtime_contract.json')
    stage.mkdir(parents=True)
    for folder, directories, files in os.walk(source, followlinks=False):
        root = Path(folder)
        ignored = ignore(folder, directories+files)
        ignored.update(name for name in files if name.lower().endswith('.blend') and
                       not (root == source and name in BUNDLED_BLEND_FILES))
        ignored.update(name for name in files if fnmatch.fnmatchcase(name.lower(), '*.blend[1-9]'))
        directories[:] = [name for name in directories if name not in ignored]
        for name in directories+files:
            if name in ignored:
                continue
            path = root/name
            if path.is_symlink() or getattr(path, 'is_junction', lambda:False)():
                raise ValueError('Linked source entries cannot be packaged')
        destination = stage/root.relative_to(source)
        destination.mkdir(parents=True, exist_ok=True)
        for name in files:
            if name not in ignored:
                shutil.copy2(root/name, destination/name)


def copy_guides(docs, stage, setup, setup_name):
    """The testers' guides in Japanese and English: the setup guide under one name for both HIP kits."""
    names = {f'{name}{language}.md': f'{name}{language}.md'.upper()
             for name in ('gpu-testing', 'ai-gpu-testing-prompt') for language in ('', '.en')}
    names.update({f'{setup}.md': f'{setup_name}.md', f'{setup}.en.md': f'{setup_name}.EN.MD'})
    for name, shipped in names.items():
        # a linked guide under its name in the ZIP; the guides of the other environments are not in it
        text = re.sub(r'\]\(([\w.-]+\.md)\)', lambda m: f']({names.get(m[1], GUIDES_URL + m[1])})',
                      (docs/name).read_text(encoding='utf-8'))
        (stage/shipped).write_text(text, encoding='utf-8', newline='\n')


def main(target='linux-x64'):
    if target not in ('linux-x64', 'windows-x64'):
        raise ValueError('Unsupported HIP package platform')
    label = 'Linux' if target == 'linux-x64' else 'Windows'
    policy = ({'version': 1, 'backend': 'hip'} if target == 'linux-x64' else
              {'version': 2, 'backend': 'hip', 'platform': 'win32'})
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', default='blender', help='Path to the Blender executable')
    source = Path(__file__).resolve().parents[1]
    parser.add_argument('--output-dir', type=Path, default=source.parent / 'dist')
    args = parser.parse_args()
    if args.output_dir.resolve().is_relative_to(source):
        raise ValueError('The package output must be outside the add-on source')
    manifest = tomllib.loads((source / 'blender_manifest.toml').read_text(encoding='utf-8'))
    manifest.pop('wheels', None)
    build = manifest.pop('build', {})
    manifest.update(platforms=[target], name=f'AC9 Cloth Sim ({label} HIP)')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    archive = args.output_dir.resolve() / f"{manifest['id']}-{manifest['version']}-{label.lower()}-hip.zip"
    if archive.exists():
        parser.error('Use a new output directory; an existing test package is never overwritten.')
    with tempfile.TemporaryDirectory(dir=archive.parent) as temp:
        stage = Path(temp) / source.name
        stage_source(source, stage)
        # The ZIP is also the self-contained source kit for external workers.
        for folder, directories, files in os.walk(stage/'tools', topdown=False):
            current = Path(folder)
            for name in files:
                path = current/name
                if not path.is_relative_to(stage/'tools/hip') and path != stage/'tools/cuda/bootstrap.py':
                    path.unlink()
            for name in directories:
                path = current/name
                if not any(path.iterdir()):
                    path.rmdir()
        copy_guides(source.parent/'docs', stage, 'windows-hip' if target == 'windows-x64' else 'linux-hip', 'HIP_SETUP')
        (stage / 'hip_runtime.json').write_text(
            json.dumps(policy) + '\n', encoding='utf-8')
        # Only the staged package uses external dependencies. The Windows
        # split-release builder depends on the canonical introduction.
        notices = stage / 'THIRD_PARTY_NOTICES.txt'
        components = ''
        if notices.exists():
            header, components = notices.read_text(encoding='utf-8').split('\n\n', 1)
            if 'It bundles these Python packages' not in header:
                raise ValueError('Review the updated third-party notices before packaging Linux HIP')
        else:
            components = (
                'Changed copies of Newton 1.6.0 files by The Newton Developers, Apache-2.0,\n'
                'MODIFIED by AC9 (OpenFashion): solver/newton_patch/particle_vbd_kernels.py\n'
                'and solver/newton_patch/solver_vbd.py. Derived Newton kernels are in\n'
                'solver/native_experimental_contacts.py, native_experimental_packed.py,\n'
                'native_experimental_small_tiles.py and native_experimental_sparse_contacts.py.\n'
                'The packed and small-tile reductions are adapted for HIP; their subgroup\n'
                'implementation is solver/native_tile_reduce.py (Apache-2.0).\n'
                'See solver/newton_patch/LICENSE and NOTICE, and the source headers.\n'
                'The installed Newton package is not modified.\n')
        notices.write_text(
            f"AC9 Cloth Sim is GPL-3.0-or-later (LICENSE). The {label} HIP extension uses an external\n"
            "environment with Newton 1.6.0 and AMD's ROCm port of Warp. The build retains their licenses.\n"
            "No Python wheels are bundled in this extension.\n\n" + components,
            encoding='utf-8')
        # The upstream manifest's top-level Blender metadata consists of strings and string arrays.
        if target == 'linux-x64':
            build.setdefault('paths_exclude_pattern', []).append('/native/')
        excludes = build.setdefault('paths_exclude_pattern', [])
        excludes[:] = [p for p in excludes if p != '/tools/']
        (stage / 'blender_manifest.toml').write_text(
            ''.join(f'{key} = {json.dumps(value, ensure_ascii=False)}\n' for key, value in manifest.items())
            + '\n[build]\n' + ''.join(f'{key} = {json.dumps(value)}\n' for key, value in build.items()),
            encoding='utf-8')
        profile = Path(temp) / 'profile'
        resources = {key: str(profile / folder) for key, folder in (
            ('BLENDER_USER_CONFIG', 'config'), ('BLENDER_USER_SCRIPTS', 'scripts'),
            ('BLENDER_USER_EXTENSIONS', 'extensions'))}
        for folder in resources.values():
            Path(folder).mkdir(parents=True)
        env = dict(os.environ, **resources)
        cli = [args.blender, '-b', '--factory-startup', '-noaudio', '--offline-mode', '--command', 'extension']
        package = Path(temp) / archive.name
        subprocess.run([*cli, 'build', '--source-dir', str(stage), '--output-filepath', str(package)],
                       check=True, env=env)
        subprocess.run([*cli, 'validate', str(package)], check=True, env=env)
        package.replace(archive)
    print(archive)


if __name__ == '__main__':
    main()
