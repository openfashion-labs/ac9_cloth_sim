"""dress.garment_object written in place (dress._IN_PLACE_WRITE: the arrays put straight into the garment's own mesh)
gives the same mesh as a new one made by from_pydata: points, faces, edges in the same order, UVs, pieces, smooth
shading, the topology properties. Blender (background):
blender -b --factory-startup --python tests/test_garment_write_same.py -- <folder holding the add-on> <out.json>"""
import json
import os
import sys

import bpy
import numpy as np

from pathlib import Path

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
sys.path.insert(0, ARGS[0] if ARGS else str(Path(__file__).resolve().parents[2]))
OUT = next((a for a in ARGS[1:] if a.endswith('.json')), None)
import ac9_cloth_sim as pkg                                  # noqa: E402
if not hasattr(bpy.types, 'AC9_OT_SimDress'):
    pkg.register()
from ac9_cloth_sim import dress as D                         # noqa: E402
RESULT = {'cases': [], 'failed': []}


def grid(n, z):
    xs, ys = np.meshgrid(np.arange(n, dtype=float) * 7.3, np.arange(n, dtype=float) * 5.1)
    flat = np.c_[xs.ravel(), ys.ravel()]
    F = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            F += [[a, a + 1, a + n + 1], [a, a + n + 1, a + n]]
    F = np.asarray(F)
    fp = (np.arange(len(F)) * 2 // len(F)).astype(np.int64)
    X = np.c_[flat, np.sin(flat[:, 0] * 0.1) * z + 0.123456789]
    return flat, F, fp, X


def read(me):
    def arr(coll, attr, n, dt, k=1):
        a = np.empty(n * k, dt)
        coll.foreach_get(attr, a)
        return a
    uv = me.uv_layers['UVMap']
    return {'co': arr(me.vertices, 'co', len(me.vertices), np.float32, 3),
            'loops': arr(me.loops, 'vertex_index', len(me.loops), np.int32),
            'starts': arr(me.polygons, 'loop_start', len(me.polygons), np.int32),
            'totals': arr(me.polygons, 'loop_total', len(me.polygons), np.int32),
            'edges': arr(me.edges, 'vertices', len(me.edges), np.int32, 2),
            'smooth': arr(me.polygons, 'use_smooth', len(me.polygons), bool),
            'uv': arr(uv.data, 'uv', len(uv.data), np.float32, 2),
            'piece': arr(me.attributes['ac9_piece'].data, 'value', len(me.polygons), np.int32),
            'topology': str(me.get(D.TOPOLOGY_PROP)), 'attrs': str(me.get(D.TOPOLOGY_ATTRS_PROP)),
            'sharp': me.attributes.get('sharp_face') is not None and bool(
                arr(me.attributes['sharp_face'].data, 'value', len(me.polygons), bool).any())}


names = ['A', 'B']
for n, z in ((3, 1.0), (40, 25.0)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    pkg.register() if not hasattr(bpy.types.Scene, 'ac9_cloth_sim') else None
    flat0, F0, fp0, X0 = grid(n - 1 if n > 3 else 2, 3.0)
    flat, F, fp, X = grid(n, z)
    D.garment_object(bpy.context, 'new_one', flat, F, fp, X, names)
    want = read(bpy.data.objects['new_one'].data)
    D.garment_object(bpy.context, 'in_place', flat0, F0, fp0, X0, names)
    uid = bpy.data.objects['in_place'].data.session_uid
    D._IN_PLACE_WRITE[0] = True
    try:
        D.garment_object(bpy.context, 'in_place', flat, F, fp, X, names)
    finally:
        D._IN_PLACE_WRITE[0] = False
    me = bpy.data.objects['in_place'].data
    got = read(me)
    differ = [k for k in want if not (np.array_equal(want[k], got[k]) if isinstance(want[k], np.ndarray)
                                      else want[k] == got[k])]
    row = {'case': f'grid {n}', 'verts': len(me.vertices), 'faces': len(me.polygons), 'edges': len(me.edges),
           'same_datablock': me.session_uid == uid, 'differ': differ, 'sharp': [want['sharp'], got['sharp']]}
    RESULT['cases'].append(row)
    if differ or not row['same_datablock'] or want['sharp'] or got['sharp']:
        RESULT['failed'].append(row['case'])
if OUT:
    json.dump(RESULT, open(OUT, 'w', encoding='utf-8'), indent=1)
print('GARMENT WRITE SAME', 'FAILED ' + str(RESULT['failed']) if RESULT['failed'] else 'OK', len(RESULT['cases']))
if RESULT['failed']:
    sys.exit(1)
