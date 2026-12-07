# SPDX-License-Identifier: GPL-3.0-or-later
"""solver/compiler_paths.py: the folders Warp hands to the CUDA compiler get an ASCII spelling, once, without raising.
Run: python tests/test_compiler_paths.py (no Blender, no GPU; Warp's own shape is checked when warp can be imported)."""
import contextlib
import io
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'solver'))
sys.path.insert(0, os.path.join(ROOT, 'core'))
import compiler_paths as CP  # noqa: E402
import gpu_failure  # noqa: E402

JA = '\u65e5\u672c\u8a9e'      # a Japanese folder name
SHORT = 'C:/AC9SHO~1'

# Warp 1.17.0's warp/_src/build.py, the names compiler_paths.py touches
FAKE_BUILD = '''
warp_home = "C:/Users/%s/site-packages/warp"
seen = {}
def build_cuda(cu_path, arch, output_path, *, pch_dir=None, config="release"):
    seen["include"] = warp_home + "/native"
    seen["cu"], seen["out"], seen["pch_dir"] = cu_path, output_path, pch_dir
def build_cpu(obj_path, cpp_path):
    seen["cpu_include"] = warp_home + "/native"
def load_cuda(input_path, device):
    seen["load"] = input_path
def init_kernel_cache(path=None):
    config.kernel_cache_dir = path or "C:/Users/%s/AppData/Local/NVIDIA/warp/Cache/1.17.0"
''' % (JA, JA)


def fake_warp():
    config = types.SimpleNamespace(kernel_cache_dir=None)
    build = types.ModuleType('fake_build')
    build.config = config
    exec(compile(FAKE_BUILD, 'fake_build', 'exec'), build.__dict__)
    context = types.ModuleType('fake_context')
    return build, config, context


def run(fn):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn()
    return out.getvalue()


def raises_any(path):
    raise OSError('the name cannot be defined')


def short_ok(path):
    return SHORT + '/' + str(len(path))      # ASCII, different per folder


def edge_cases():
    """_ascii_file's prefix test, TEMP under threads and after a failure, the UTF-8 writes' other modes."""
    real_short, real_device = CP._short_path_name, CP._device_alias
    try:
        CP._device_alias = lambda p: None
        CP._short_path_name = lambda p: 'C:/AC9DEV'
        CP._marked.clear()
        root = 'C:/Users/' + JA + '/Cache'
        # under the root: the root's name, whatever the spelling (\\?\, case, slashes)
        for path in (CP.LONG_PREFIX + 'C:\\Users\\' + JA + '\\Cache\\m\\a.ptx', root.upper() + '/m/a.ptx'):
            got = CP._ascii_file(path, root, 'cache')
            assert got.isascii() and got.lower().endswith(os.sep + 'm' + os.sep + 'a.ptx'), (path, got)
        # a folder beside the root with the same start is not under it: its own folder's name
        got = CP._ascii_file(root + 'X/a.ptx', root, 'cache')
        assert got == os.path.join('C:/AC9DEV', 'a.ptx'), got
        # a non-ASCII file name cannot be spelled through a folder's name: kept, one mark
        out = run(lambda: CP._ascii_file(root + '/m/' + JA + '.ptx', root, 'cache'))
        assert out == CP.MARK + 'cache\n', out
        CP._marked.clear()

        # TEMP: eight threads in and out together leave the values as they were
        import threading
        env = {'TEMP': 'C:/Users/%s/Temp' % JA, 'TMP': 'C:/Users/%s/Temp' % JA}
        start, seen = threading.Barrier(8), []

        def worker():
            start.wait()
            for _ in range(50):
                with CP._ascii_temp_env(env):
                    seen.append(env['TEMP'].isascii())
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert all(seen) and len(seen) == 400 and env['TEMP'] == 'C:/Users/%s/Temp' % JA and CP._env_users == 0
        # a failure while setting: nothing half-changed is left, the next entry starts clean
        CP._short_path_name = lambda p: 1 / 0 if p.endswith('Tmp2') else 'C:/AC9DEV'
        env = {'TEMP': 'C:/Users/%s/Temp' % JA, 'TMP': 'C:/Users/%s/Tmp2' % JA}
        try:
            with CP._ascii_temp_env(env):
                raise AssertionError('entered')
        except ZeroDivisionError:
            pass
        assert env == {'TEMP': 'C:/Users/%s/Temp' % JA, 'TMP': 'C:/Users/%s/Tmp2' % JA} and CP._env_users == 0, env
    finally:
        CP._short_path_name, CP._device_alias = real_short, real_device
        CP._marked.clear()

    # _utf8_open: every text write in UTF-8 (positional or keyword mode), an explicit encoding wins, reads unchanged
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'm.cu')
        with CP._utf8_open(f, mode='x') as s:
            s.write('\u00e9')
        with CP._utf8_open(f, 'a') as s:
            s.write(JA)
        assert open(f, 'rb').read() == ('\u00e9' + JA).encode('utf-8')
        with CP._utf8_open(f, 'w', encoding='utf-16') as s:
            s.write('a')
        assert open(f, 'rb').read() == 'a'.encode('utf-16')


