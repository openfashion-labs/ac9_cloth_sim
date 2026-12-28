# SPDX-License-Identifier: GPL-3.0-or-later
"""ModelBuilder.add_cloth_mesh for one garment into an empty builder, the same lists made from arrays.

Newton 1.6.0's add_cloth_mesh (Apache-2.0) turns the builder's particle list back into an array twice (its triangles
and its bending edges), adds every triangle's mass to its corners in a Python loop and builds the triangles' and
edges' rows from those arrays. On a real garment (49 591 particles, 96 032 triangles) it took 0.31-0.37 s of the
worker's build. This makes the same rows with the same arithmetic in the same order, from the positions it was handed
(an empty builder's particle list is exactly those positions): every list the builder keeps holds the same values of
the same Python types (AC9_VERIFY_CLOTH_MESH=1 builds them the Newton way too and fails on any difference).
Anything outside that case (particles already in the builder, colors, custom attributes, springs, a mesh check) is
Newton's own add_cloth_mesh."""
from contextlib import contextmanager
import os
import numpy as np

# the builder lists add_cloth_mesh writes (compared by the verify flag)
LISTS = ('particle_q', 'particle_qd', 'particle_mass', 'particle_radius', 'particle_flags', 'particle_world',
         'tri_indices', 'tri_poses', 'tri_activations', 'tri_materials', 'tri_color', 'tri_opacity', 'tri_areas',
         'edge_indices', 'edge_rest_angle', 'edge_rest_length', 'edge_bending_properties')


def _normalized(a):
    l = np.linalg.norm(a, axis=-1, keepdims=True)
    l[l == 0] = 1.0
    return a / l


def _triangles(builder, q_, i, j, k, tri_ke, tri_ka, tri_kd, tri_drag, tri_lift):
    """add_triangles(i, j, k, tri_*=[value] * n) with no color, opacity or custom attributes: its returned areas."""
    from newton._src.sim import builder as NB
    p = q_[i]; q = q_[j]; r = q_[k]
    qp = q - p
    rp = r - p
    n = _normalized(np.cross(qp, rp))
    e1 = _normalized(qp)
    e2 = _normalized(np.cross(n, e1))
    R = np.concatenate((e1[..., None], e2[..., None]), axis=-1)
    M = np.concatenate((qp[..., None], rp[..., None]), axis=-1)
    D = np.matmul(R.transpose(0, 2, 1), M)
    areas = np.linalg.det(D) / 2.0
    areas[areas < 0.0] = 0.0
    valid_inds = (areas > 0.0).nonzero()[0]
    if len(valid_inds) < len(areas):
        print("inverted or degenerate triangle elements")
    D[areas == 0.0] = np.eye(2)[None, ...]
    inv_D = np.linalg.inv(D)
    inds = np.concatenate((i[valid_inds, None], j[valid_inds, None], k[valid_inds, None]), axis=-1)
    m = len(areas)
    color_arr = NB._broadcast_triangle_colors(None, m, builder._DEFAULT_TRI_COLOR)
    opacity_arr = NB._broadcast_triangle_opacities(None, m)
    builder.tri_indices.extend(inds.tolist())
    builder.tri_poses.extend(inv_D[valid_inds].tolist())
    builder.tri_activations.extend([0.0] * len(valid_inds))
    builder.tri_materials.extend(zip(
        np.array([tri_ke] * m)[valid_inds], np.array([tri_ka] * m)[valid_inds], np.array([tri_kd] * m)[valid_inds],
        np.array([tri_drag] * m)[valid_inds], np.array([tri_lift] * m)[valid_inds], strict=False))
    builder.tri_color.extend(color_arr[valid_inds].tolist())
    builder.tri_opacity.extend(opacity_arr[valid_inds].tolist())
    builder.tri_areas.extend(areas[valid_inds].tolist())
    return areas


def _edges(builder, q_, i_, j_, k_, l_, edge_ke, edge_kd):
    """add_edges(i, j, k, l, edge_ke=[..], edge_kd=[..]) with no rest angles given and no custom attributes."""
    x3 = q_[k_]
    x4 = q_[l_]
    x4_minus_x3 = x4 - x3
    rest = np.zeros_like(i_, dtype=float)
    valid_mask = (i_ != -1) & (j_ != -1)
    x1_valid = q_[i_[valid_mask]]
    x2_valid = q_[j_[valid_mask]]
    x3_valid = q_[k_[valid_mask]]
    x4_valid = q_[l_[valid_mask]]
    n1 = _normalized(np.cross(x3_valid - x1_valid, x4_valid - x1_valid))
    n2 = _normalized(np.cross(x4_valid - x2_valid, x3_valid - x2_valid))
    e = _normalized(x4_valid - x3_valid)
    cos_theta = np.clip((n1 * n2).sum(axis=-1), -1.0, 1.0)
    sin_theta = (np.cross(n1, n2) * e).sum(axis=-1)
    rest[valid_mask] = np.arctan2(sin_theta, cos_theta)
    inds = np.concatenate((i_[:, None], j_[:, None], k_[:, None], l_[:, None]), axis=-1)
    builder.edge_indices.extend(inds.tolist())
    builder.edge_rest_angle.extend(rest.tolist())
    builder.edge_rest_length.extend(np.linalg.norm(x4_minus_x3, axis=1).tolist())
    builder.edge_bending_properties.extend(zip(edge_ke, edge_kd, strict=False))


