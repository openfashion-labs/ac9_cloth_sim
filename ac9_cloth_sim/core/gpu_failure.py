# SPDX-License-Identifier: GPL-3.0-or-later
"""Why a solver run that left no run log failed, when the GPU is the cause: read the run's console output.

A CUDA driver older than the CUDA toolkit Warp is built with makes Warp build the kernels itself (CUBIN) instead of
handing them to the driver, and fall back from parts of graph capture; the add-on is tested on drivers at or above
the toolkit. A kernel build that fails there says only "stage 1 failed", which tells the user nothing to do. Warp
prints its toolkit and the driver at start ("CUDA Toolkit 12.9, Driver 12.2"), so the message can ask for a driver
update and say which version is needed. A driver as new as the toolkit builds the kernels itself (PTX JIT) and can
fail too: that is the add-on's fault, and a driver update will not help. A build can also fail because a folder the
CUDA compiler must open has a character outside ASCII in its path and no ASCII name could be made for it
(solver/compiler_paths.py writes which one): then the message names what to move. No Blender import: tested on its
own (tests/test_gpu_failure.py).
"""
import os
import re

# solver/newton_vbd.py writes this and stops when Warp has no CUDA device (it would run on the CPU for many minutes)
NO_GPU = 'AC9: no CUDA device'
VERSIONS = re.compile(r'CUDA Toolkit (\d+)\.(\d+), Driver (\d+)\.(\d+)')
# what Warp writes when the GPU side cannot build or load a kernel, or cannot use the driver at all
BUILD_FAILED = ('CUDA kernel build failed', 'ptxas error', 'NVRTC_ERROR', 'insufficient CUDA driver version',
                'CUDA driver not found', 'PTX JIT compilation failed', 'Failed to load CUDA module',
                NO_GPU)
TOOLKIT = re.compile(r'CUDA Toolkit (\d+)\.(\d+)')
# solver/compiler_paths.py MARK (kept equal by tests/test_compiler_paths.py); 'contract' is the add-on's own fault
PATH_MARK = 'AC9: compiler path not ASCII: '
PATH_KINDS = ('runtime', 'temp', 'cache')
# what NVRTC and Warp write for each of those folders, for a run without the mark line (see _path_kind)
PATH_TEXTS = (('runtime', 'cannot open source file "builtin.h"'), ('temp', 'invalid PCH directory'),
              ('temp', 'cannot build temporary file name'), ('cache', 'Warp error: Failed to open file'))
TAIL = 400_000          # the last bytes of each file are enough: Warp's start line and the traceback


def _read_tail(path):
    try:
        with open(path, 'rb') as f:
            f.seek(0, os.SEEK_END)
            n = f.tell()
            f.seek(max(0, n - TAIL))
            head = b''
            if n > TAIL:            # Warp's start line is at the very top of a long file
                f.seek(0)
                head = f.read(4096)
                f.seek(n - TAIL)
            return (head + f.read()).decode('utf-8', 'replace')
    except OSError:
        return ''


def _path_kind(text):
    """Which folder the compiler could not open because of its non-ASCII path, or None."""
    for kind in PATH_KINDS:
        if PATH_MARK + kind in text:
            return kind
    # without the mark (the solver found an ASCII name, or none was needed) these words have other causes too: only a
    # line that itself names a non-ASCII path counts, so a person whose folders are ASCII keeps the add-on's message
    for kind, words in PATH_TEXTS:
        if words in text and any(words in line and not line.isascii() for line in text.splitlines()):
            return kind
    return None


def diagnose(paths):
    """{'driver': (major, minor) or None, 'toolkit': ... or None, 'old_driver': bool, 'no_gpu': bool, 'path': 'runtime' |
    'temp' | 'cache' | None} when the output shows the GPU could not build or load the simulation's kernels, or that no
    CUDA device could be used at all (no NVIDIA driver, or one too old for Warp: the solver stops rather than run on the
    CPU), else None. 'path' names the folder whose non-ASCII path the compiler could not open."""
    text = '\n'.join(_read_tail(p) for p in paths if p)
    if not any(m in text for m in BUILD_FAILED):
        return None
    found = VERSIONS.search(text)
    toolkit = driver = None
    if found:
        toolkit = (int(found.group(1)), int(found.group(2)))
        driver = (int(found.group(3)), int(found.group(4)))
    elif TOOLKIT.search(text):       # 'CUDA Toolkit 12.9, CUDA driver not available': no driver version to show
        t = TOOLKIT.search(text)
        toolkit = (int(t.group(1)), int(t.group(2)))
    old = driver is not None and toolkit is not None and driver < toolkit
    return {'driver': driver, 'toolkit': toolkit, 'old_driver': old or 'insufficient CUDA driver version' in text,
            'no_gpu': NO_GPU in text, 'path': _path_kind(text)}


# what Warp and CUDA write when the GPU has no memory left for the model (Fast Simulation Start keeps about 0.5 GB
# more per garment: the kept Live model and the Live built ahead). Warp's "Failed to allocate memory during graph capture because memory pools ..." is
# not this: it names no size
OUT_OF_MEMORY = re.compile(r"Failed to allocate \d+ bytes on device 'cuda|out of memory|cudaErrorMemoryAllocation|"
                           r"CUDA_ERROR_OUT_OF_MEMORY")


def out_of_memory(paths):
    """True when the output shows the GPU ran out of memory."""
    return any(OUT_OF_MEMORY.search(_read_tail(p)) for p in paths if p)


def version_text(v):
    return f"{v[0]}.{v[1]}" if v else "?"
