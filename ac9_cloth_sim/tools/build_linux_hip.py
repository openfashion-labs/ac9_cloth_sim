# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the Linux Blender extension from the working tree with optional native Vulkan Compute support."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', default='blender', help='Path to the Blender executable')
    source = Path(__file__).resolve().parents[1]
    parser.add_argument('--output-dir', type=Path, default=source.parent / 'dist')
    parser.add_argument('--vulkan', action='store_true', help='Compile and package the Vulkan solver')
    args = parser.parse_args()
    manifest = tomllib.loads((source / 'blender_manifest.toml').read_text())
    manifest.pop('wheels')
    manifest.pop('build')
    manifest.update(platforms=['linux-x64'], name='AC9 Cloth Sim (Linux Compute)' if args.vulkan else 'AC9 Cloth Sim (Linux HIP)')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    variant = 'compute' if args.vulkan else 'hip'
    archive = args.output_dir.resolve() / f"{manifest['id']}-{manifest['version']}-linux-{variant}.zip"
    with tempfile.TemporaryDirectory(dir=archive.parent) as temp:
        stage = Path(temp) / source.name
        shutil.copytree(source, stage, ignore=shutil.ignore_patterns(
            '__pycache__', 'wheels', '.*', '*.blend[1-9]', '*.zip', 'runtime_contract.json'))
        if args.vulkan:
            folder = stage / 'solver' / 'vulkan'
            subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17', '-O2', '-shared', '-fPIC',
                            str(folder / 'dispatch.cpp'), '-lvulkan', '-o', str(folder / 'libac9compute.so')],
                           check=True)
            subprocess.run(['glslc', '--target-env=vulkan1.1', '-O', str(folder / 'cloth.comp'),
                            '-o', str(folder / 'cloth.spv')], check=True)
        # The upstream manifest's top-level Blender metadata consists of strings and string arrays.
        (stage / 'blender_manifest.toml').write_text(
            ''.join(f'{key} = {json.dumps(value, ensure_ascii=False)}\n' for key, value in manifest.items()),
            encoding='utf-8')
        env = dict(os.environ, BLENDER_USER_RESOURCES=str(Path(temp) / 'profile'))
        cli = [args.blender, '-b', '--factory-startup', '-noaudio', '--offline-mode', '--command', 'extension']
        package = Path(temp) / archive.name
        subprocess.run([*cli, 'build', '--source-dir', str(stage), '--output-filepath', str(package)],
                       check=True, env=env)
        subprocess.run([*cli, 'validate', str(package)], check=True, env=env)
        if args.vulkan:
            dev = source.parent / '.venv' / 'vulkan-build'
            dev.mkdir(parents=True, exist_ok=True)
            for name in ('libac9compute.so', 'cloth.spv'):
                shutil.copy2(folder / name, dev / name)
        package.replace(archive)
    print(archive)


if __name__ == '__main__':
    main()