def hook_after_import():
    """apply() without Warp imported only sets a hook; the change runs right after the module's own body."""
    import importlib
    with tempfile.TemporaryDirectory() as d:
        name = 'ac9_fake_warp_%d' % os.getpid()
        os.makedirs(os.path.join(d, name))
        with open(os.path.join(d, name, '__init__.py'), 'w') as f:
            f.write('body_ran = True\n')
        calls = []
        CP._after_import(name, lambda: calls.append(sys.modules[name].body_ran))
        CP._after_import(name, lambda: calls.append('second'))          # one hook per name
        assert not calls
        sys.path.insert(0, d)
        try:
            importlib.import_module(name)
        finally:
            sys.path.remove(d)
            sys.modules.pop(name, None)
        assert calls == [True], calls
        assert not any(isinstance(h, CP._AfterImport) and h.name == name for h in sys.meta_path)
        # a module the hook cannot find is left to the regular import (here: none, so ImportError as usual)
        CP._after_import(name + '_missing', lambda: calls.append('missing'))
        try:
            importlib.import_module(name + '_missing')
        except ImportError:
            pass
        assert calls == [True]
        for h in [h for h in sys.meta_path if isinstance(h, CP._AfterImport) and h.name == name + '_missing']:
            h.remove()


def main():
    # the mark is the one core/gpu_failure.py reads, and every folder it names is one compiler_paths.py writes
    assert CP.MARK == gpu_failure.PATH_MARK
    assert set(gpu_failure.PATH_KINDS) <= set(CP.KINDS) and 'contract' not in gpu_failure.PATH_KINDS

    # ascii_alias: ASCII stays, a short name replaces, no / non-ASCII / failing short name keeps the path
    assert CP.ascii_alias('C:/plain', makers=(lambda p: 1 / 0,)) == 'C:/plain'
    assert CP.ascii_alias('', makers=(short_ok,)) == ''
    assert CP.ascii_alias('C:/' + JA, makers=(lambda p: SHORT,)) == SHORT
    assert CP.ascii_alias('C:/' + JA, makers=(lambda p: None,)) == 'C:/' + JA
    assert CP.ascii_alias('C:/' + JA, makers=(lambda p: 'C:/' + JA,)) == 'C:/' + JA
    # the session device name first; the short name only when that gives no ASCII spelling
    assert CP.ascii_alias('C:/' + JA, makers=(lambda p: 'DEV', lambda p: SHORT)) == 'DEV'
    assert CP.ascii_alias('C:/' + JA, makers=(lambda p: None, lambda p: SHORT)) == SHORT
    assert CP.ascii_alias('C:/' + JA, makers=(raises_any, lambda p: SHORT)) == SHORT
    def raises(p):
        raise OSError('no such folder')
    assert CP.ascii_alias('C:/Jos\u00e9', makers=(raises,)) == 'C:/Jos\u00e9'

    real_short, real_device = CP._short_path_name, CP._device_alias
    try:
        # every folder has a short name (the device name stands aside)
        CP._short_path_name = short_ok
        CP._device_alias = lambda p: None
        CP._marked.clear()
        build, config, context = fake_warp()
        home = build.warp_home
        out = run(lambda: CP.apply(build, config, context))
        assert out == '', out
        assert build.warp_home == home       # Warp's own names stay: the CPU compiler reads them as they are
        cuda, load = build.build_cuda, build.load_cuda
        build.init_kernel_cache()                       # wp.init()
        cache = config.kernel_cache_dir
        mod = cache + '/wp_mod_abc_p1_t2'
        build.build_cuda(mod + '/m.cu', 120, mod + '/m.ptx', pch_dir='C:/Users/%s/Temp/wp_pch_x' % JA)
        seen = build.seen
        assert seen['include'].startswith(SHORT) and seen['pch_dir'].isascii(), seen
        assert seen['cu'].isascii() and seen['out'].isascii() and seen['cu'].endswith('wp_mod_abc_p1_t2' + os.sep + 'm.cu'), seen
        assert seen['cu'].startswith(short_ok(os.path.normpath(cache))), seen     # through the cache root's alias
        assert config.kernel_cache_dir == cache and build.warp_home == home
        build.build_cpu('o.obj', 'm.cpp')
        assert build.seen['cpu_include'] == home + '/native'
        build.load_cuda(cache + '/wp_mod_abc/m.ptx', None)
        assert build.seen['load'].isascii(), build.seen
        build.load_cuda('C:/plain/m.ptx', None)
        assert build.seen['load'] == 'C:/plain/m.ptx'
        build.build_cuda('a.cu', 120, 'a.ptx', pch_dir=None)        # CUDA 13: no precompiled headers
        assert build.seen['pch_dir'] is None and build.seen['cu'] == 'a.cu'
        # Warp's source files are written in UTF-8 (they name the Python files in comments); reads are unchanged
        assert context.open is CP._utf8_open
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'm.cu')
            with context.open(f, 'w') as s:
                s.write('// C:/Users/Jos\u00e9/' + JA + '\n')
            assert open(f, 'rb').read().decode('utf-8').replace(chr(13), '') == '// C:/Users/Jos\u00e9/' + JA + '\n'
            with context.open(f, 'rb') as s:
                assert s.read().startswith(b'//')
        # a second call (the entry, then newton_vbd.py) changes nothing and does not wrap twice
        out = run(lambda: CP.apply(build, config, context))
        assert out == '' and build.build_cuda is cuda and build.load_cuda is load
        assert CP.contract_holds(build)
        # a Warp that passes something other than a str: its own call goes through unchanged, one 'contract' mark
        import pathlib
        odd = pathlib.PurePosixPath(cache + '/m/m.cu')
        out = run(lambda: (build.build_cuda(odd, 120, 'a.ptx', pch_dir=None), build.build_cuda(odd, 120, 'a.ptx')))
        assert out.startswith(CP.MARK + 'contract\n') and out.count('could not rewrite') == 1, out
        assert build.seen['cu'] is odd and build.seen['include'] == home + '/native', build.seen
        out = run(lambda: build.load_cuda(odd, None))
        assert out == '' and build.seen['load'] is odd, out
        CP._marked.clear()

        # TEMP/TMP in ASCII only while NVRTC runs, back after the last of nested (threaded) builds
        env = {'TEMP': 'C:/Users/%s/Temp' % JA, 'TMP': 'C:/plain'}
        with CP._ascii_temp_env(env):
            assert env['TEMP'].isascii() and env['TMP'] == 'C:/plain', env
            with CP._ascii_temp_env(env):
                pass
            assert env['TEMP'].isascii(), env
        assert env == {'TEMP': 'C:/Users/%s/Temp' % JA, 'TMP': 'C:/plain'}, env

        # no ASCII spelling at all: the paths stay, one mark per folder and process
        CP._short_path_name = lambda p: None
        CP._marked.clear()
        build, config, context = fake_warp()
        build.init_kernel_cache()
        out = run(lambda: CP.apply(build, config, context))
        assert out == '', out
        cache = config.kernel_cache_dir
        out = run(lambda: [build.build_cuda(cache + '/m/m.cu', 120, cache + '/m/m.ptx', pch_dir='C:/' + JA)
                           for _ in range(2)])
        assert out == CP.MARK + 'cache\n' + CP.MARK + 'temp\n' + CP.MARK + 'runtime\n', out
        assert build.seen['pch_dir'] == 'C:/' + JA and build.seen['include'].startswith('C:/Users/' + JA)

        # a Warp whose build module moved: nothing changes, a 'contract' mark, no exception
        CP._short_path_name = short_ok
        CP._marked.clear()
        build, config, context = fake_warp()
        del build.warp_home
        out = run(lambda: CP.apply(build, config, context))
        assert out == CP.MARK + 'contract\n' and not hasattr(context, 'open'), out
        build, config, context = fake_warp()
        exec(compile('def build_cuda(cu_path, arch, output_path, *, config="release"):\n'     # no pch_dir any more
                     '    return warp_home\n', 'fake_build', 'exec'), build.__dict__)
        CP._marked.clear()
        out = run(lambda: CP.apply(build, config, context))
        assert out == CP.MARK + 'contract\n' and not getattr(build.build_cuda, '_ac9_ascii', False), out
        build, config, context = fake_warp()
        exec(compile('def load_cuda(path, device):\n    return path\n', 'fake_build', 'exec'), build.__dict__)
        CP._marked.clear()
        out = run(lambda: CP.apply(build, config, context))
        assert out == CP.MARK + 'contract\n', out
    finally:
        CP._short_path_name, CP._device_alias = real_short, real_device
        CP._marked.clear()

    edge_cases()
    hook_after_import()

    # Windows: a real session device name for a Japanese folder, reused, and the files read through it
    if sys.platform == 'win32':
        with tempfile.TemporaryDirectory() as d:
            folder = os.path.join(d, JA)
            os.makedirs(folder)
            with open(os.path.join(folder, 'builtin.h'), 'w') as f:
                f.write('// header\n')
            alias = CP._device_alias(folder)
            try:
                assert alias and alias.isascii() and alias.startswith(CP.DEVICE_ROOT + CP.DEVICE_PREFIX), alias
                assert open(os.path.join(alias, 'builtin.h')).read() == '// header\n'
                assert CP._device_alias(folder) == alias                         # the same name, not defined again
                assert CP._device_alias(CP.LONG_PREFIX + folder) == alias        # Warp's prefixed spelling too
                assert CP.ascii_alias(folder) == alias
                assert CP._device_alias(os.path.join(folder, 'missing')) is None
            finally:
                if alias:
                    k, _ctypes = CP._kernel32()
                    k.DefineDosDeviceW(0x2 | 0x4 | 0x8, alias[len(CP.DEVICE_ROOT):], folder)   # remove ours
            assert not os.path.exists(os.path.join(alias, 'builtin.h'))         # removed: nothing left behind

    # every solver process calls apply() right after its environment check (before any kernel is built)
    solver = os.path.join(ROOT, 'solver')
    entries = []
    for name in sorted(os.listdir(solver)):
        if not name.endswith('.py'):
            continue
        lines = open(os.path.join(solver, name), encoding='utf-8').read().splitlines()
        for i, line in enumerate(lines):
            if line == 'verify_actual_environment()':
                entries.append(name)
                assert lines[i + 1] == 'from compiler_paths import apply as _ascii_compiler_paths', name
                assert lines[i + 2].startswith('_ascii_compiler_paths()'), name
    assert len(entries) >= 5, entries

    # the real Warp still has the shape compiler_paths.py changes (red on the day Warp is updated and it moved)
    hooked = sys.platform == 'win32' and 'warp' not in sys.modules
    if hooked:
        # as an entry calls it: Warp not imported yet, so apply() only sets the hook and imports nothing
        CP._marked.clear()
        assert run(CP.apply) == '' and 'warp' not in sys.modules
        assert any(isinstance(h, CP._AfterImport) and h.name == 'warp' for h in sys.meta_path)
    try:
        import warp._src.build as real_build
    except ImportError:
        print('test_compiler_paths: warp not importable here, its shape not checked')
        for h in [h for h in sys.meta_path if isinstance(h, CP._AfterImport)]:
            h.remove()
    else:
        if hooked:      # the hook made the change as `import warp` finished
            assert getattr(real_build.build_cuda, '_ac9_ascii', False) and real_build.load_cuda._ac9_ascii
            assert not any(isinstance(h, CP._AfterImport) for h in sys.meta_path) and not CP._marked, CP._marked
        import dis
        cuda = CP._original(real_build.build_cuda)
        assert not any(i.opname == 'STORE_GLOBAL' for i in dis.get_instructions(cuda)), \
            'build_cuda writes a module name now: the per-call copy (_with_home) would lose it'
        assert CP.contract_holds(real_build), 'Warp moved warp_home / build_cuda(cu_path, arch, output_path, pch_dir) ' \
                                              '/ load_cuda(input_path)'
        # context.py calls them through the module (so the wrappers are seen) and writes the source with open()
        import inspect as _inspect
        import warp._src.context as real_context
        src = _inspect.getsource(real_context.Module)
        assert 'warp._src.build.build_cuda(' in src and 'warp._src.build.load_cuda(' in src, \
            'Warp no longer calls build_cuda / load_cuda through its module: the ASCII names would not be used'
        assert 'with open(source_code_path, "w")' in src, 'Warp writes the kernel source another way: UTF-8 not applied'
    print('ok test_compiler_paths')


if __name__ == '__main__':
    main()