def add_cloth_mesh(builder, original, *, pos, rot, scale, vel, vertices, indices, density, tri_ke=None, tri_ka=None,
                   tri_kd=None, tri_drag=None, tri_lift=None, edge_ke=None, edge_kd=None, particle_radius=None,
                   **other):
    import warp as wp
    import native_mesh_prepare as HM
    if other or len(builder.particle_q) or len(builder.tri_indices) or len(builder.edge_indices):
        return original(pos=pos, rot=rot, scale=scale, vel=vel, vertices=vertices, indices=indices, density=density,
                        tri_ke=tri_ke, tri_ka=tri_ka, tri_kd=tri_kd, tri_drag=tri_drag, tri_lift=tri_lift,
                        edge_ke=edge_ke, edge_kd=edge_kd, particle_radius=particle_radius, **other)
    b = builder
    tri_ke = tri_ke if tri_ke is not None else b.default_tri_ke
    tri_ka = tri_ka if tri_ka is not None else b.default_tri_ka
    tri_kd = tri_kd if tri_kd is not None else b.default_tri_kd
    tri_drag = tri_drag if tri_drag is not None else b.default_tri_drag
    tri_lift = tri_lift if tri_lift is not None else b.default_tri_lift
    edge_ke = edge_ke if edge_ke is not None else b.default_edge_ke
    edge_kd = edge_kd if edge_kd is not None else b.default_edge_kd
    particle_radius = particle_radius if particle_radius is not None else b.default_particle_radius
    num_verts = int(len(vertices))
    num_tris = int(len(indices) / 3)
    vertices_np = np.array(vertices) * scale
    rot_mat_np = np.array(wp.quat_to_matrix(rot), dtype=np.float32).reshape(3, 3)
    verts_3d_np = np.dot(vertices_np, rot_mat_np.T) + pos
    pos_list = verts_3d_np.tolist()
    b.add_particles(pos_list, [vel] * num_verts, mass=[0.0] * num_verts, radius=[particle_radius] * num_verts)
    # the empty builder's particle list is these rows: np.asarray(builder.particle_q) is this array
    q_ = np.array(pos_list, dtype=np.float64)
    inds = np.array(indices).reshape(-1, 3)
    areas = _triangles(b, q_, inds[:, 0], inds[:, 1], inds[:, 2], tri_ke, tri_ka, tri_kd, tri_drag, tri_lift)
    # each triangle's corners in turn, as the loop adds them (np.add.at adds in the index order, one at a time)
    share = density * areas / 3.0
    mass = np.array(b.particle_mass, dtype=np.float64)
    np.add.at(mass, inds.reshape(-1), np.repeat(share, 3))
    b.particle_mass[:] = mass.tolist()
    edges = HM.cloth_edges(b.tri_indices)
    if edges is None:
        b._add_soft_mesh_edges_from_triangles(0, len(b.tri_indices), edge_ke=edge_ke, edge_kd=edge_kd)
    elif len(edges):
        _edges(b, q_, *(np.asarray(c) for c in edges.T), b._expand_edge_parameter(edge_ke, len(edges)),
               b._expand_edge_parameter(edge_kd, len(edges)))


def _same(a, b, path='', out=None, limit=5):
    """Differences (values and Python types) between two builder lists."""
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if type(a) is not type(b):
        out.append(f'{path}: {type(a).__name__} / {type(b).__name__}')
    elif isinstance(a, (list, tuple)):
        if len(a) != len(b):
            out.append(f'{path}: {len(a)} / {len(b)} rows')
        else:
            for n, (x, y) in enumerate(zip(a, b)):
                if len(out) >= limit:
                    break
                if type(x) in (float, int) and type(y) is type(x):
                    if x != y and not (x != x and y != y):
                        out.append(f'{path}[{n}]: {x!r} / {y!r}')
                else:
                    _same(x, y, f'{path}[{n}]', out, limit)
    elif isinstance(a, np.generic):
        if not (a == b or (a != a and b != b)):
            out.append(f'{path}: {a!r} / {b!r}')
    elif a != b:
        out.append(f'{path}: {a!r} / {b!r}')
    return out


@contextmanager
def bulk_cloth_mesh(builder):
    """Only this builder's add_cloth_mesh is replaced, for the with block."""
    name = 'add_cloth_mesh'
    original = getattr(builder, name)
    if name in vars(builder) or getattr(original, '__module__', '') != 'newton._src.sim.builder':
        yield
        return
    def add(**kw):
        add_cloth_mesh(builder, original, **kw)
        if os.environ.get('AC9_VERIFY_CLOTH_MESH') == '1':
            import newton
            ref = newton.ModelBuilder(gravity=tuple(builder.gravity) if hasattr(builder, 'gravity') else (0.0, 0.0, -9.81))
            import native_mesh_prepare as HM
            with HM.bulk_cloth_edges(ref):
                type(ref).add_cloth_mesh(ref, **kw)
            diff = []
            for n in LISTS:
                _same(getattr(builder, n), getattr(ref, n), n, diff)
            if diff:
                raise AssertionError('the cloth rows differ from add_cloth_mesh: ' + '; '.join(diff))
    setattr(builder, name, add)
    try:
        yield
    finally:
        delattr(builder, name)
