# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind mapped NumPy views to storage buffers owned by the headless Vulkan device."""

import ctypes as ct
import os
from pathlib import Path

import numpy as np


class Device:
    def __init__(self, arrays):
        here = Path(__file__).resolve().parent
        folder = next(
            (
                d
                for d in (here, here.parents[2] / ".venv/vulkan-build")
                if (d / "libac9compute.so").is_file() and (d / "cloth.spv").is_file()
            ),
            None,
        )
        if folder is None:
            raise RuntimeError(
                "Install the Linux Compute ZIP or build its Vulkan library and shader."
            )
        lib = self.lib = ct.CDLL(str(folder / "libac9compute.so"))
        buf = ct.c_void_p
        lib.ac9_vk_open.argtypes = [
            ct.c_char_p,
            ct.POINTER(ct.c_uint64),
            ct.POINTER(buf),
            ct.POINTER(ct.c_char),
            ct.POINTER(ct.c_uint32),
        ]
        lib.ac9_vk_open.restype = buf
        lib.ac9_vk_record.argtypes = [buf, buf, ct.c_size_t]
        lib.ac9_vk_step.argtypes = [buf]
        lib.ac9_vk_close.argtypes = [buf]
        lib.ac9_vk_close.restype = None
        lib.ac9_vk_error.restype = ct.c_char_p
        sizes = (ct.c_uint64 * len(arrays))(*(max(16, a.nbytes) for a in arrays))
        maps = (buf * len(arrays))()
        name = ct.create_string_buffer(256)
        kind = ct.c_uint32()
        self.handle = lib.ac9_vk_open(
            os.fsencode(folder / "cloth.spv"), sizes, maps, name, ct.byref(kind)
        )
        if not self.handle:
            self.fail()
        self.info = {
            "backend": "vulkan",
            "name": name.value.decode(errors="replace"),
            "software": kind.value == 4,
            "device_type": kind.value,
        }
        self.views = []
        try:
            for src, ptr, size in zip(arrays, maps, sizes):
                memory = (ct.c_char * size).from_address(ptr)
                view = np.ndarray(src.shape, src.dtype, buffer=memory)
                view[:] = src
                self.views.append(view)
        except BaseException:
            self.close()
            raise

    def fail(self):
        raise RuntimeError(self.lib.ac9_vk_error().decode(errors="replace"))

    def record(self, steps):
        commands = np.ascontiguousarray(steps, dtype=np.uint32).reshape(-1, 3)
        if self.lib.ac9_vk_record(self.handle, commands.ctypes.data, len(commands)):
            self.fail()

    def step(self):
        if self.lib.ac9_vk_step(self.handle):
            self.fail()

    def close(self):
        if self.handle:
            self.views.clear()
            self.lib.ac9_vk_close(self.handle)
            self.handle = None
