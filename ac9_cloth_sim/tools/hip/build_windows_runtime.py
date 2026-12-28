# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an isolated Windows HIP worker from pinned sources; never install a driver.

Requires an existing Python 3.12, Windows HIP SDK 7.2 and MSVC x64 tools.
--check only reports prerequisites. Building requires --build and an empty work directory.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SOURCES = {
    'warp': ('AMD-Ecosystem/warp', 'a4494aa94ab680de712111c5786c7695e14ff5a2'),
    'hipcub': ('ROCm/hipCUB', '51e547450af548d1e8d9354505687b67b04f2d7c'),
    'rocprim': ('ROCm/rocPRIM', 'a272f74a01fa2160763122f85ade1b411f407924'),
    'rocthrust': ('ROCm/rocThrust', 'ed551d53d9bac8fd55b2a7fc62683946e33060a0'),
}
HERE = Path(__file__).resolve().parent


def prerequisites(sdk, python, architecture, system=None, msvc_path=None, llvm_path=None):
    system = os.name if system is None else system
    errors = []
    if system != 'nt':
        errors.append('Use Windows x64 for this build.')
    if not re.fullmatch(r'gfx[0-9a-f]+', architecture):
        errors.append('Specify one AMD GPU architecture, for example gfx1100.')
    if not python.is_file():
        errors.append('An existing Python 3.12 executable is required.')
    for name in ('include/hip/hip_runtime.h', 'include/hip/hip_version.h', 'lib/amdhip64.lib', 'lib/hiprtc.lib'):
        if not (sdk/name).is_file():
            errors.append(f'Missing SDK file: {name}')
    compilers = [sdk/p for p in ('lib/llvm/bin', 'llvm/bin')]
    compiler = next((p for p in compilers if all((p/n).is_file() for n in ('clang++.exe', 'clang-cl.exe'))), None)
    if compiler is None:
        errors.append('The SDK must contain both clang++.exe and clang-cl.exe.')
    for pattern in ('amdhip64_*.dll', 'hiprtc*.dll'):
        if not any((sdk/'bin').glob(pattern)):
            errors.append(f'Missing SDK runtime DLL: bin/{pattern}')
    version_header = sdk/'include/hip/hip_version.h'
    if version_header.is_file():
        header = version_header.read_text(encoding='utf-8')
        major = re.search(r'^\s*#define\s+HIP_VERSION_MAJOR\s+(\d+)', header, re.M)
        minor = re.search(r'^\s*#define\s+HIP_VERSION_MINOR\s+(\d+)', header, re.M)
        if not major or not minor or (major[1], minor[1]) != ('7', '2'):
            errors.append('This pinned build requires HIP SDK 7.2 headers.')
    if not shutil.which('git'):
        errors.append('Git is required.')
    # Warp initializes the MSVC environment through vswhere; do not change the host environment.
    vswhere = Path(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)'))/'Microsoft Visual Studio/Installer/vswhere.exe'
    if not vswhere.is_file():
        errors.append('Visual Studio Installer/vswhere.exe and MSVC x64 tools are required.')
    if msvc_path is not None and not (msvc_path/'VC/Auxiliary/Build/vcvarsall.bat').is_file():
        errors.append('The MSVC installation must contain VC/Auxiliary/Build/vcvarsall.bat.')
    if llvm_path is not None and not (llvm_path/'lib/LLVMCore.lib').is_file():
        errors.append('The existing Warp LLVM SDK must contain lib/LLVMCore.lib.')
    if llvm_path is not None:
        for header in (llvm_path/'include/clang/Basic').glob('Diagnostic*Interface.inc'):
            for include in re.findall(r'#include\s+"(clang/Basic/[^"\n]+)"', header.read_text(encoding='utf-8')):
                if not (llvm_path/'include'/include).is_file():
                    errors.append('Incomplete LLVM headers; omit --llvm-path to download a verified private SDK: '+include)
    return dict(ok=not errors, errors=errors, sdk=str(sdk), python=str(python), architecture=architecture,
                compiler=str(compiler) if compiler else None, gpu_tested=False)


def run(command, *, cwd, env):
    subprocess.run([str(x) for x in command], cwd=cwd, env=env, check=True)


def clean_environment(root):
    prefixes = ('PYTHON', 'PIP_', 'HIP_', 'ROCM_', 'WARP_', 'PM_', 'AC9_', 'NEWTON_', 'WP_', 'GIT_')
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(prefixes) or k.upper()=='HIP_VISIBLE_DEVICES'}
    for key in ('TEMP', 'TMP', 'TMPDIR'):
        env[key] = str(root/'tmp')
    env.update(PYTHONNOUSERSITE='1', PYTHONPYCACHEPREFIX=str(root/'pycache'),
               PIP_CONFIG_FILE=os.devnull, PIP_REQUIRE_VIRTUALENV='1',
               PIP_CACHE_DIR=str(root/'pip-cache'), PM_PACKAGES_ROOT=str(root/'packman'),
               WARP_CACHE_PATH=str(root/'kernel-cache'), CUDA_CACHE_PATH=str(root/'cuda-cache'))
    return env


