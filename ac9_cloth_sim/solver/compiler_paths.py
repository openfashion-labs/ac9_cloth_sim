# SPDX-License-Identifier: GPL-3.0-or-later
r"""The folders Warp hands to NVIDIA's CUDA compiler (NVRTC) and to its own file reads, in a spelling they can open.

On Windows, NVRTC and Warp's native code open a path given as bytes in the system code page, but Warp passes UTF-8.
A folder whose name has a character outside ASCII (a Windows user name in Japanese, or one such as "José") cannot be
opened, and every GPU run stopped before its first frame: "CUDA kernel build failed with error code 6" (NVRTC could
not open Warp's builtin.h, or its precompiled-header folder) or "... error code 18446744073709551615" (the kernel
cache). Three folders reach them:
  - Warp's own headers: the extension's site-packages, under the user's profile;
  - the precompiled-header folder: a new folder under TEMP, and NVRTC's own temporary files in TEMP;
  - the kernel cache: Warp shortens its default only for characters above U+00FF, and not one set by the user.

Each such folder is handed over as \\.\AC9P_<hash>: a name defined with DefineDosDeviceW in this Windows logon
session only (the way `subst` works, without a drive letter). It points at the same folder, writes nothing on disk,
is seen by no other user, and is gone at logoff; a solver process that finds the name already pointing at the
folder uses it as it is. The 8.3 short name was the first try: on a Japanese Windows the short name of a Japanese
folder name stays Japanese ("山田", "山田太~1"), so it is now only the fallback. The \\?\ form of the same name does
not work: NVRTC failed with it. Only the CUDA calls (build_cuda, load_cuda) see the names, per call: Warp's own
variables keep the long names, because the CPU compiler (LLVM) opens those as they are and failed through the device
names, and Warp turns a name it keeps back into the long one anyway (os.path.realpath). Only the solver process
changes: the files on disk and Blender's environment stay as they are. Warp's generated source names the Python files
in comments, so it is written in UTF-8 (_utf8_source). The names stay defined until logoff: one per folder (the
headers, TEMP, the kernel cache; the precompiled-header folder goes through TEMP's). Not covered: Warp's
build_cuda(llvm_cuda=True) (LLVM would get the device names; the add-on does not use it).

apply() does not import Warp: a solver process that never uses it (Lay on Edge) would pay its import (1.5 s on the
development PC) for nothing. When Warp is not imported yet, a one-time import hook makes the change right after
`import warp` has run, before any kernel can be built.

A folder with no ASCII spelling keeps its long name, and one MARK line says which folder: a run whose kernels are
already in the cache still works, and core/gpu_failure.py reads the line to tell the person what to move if the
build fails. Measured on the development PC with Warp 1.17.0 (2026-12-06): each of the three folders named "山田" or
"José" made the build fail; through the \\.\ names a plain and a tiled kernel compiled, and loaded from the cache on
the second run."""
import contextlib
import functools
import hashlib
import inspect
import os
import sys
import tempfile
import threading
import types

MARK = 'AC9: compiler path not ASCII: '      # followed by one of KINDS
KINDS = ('runtime', 'temp', 'cache', 'contract')
DEVICE_PREFIX = 'AC9P_'
_BS = chr(92)                                 # a backslash
DEVICE_ROOT = _BS * 2 + '.' + _BS             # the device form NVRTC opens (the long-path form failed)
LONG_PREFIX = _BS * 2 + '?' + _BS             # Warp's long-path prefix on its cache folder
NT_PREFIX = _BS + '??' + _BS                  # how QueryDosDeviceW shows a folder target

_marked = set()


def _mark(kind):
    """One line per kind and process, read by core/gpu_failure.py."""
    if kind in _marked:
        return
    _marked.add(kind)
    print(MARK + kind, flush=True)


def _plain(path):
    r"""The path without Warp's long-path prefix \\?\ (a device name cannot point at a prefixed path)."""
    return path[4:] if path.startswith(LONG_PREFIX) else path


