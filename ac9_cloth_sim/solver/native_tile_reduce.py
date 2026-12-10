# SPDX-License-Identifier: Apache-2.0
"""Warp native function bodies for AC9's packed per-particle reductions."""


def sum_lanes(width):
    # The force (vec3) and Hessian (mat33) use the same tree. Each tile's
    # first lane consumes its sum. Shuffle every lane before testing tile bounds.
    return f"""
#if defined(__HIP_DEVICE_COMPILE__)
    const auto active = __activemask();
    auto sum = value;
    for (int offset = {width} / 2; offset > 0; offset /= 2) {{
        auto other = wp::warp_shuffle_down(sum, offset, active);
        if ((threadIdx.x % {width}) + offset < {width})
            sum = wp::add(sum, other);
    }}
    return sum;
#elif defined(__CUDA_ARCH__)
    unsigned int mask = {(1 << width) - 1}u << (threadIdx.x & {32 - width});
    return wp::warp_reduce(value, [](auto x, auto y) {{ return wp::add(x, y); }}, mask);
#else
    return value;
#endif
"""