def msvc_environment(env, installation=None):
    if installation is None:
        vswhere = Path(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)'))/'Microsoft Visual Studio/Installer/vswhere.exe'
        installation = Path(subprocess.check_output([str(vswhere), '-latest', '-products', '*',
            '-requires', 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
            '-property', 'installationPath'], text=True).strip())
    script = installation/'VC/Auxiliary/Build/vcvarsall.bat'
    if not script.is_file() or any(c in str(script) for c in '&|<>^%!"\r\n'):
        raise ValueError('Specify an existing MSVC installation with a shell-safe path.')
    output = subprocess.check_output(f'cmd.exe /d /s /c ""{script}" x64 >nul && set"', env=env)
    # Windows environment names are case insensitive; do not retain duplicate PATH keys.
    result = {k.upper():v for k,v in env.items()}
    for line in output.decode('mbcs').splitlines():
        if '=' in line and not line.startswith('='):
            key, value = line.split('=', 1)
            result[key.upper()] = value
    return result


def checkout_source(root, name, repository, revision, env):
    # Git metadata is transient; the retained source and compiler outputs are regular files.
    import io
    import tarfile
    with tempfile.TemporaryDirectory(dir=root) as temporary:
        checkout = Path(temporary)
        run(['git', 'init', checkout], cwd=root, env=env)
        run(['git', '-C', checkout, 'fetch', '--depth', '1', f'https://github.com/{repository}.git', revision], cwd=root, env=env)
        run(['git', '-C', checkout, 'checkout', '--detach', revision], cwd=root, env=env)
        actual = subprocess.check_output(['git', '-C', str(checkout), 'rev-parse', 'HEAD'], text=True, env=env).strip()
        if actual != revision:
            raise RuntimeError('Pinned source revision mismatch.')
        raw = subprocess.check_output(['git', '-C', str(checkout), 'archive', '--format=tar', 'HEAD'], env=env)
        target = root/name
        target.mkdir()
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            for entry in archive.getmembers():
                from pathlib import PurePosixPath
                path = PurePosixPath(entry.name)
                if path.is_absolute() or '..' in path.parts or '\\' in entry.name or ':' in entry.name or not(entry.isfile() or entry.isdir()):
                    raise ValueError('Unsafe pinned source archive entry.')
            archive.extractall(target, filter='data')


def fetch_llvm(root):
    """Read the checksum from the pinned Warp source, then unpack only ordinary files."""
    import hashlib
    import tarfile
    import urllib.request
    import xml.etree.ElementTree as ET
    from pathlib import PurePosixPath
    tree = ET.parse(root/'warp/deps/llvm-deps.packman.xml')
    package = next(p for p in tree.iter('package') if p.attrib.get('platforms')=='windows-x86_64')
    name = package.attrib['name']+'@'+package.attrib['version']+'.tar.xz'
    if '/' in name or '\\' in name or ':' in name:
        raise ValueError('Invalid pinned LLVM archive name.')
    url = 'https://github.com/NVIDIA/warp/releases/download/llvm-sdk-22.1.8-warp.1/'+name
    archive = root/'llvm.tar.xz'
    with urllib.request.urlopen(url, timeout=60) as response, archive.open('wb') as stream:
        size = 0
        while chunk := response.read(4*1024*1024):
            size += len(chunk)
            if size > 2_000_000_000:
                raise ValueError('LLVM archive exceeds the expected size.')
            stream.write(chunk)
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != package.attrib['checksum']:
        raise ValueError('Pinned LLVM checksum mismatch.')
    target = root/'llvm'
    with tarfile.open(archive) as source:
        members = source.getmembers()
        if len(members)>50000 or sum(p.size for p in members)>7_000_000_000:
            raise ValueError('Unexpected LLVM archive expansion.')
        for entry in members:
            path = PurePosixPath(entry.name)
            if path.is_absolute() or '..' in path.parts or '\\' in entry.name or ':' in entry.name or not(entry.isfile() or entry.isdir()):
                raise ValueError('Unsafe LLVM archive entry.')
        source.extractall(target, filter='data')
    (root/'llvm_manifest.json').write_text(json.dumps(dict(url=url, sha256=digest, bytes=size), indent=2)+'\n', encoding='utf-8')
    return target


def version_headers(root):
    for relative in ('rocprim/rocprim/include/rocprim/rocprim_version.hpp.in',
                     'hipcub/hipcub/include/hipcub/hipcub_version.hpp.in',
                     'rocthrust/thrust/rocthrust_version.hpp.in'):
        source = root/relative
        content = source.read_text(encoding='utf-8')
        for key, value in (('NUMBER', '400200'), ('MAJOR', '4'), ('MINOR', '2'), ('PATCH', '0')):
            content = re.sub(r'@[a-z]+_VERSION_'+key+r'@', value, content)
        if re.search(r'@[a-z]+_VERSION_', content):
            raise ValueError('Unresolved pinned header version')
        source.with_suffix('').write_text(content, encoding='utf-8')