def _kernel32():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.DefineDosDeviceW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR]
    k.DefineDosDeviceW.restype = wintypes.BOOL
    k.QueryDosDeviceW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    k.QueryDosDeviceW.restype = wintypes.DWORD
    return k, ctypes


def _device_target(k, ctypes, name):
    r"""What the session's device name points at ('\??\C:\...' for a folder), or None."""
    buf = ctypes.create_unicode_buffer(32768)
    n = k.QueryDosDeviceW(name, buf, len(buf))
    return buf.value if n else None


def _device_alias(path):
    r"""\\.\AC9P_<hash> for the existing folder `path`, defined for this logon session when it is not yet, or None."""
    if sys.platform != 'win32':
        return None
    target = os.path.normpath(_plain(path))
    if not os.path.isdir(target):
        return None
    name = DEVICE_PREFIX + hashlib.sha256(os.path.normcase(target).encode('utf-8')).hexdigest()[:16]
    k, ctypes = _kernel32()
    want = NT_PREFIX + target
    have = _device_target(k, ctypes, name)
    if have is None:
        if not k.DefineDosDeviceW(0x8, name, target):         # DDD_NO_BROADCAST_SYSTEM
            return None
        have = _device_target(k, ctypes, name)
    if have is None or os.path.normcase(have) != os.path.normcase(want):
        return None                       # a name of this session that points elsewhere: not ours to change
    alias = DEVICE_ROOT + name
    try:
        return alias if os.path.samefile(alias, target) else None
    except OSError:
        return None


def _short_path_name(path):
    """Windows' short (8.3) name of an existing path, or None."""
    if sys.platform != 'win32':
        return None
    from ctypes import wintypes
    k, ctypes = _kernel32()          # our own instance: Warp's appdirs calls the shared windll.kernel32 one
    get = k.GetShortPathNameW
    get.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    get.restype = wintypes.DWORD
    size = get(path, None, 0)
    if not size:
        return None
    buf = ctypes.create_unicode_buffer(size)
    n = get(path, buf, size)
    return buf.value if 0 < n < size else None


def ascii_alias(path, makers=None):
    """An ASCII spelling of the existing folder `path`: the path itself when it is ASCII, else its session device
    name, else its short name. When none is ASCII (not Windows, the name cannot be defined, no short name) the path
    comes back unchanged. `makers` stands in for the two in the tests."""
    if not path or path.isascii():
        return path
    for make in (makers if makers is not None else (_device_alias, _short_path_name)):
        try:
            s = make(path)
        except (OSError, AttributeError, ValueError):
            s = None
        if s and s.isascii():
            return s
    return path


def _original(fn):
    return getattr(fn, '__wrapped__', fn)


def _params(fn):
    return inspect.signature(_original(fn)).parameters


def contract_holds(build):
    """Whether Warp's build module still has the shape this file changes (Warp 1.17.0): the module variable
    `warp_home` that build_cuda reads for the header folder, build_cuda(cu_path, arch, output_path, pch_dir=) and
    load_cuda(input_path). A newer Warp that moved them makes the run go on unchanged, with a 'contract' MARK."""
    try:
        return (isinstance(getattr(build, 'warp_home', None), str)
                and 'warp_home' in _original(build.build_cuda).__code__.co_names
                and list(_params(build.build_cuda))[:3] == ['cu_path', 'arch', 'output_path']
                and 'pch_dir' in _params(build.build_cuda)
                and list(_params(build.load_cuda))[:1] == ['input_path'])
    except (AttributeError, TypeError, ValueError):
        return False


