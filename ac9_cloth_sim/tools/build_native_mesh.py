# SPDX-License-Identifier: GPL-3.0-or-later
"""Build native/ac9_mesh.dll (the mesher's inner loops, core/native_mesh.py) from native/native_mesh.rs and record it in
native/BUILD.json. Windows x64, rustc with the MSVC linker; no crates.

  python tools/build_native_mesh.py --rustc <rustc.exe> --linker <link.exe> --lib <dir>[;<dir>...]

--lib is the LIB path the MSVC linker needs (its lib/x64, the Windows SDK's ucrt/x64 and um/x64). The flags are fixed
here: the same bits as the Python mesher need no fused multiply-add (target-feature=-fma), and panic=unwind lets the
C ABI catch a panic and answer an error code (the Python then takes over). After building, the DLL is checked against
the Python on a small input (core/native_mesh.block_self_check) before BUILD.json is written; tests/
test_native_mesh_shipped.py checks the two hashes in BUILD.json against the files.
"""
import argparse, hashlib, json, os, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADDON = HERE.parent
SRC = ADDON / 'native' / 'native_mesh.rs'
DLL = ADDON / 'native' / 'ac9_mesh.dll'
RECORD = ADDON / 'native' / 'BUILD.json'
FLAGS = ['--crate-name', 'ac9_mesh', '--crate-type', 'cdylib', '--edition', '2021', '-C', 'opt-level=3',
         '-C', 'panic=unwind', '-C', 'codegen-units=1', '-C', 'target-feature=-fma']


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rustc', required=True)
    ap.add_argument('--linker', required=True)
    ap.add_argument('--lib', required=True)
    a = ap.parse_args()
    version = subprocess.run([a.rustc, '--version'], capture_output=True, text=True, check=True).stdout.strip()
    # the checked DLL stays loaded in this process: its folder is left for the system's temp cleanup
    with tempfile.TemporaryDirectory(prefix='ac9_mesh_build_', ignore_cleanup_errors=True) as tmp:
        env = dict(os.environ, LIB=a.lib, TEMP=tmp, TMP=tmp, TMPDIR=tmp)
        env['PATH'] = str(Path(a.linker).parent) + os.pathsep + env['PATH']
        out = Path(tmp) / 'ac9_mesh.dll'
        t = time.monotonic()
        # no path of the building PC in the DLL (the source's folder in the panic locations, a .pdb name): the source
        # named by its place in the add-on, no debug information
        local = ['--remap-path-prefix', f'{SRC.parent}=ac9_cloth_sim/native', '-C', 'debuginfo=0', '-C', 'strip=symbols',
                 '-C', 'link-arg=/DEBUG:NONE']
        p = subprocess.run([a.rustc, *FLAGS, *local, '-C', 'linker=' + a.linker, str(SRC), '-o', str(out)], cwd=tmp,
                           env=env,
                           capture_output=True, text=True, timeout=600)
        if p.returncode != 0:
            sys.exit(p.stderr[-4000:])
        # the bits checked before the DLL replaces the shipped one
        sys.path.insert(0, str(ADDON.parent))
        import importlib, types
        pkg = types.ModuleType('_build_native_core')
        pkg.__path__ = [str(ADDON / 'core')]
        sys.modules[pkg.__name__] = pkg
        os.environ.pop('AC9_NATIVE_MESH_DLL', None)
        PB = importlib.import_module(pkg.__name__ + '.pattern_build')
        NM = importlib.import_module(pkg.__name__ + '.native_mesh')
        restore, events = NM.install(PB, str(out), kernels=NM.SHIPPED_KERNELS)
        restore()
        checks = [e for e in events if e.get('kind') == 'relax_block_check']
        if not (checks and checks[-1].get('same')):
            sys.exit('the built DLL does not give the Python bits: not shipped')
        DLL.write_bytes(out.read_bytes())
    RECORD.write_text(json.dumps(dict(source='native/native_mesh.rs', source_sha256=sha256(SRC),
                                      dll='native/ac9_mesh.dll', dll_sha256=sha256(DLL), rustc=version,
                                      flags=FLAGS + ['--remap-path-prefix', '<source folder>=ac9_cloth_sim/native', '-C',
                                                     'debuginfo=0', '-C', 'strip=symbols', '-C', 'link-arg=/DEBUG:NONE',
                                                     '-C', 'linker=<MSVC link.exe>'],
                                      target='x86_64-pc-windows-msvc',
                                      seconds=round(time.monotonic() - t, 1)), indent=1) + '\n', encoding='utf-8')
    print('built', DLL, sha256(DLL))


if __name__ == '__main__':
    main()