def build(args):
    root = args.work_dir.resolve()
    if root.exists() and any(root.iterdir()):
        raise ValueError('Use an empty, dedicated work directory; existing environments are never overwritten.')
    version = subprocess.check_output([str(args.python), '-c', 'import sys;print(".".join(map(str,sys.version_info[:2])))'], text=True).strip()
    if version != '3.12':
        raise ValueError('The worker must use Python 3.12.')
    root.mkdir(parents=True, exist_ok=True)
    (root/'tmp').mkdir()
    env = clean_environment(root)
    env.update(HIP_PATH=str(args.rocm_path), WARP_ROCM_PATH=str(args.rocm_path))
    env = msvc_environment(env, getattr(args, 'msvc_path', None))
    env['PATH'] = str(args.rocm_path/'bin')+os.pathsep+str(args.rocm_path/'lib/llvm/bin')+os.pathsep+env.get('PATH', '')
    runtime = root/'runtime'
    run([args.python, '-m', 'venv', '--copies', runtime], cwd=root, env=env)
    python = runtime/'Scripts/python.exe'
    env['PM_PYTHON_EXT'] = str(python)
    run([python, '-m', 'pip', 'install', 'numpy==2.5.5', 'setuptools==84.2.1', 'wheel==0.48.0'], cwd=root, env=env)
    for name, (repository, revision) in SOURCES.items():
        checkout_source(root, name, repository, revision, env)
    for patch in ('hip-zero-memset.patch', 'windows-sdk-path.patch'):
        run(['git', '-C', root/'warp', 'apply', '--check', HERE/patch], cwd=root, env=env)
        run(['git', '-C', root/'warp', 'apply', HERE/patch], cwd=root, env=env)
    version_headers(root)
    includes = [root/'rocprim/rocprim/include', root/'hipcub/hipcub/include', root/'rocthrust']
    for variable in ('INCLUDE', 'CPATH', 'CPLUS_INCLUDE_PATH'):
        env[variable] = os.pathsep.join([*(str(p) for p in includes), *([env[variable]] if env.get(variable) else [])])
    llvm_path = getattr(args, 'llvm_path', None) or fetch_llvm(root)
    llvm = ['--llvm-path', llvm_path]
    run([python, root/'warp/build_lib.py', '--rocm-path', args.rocm_path, '--hip-arch', args.arch, *llvm,
         '--no-use-libmathdx', '-j', str(args.jobs)], cwd=root/'warp', env=env)
    (root/'warp/warp/bin/warp.dll.rocm').write_text(str(args.rocm_path)+'\n7.2\n', encoding='utf-8')
    run([python, '-m', 'pip', 'install', '--no-deps', '--no-build-isolation', '--config-settings',
         'editable_mode=compat', '--editable', root/'warp'], cwd=root, env=env)
    run([python, '-m', 'pip', 'install', '--no-deps', 'newton==1.6.0'], cwd=root, env=env)
    # Load the built DLL and pinned Python API even on a build host without an AMD GPU.
    run([python, HERE/'check_windows_worker.py', '--warp-root', root/'warp', '--sdk', args.rocm_path,
         '--report', root/'worker-check.json'], cwd=root, env=env)
    report = dict(worker_python=str(python), sdk=str(args.rocm_path), arch=args.arch,
                  sources=SOURCES, patches=['hip-zero-memset.patch', 'windows-sdk-path.patch'],
                  llvm_path=str(llvm_path),
                  built=True, gpu_tested=False)
    (root/'build_report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    if args.test_gpu:
        env['AC9_REQUIRE_HIP'] = '1'
        run([python, HERE/'check_gpu.py', '--worker', root, '--output-dir', root/'gpu-check'], cwd=root, env=env)
        report['gpu_tested'] = True
        (root/'build_report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    parser.add_argument('--rocm-path', type=Path, default=Path(os.environ.get('HIP_PATH', 'C:/Program Files/AMD/ROCm/7.2')))
    parser.add_argument('--arch', required=True)
    parser.add_argument('--work-dir', type=Path)
    parser.add_argument('--msvc-path', type=Path, help='Existing Visual Studio/BuildTools installation; no installer is run.')
    parser.add_argument('--llvm-path', type=Path, help='Existing Warp LLVM SDK; skips Packman LLVM acquisition.')
    parser.add_argument('--jobs', type=int, default=4, choices=range(1, 33))
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--build', action='store_true')
    parser.add_argument('--test-gpu', action='store_true')
    args = parser.parse_args()
    if args.test_gpu and not args.build:
        parser.error('--test-gpu requires --build. Use check_gpu.py for an existing worker.')
    args.rocm_path = args.rocm_path.resolve()
    args.python = args.python.resolve()
    report = prerequisites(args.rocm_path, args.python, args.arch, msvc_path=args.msvc_path, llvm_path=args.llvm_path)
    if args.build and report['ok']:
        if args.work_dir is None:
            parser.error('--build requires --work-dir')
        report = build(args)
    print(json.dumps(report, indent=2))
    return 0 if report.get('ok', report.get('built', False)) else 1


if __name__ == '__main__':
    raise SystemExit(main())
