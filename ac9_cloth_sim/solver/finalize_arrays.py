# SPDX-License-Identifier: GPL-3.0-or-later
"""The builder's long lists of rows as numpy arrays, made once before ModelBuilder.finalize.

Newton 1.6.0's finalize converts each list with np.asarray (tri_indices and edge_indices three or four times: the
topology check, the int32 copy and the warp array). On a real garment (49 591 particles, 96 032 triangles, 148 218
edges) those conversions took 0.30 of finalize's 0.48 s (experiments/claude_start_resume_2026-12-20, cProfile). A
list of equal-length rows of Python numbers goes through np.fromiter 3-6 times faster than np.asarray, to the same
float64 / int64 values np.asarray makes, so the warp arrays finalize writes are the same bytes.

Only the attributes below, only lists of AT_LEAST rows whose rows all have the same length; anything else (another
shape, a numpy row, a ragged list, a conversion error) stays a list for finalize to read as before.
"""
import itertools

import numpy as np

AT_LEAST = 1000
INTS = ('tri_indices', 'edge_indices', 'spring_indices')
FLOATS = ('tri_poses', 'tri_materials', 'tri_color', 'edge_bending_properties', 'tri_activations', 'tri_areas',
          'tri_opacity', 'edge_rest_angle', 'edge_rest_length', 'particle_mass', 'particle_radius')
_ROW = (list, tuple)
_SCALAR_F = (float, int, np.floating, np.integer)


class Rows(np.ndarray):
    """An array that is true when it has rows, as a list is (finalize asks `if self.edge_indices`)."""
    def __bool__(self):
        if self.ndim == 0:                    # a reduction of it (max, sum): a number, as numpy has it
            return bool(self.item())
        return len(self) > 0

    def __array_wrap__(self, obj, context=None, return_scalar=False):
        # what numpy makes of it (a reduction, a sum) is a plain array or a number, not Rows
        out = np.asarray(obj)
        return out[()] if return_scalar else out


def _shape(values):
    """The row shape of a list of rows (() for scalars) when every row has it, else None."""
    first = values[0]
    if isinstance(first, _ROW):
        if len(set(map(len, values))) != 1:
            return None
        inner = first[0] if len(first) else None
        if isinstance(inner, _ROW):
            flat = list(itertools.chain.from_iterable(values))
            if len(set(map(len, flat))) != 1 or any(isinstance(x, _ROW) for x in flat[0]):
                return None
            return (len(first), len(inner))
        return (len(first),)
    return () if isinstance(first, _SCALAR_F) else None


def to_array(values, dtype):
    """values as np.asarray(values) would make it (float64 / int64), or None to leave the list as it is."""
    shape = _shape(values)
    if shape is None:
        return None
    n = len(values)
    flat = values
    for _ in shape:
        flat = itertools.chain.from_iterable(flat)
    size = n * int(np.prod(shape)) if shape else n
    try:
        out = np.fromiter(flat, dtype, count=size)
    except (TypeError, ValueError, OverflowError):
        return None
    return out.reshape((n,) + shape).view(Rows)


def convert(builder, keep=False):
    """Replace the builder's long lists named above by arrays. keep: return {name: list} of the lists replaced (for
    check); else {name: None}, so no list outlives this call."""
    kept = {}
    for names, dtype in ((INTS, np.int64), (FLOATS, np.float64)):
        for name in names:
            values = getattr(builder, name, None)
            if not isinstance(values, list) or len(values) < AT_LEAST:
                continue
            if dtype is np.int64 and not isinstance(values[0], _ROW + (int, np.integer)):
                continue
            arr = to_array(values, dtype)
            if arr is None:
                continue
            kept[name] = values if keep else None
            setattr(builder, name, arr)
    return kept


# finalize leaves it unwritten (allocated, not filled): two finalizes of the same lists differ there too
UNSTABLE = frozenset({'particle_colors'})


def model_arrays(model):
    """Every warp array of the model as (dtype name, shape, bytes)."""
    out = {}
    for k, v in vars(model).items():
        if hasattr(v, 'numpy') and hasattr(v, 'dtype') and hasattr(v, 'shape'):
            try:
                a = v.numpy()
            except Exception:                 # noqa: BLE001 -- an array not readable on the host is not compared
                continue
            out[k] = (str(a.dtype), a.shape, a.tobytes())
    return out


def check(builder, kept, model):
    """AC9_FINALIZE_CHECK=1: finalize again from the lists, and the names of the model's arrays that differ."""
    for name, values in kept.items():
        setattr(builder, name, values)
    again = builder.finalize()
    a, b = model_arrays(model), model_arrays(again)
    return sorted(k for k in set(a) | set(b) if k not in UNSTABLE and a.get(k) != b.get(k))