def _ascii_file(path, root, kind):
    """`path` (a file or folder Warp made) in ASCII: through the alias of `root` when it lies under it (the kernel
    cache: one name for every module), else through the alias of its own folder. Unchanged, with a MARK, when no
    ASCII spelling exists."""
    if not path or path.isascii():
        return path
    plain = os.path.normpath(_plain(path))
    if root:
        top = os.path.normpath(_plain(root))
        if os.path.normcase(plain).startswith(os.path.normcase(top) + os.sep):
            alias = ascii_alias(top)
            if alias.isascii() and plain[len(top):].isascii():
                return alias + plain[len(top):]
    head, tail = os.path.split(plain)
    alias = ascii_alias(head)
    if alias.isascii() and tail.isascii():
        return os.path.join(alias, tail)
    _mark(kind)
    return path


_env_lock = threading.Lock()
_env_users = 0
_env_saved = {}


@contextlib.contextmanager
def _ascii_temp_env(environ=None):
    """TEMP and TMP in ASCII while NVRTC runs: it writes its own temporary files there and could not build their
    names under a TEMP with "é" (Japanese happened to pass on a Japanese Windows). Only for the call: the solver's
    own folders under TEMP keep the spelling Blender gave (tempfile.gettempdir() is read before, in apply()).
    Warp may build modules on several threads: the first one in sets, the last one out puts the values back."""
    global _env_users
    env = os.environ if environ is None else environ
    with _env_lock:
        if _env_users == 0:
            _env_saved.clear()
            try:
                for key in ('TEMP', 'TMP'):
                    value = env.get(key)
                    if value and not value.isascii():
                        alias = ascii_alias(value)
                        if alias.isascii():
                            _env_saved[key] = value
                            env[key] = alias
                        else:
                            _mark('temp')
            except BaseException:
                env.update(_env_saved)          # nothing half-changed is left behind
                _env_saved.clear()
                raise
        _env_users += 1
    try:
        yield
    finally:
        with _env_lock:
            _env_users -= 1
            if _env_users == 0:
                env.update(_env_saved)
                _env_saved.clear()


def _with_home(cuda, build, home):
    """build_cuda reading `home` as warp_home, for this call only: a copy of the function over a copy of the module's
    names. The module itself keeps its folder: the CPU compiler (LLVM) reads it too, and failed through the device
    name ("CPU kernel build failed with error code -1"), while it opens the long name as it is."""
    if home == build.warp_home:
        return cuda
    names = dict(vars(build))
    names['warp_home'] = home
    fn = types.FunctionType(cuda.__code__, names, cuda.__name__, cuda.__defaults__, cuda.__closure__)
    fn.__kwdefaults__ = cuda.__kwdefaults__
    return fn


def _wrap_build_cuda(build, config):
    cuda = build.build_cuda
    if getattr(cuda, '_ac9_ascii', False):
        return

    def ascii_args(cu_path, output_path, pch_dir):
        root = getattr(config, 'kernel_cache_dir', None)
        cu_path = _ascii_file(cu_path, root, 'cache')
        output_path = _ascii_file(output_path, root, 'cache')
        # Warp's wp_pch_<random> folder under TEMP, through TEMP's own name (one name, not one per compile)
        pch_dir = _ascii_file(pch_dir, None, 'temp')
        home = ascii_alias(build.warp_home)
        if not home.isascii():
            _mark('runtime')
        return _with_home(cuda, build, home), cu_path, output_path, pch_dir

    @functools.wraps(cuda)
    def build_cuda(cu_path, arch, output_path, *args, pch_dir=None, **kwargs):
        try:
            fn, cu, out, pch = ascii_args(cu_path, output_path, pch_dir)
        except Exception as e:   # noqa: BLE001 - a Warp that passes something else: its own call, unchanged
            _rewrite_failed(e)
            return cuda(cu_path, arch, output_path, *args, pch_dir=pch_dir, **kwargs)
        with _ascii_temp_env():
            return fn(cu, arch, out, *args, pch_dir=pch, **kwargs)
    build_cuda._ac9_ascii = True
    build.build_cuda = build_cuda


