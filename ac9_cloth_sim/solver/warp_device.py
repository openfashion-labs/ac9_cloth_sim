# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind the selected Warp device before model construction or graph capture."""
import os


def select(wp):
    backend = os.environ.get('AC9_COMPUTE_BACKEND')
    if not backend and os.environ.get('AC9_REQUIRE_HIP') == '1':
        backend = 'HIP'
    if backend == 'CPU':
        wp.set_device('cpu')
    elif backend in ('HIP', 'CUDA'):
        for device in wp.get_cuda_devices():
            if bool(getattr(device, 'is_hip', False)) == (backend == 'HIP'):
                wp.set_device(device)
                break
        else:
            raise SystemExit(f"No {backend} device is available in the selected Newton Python runtime.")
    elif backend:
        raise SystemExit(f"Unsupported Newton compute backend: {backend}")
    return wp.get_device()