def _rewrite_failed(e):
    """A call whose paths could not be rewritten goes to Warp as it came (an ASCII folder builds as before); one
    'contract' MARK and the reason, once per process."""
    if 'contract' not in _marked:
        _mark('contract')
        print('AC9: compiler_paths could not rewrite a call:', repr(e), flush=True)


def _wrap_load_cuda(build, config):
    load = build.load_cuda
    if getattr(load, '_ac9_ascii', False):
        return

    @functools.wraps(load)
    def load_cuda(input_path, *args, **kwargs):
        try:
            path = _ascii_file(input_path, getattr(config, 'kernel_cache_dir', None), 'cache')
        except Exception as e:   # noqa: BLE001 - as in build_cuda
            _rewrite_failed(e)
            path = input_path
        return load(path, *args, **kwargs)
    load_cuda._ac9_ascii = True
    build.load_cuda = load_cuda


def _utf8_open(file, mode='r', buffering=-1, encoding=None, *args, **kwargs):
    if encoding is None and 'b' not in mode and any(c in mode for c in 'wax'):
        encoding = 'utf-8'
    return open(file, mode, buffering, encoding, *args, **kwargs)


def _utf8_source(context):
    r"""Warp writes each module's source in the system code page, and the source names the Python files it came from
    in comments ("// C:\Users\<name>\...\mesh.py"): a name outside that code page ("José" on a Japanese Windows, a
    Japanese name on an English one) stopped the build with a UnicodeEncodeError. Text files that Warp's context
    module writes are UTF-8 here, which both compilers read; its reads are unchanged."""
    if context is not None and getattr(context, 'open', None) is not _utf8_open:
        context.open = _utf8_open


class _AfterImport:
    """A meta path finder that runs `then()` right after the top-level module `name` has run, once. It only finds the
    module the way the regular import would (PathFinder) and leaves it to the regular import when it cannot."""

    def __init__(self, name, then):
        self.name, self.then = name, then

    def find_spec(self, fullname, path=None, target=None):
        if fullname != self.name:
            return None
        import importlib.machinery
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.loader is None or not hasattr(spec.loader, 'exec_module'):
            return None
        run, finder = spec.loader.exec_module, self

        def exec_module(module):
            run(module)
            finder.remove()
            finder.then()
        spec.loader.exec_module = exec_module    # this spec's own loader (a new one per find)
        return spec

    def remove(self):
        with contextlib.suppress(ValueError):
            sys.meta_path.remove(self)


_hook_lock = threading.Lock()


def _after_import(name, then):
    """`then()` right after `import <name>` (once, the first hook for a name wins)."""
    with _hook_lock:
        if not any(isinstance(f, _AfterImport) and f.name == name for f in sys.meta_path):
            sys.meta_path.insert(0, _AfterImport(name, then))


def apply(build=None, config=None, context=None):
    """Make this process's Warp hand ASCII paths to the CUDA compiler and loader. Call it before the first kernel is
    built (right after runtime_guard.verify_actual_environment() in each solver process); calling it again changes
    nothing. With Warp not imported yet it only sets the hook (_AfterImport), and the change is made right after
    `import warp`. Warp's own variables keep their values: only the CUDA calls see the aliases. Never raises: a failure here
    leaves Warp as it was. `build`, `config` and `context` stand in for Warp's in the tests."""
    if build is None and sys.platform != 'win32':
        return
    try:
        if build is None:
            if 'warp' not in sys.modules:
                _after_import('warp', apply)      # Warp is not in yet: right after `import warp`, not before
                return
            import warp
            import warp._src.build as build
            import warp._src.context as context
            config = warp.config
        if not contract_holds(build):
            _mark('contract')
            return
        tempfile.gettempdir()      # fixed now, before TEMP is ever changed for a compile (_ascii_temp_env)
        _wrap_build_cuda(build, config)
        _wrap_load_cuda(build, config)
        _utf8_source(context)
    except Exception as e:   # noqa: BLE001 - the run goes on as without this file
        _mark('contract')
        print('AC9: compiler_paths.apply failed:', repr(e), flush=True)
