# SPDX-FileCopyrightText: Copyright (c) 2025 The Newton Developers
# SPDX-License-Identifier: Apache-2.0
# Modified by AC9: Newton 1.6.0's particle iteration (solver_vbd.py, particle_vbd_kernels.py) in fewer launches; the
# contact, spring, membrane and bending functions are Newton's (with AC9's patches), unchanged.
"""Native 3's particle iteration in 13 GPU operations instead of 25 (cfg 'native_fused', default on).

Every operation in the captured graph has a cost of its own, whatever its size: a skirt took 22.6 ms a frame with 5594
points and 16.5 ms with 2097, so about 13 ms a frame did not depend on the points (two runs, 200 iterations a frame).
The same forces are summed and the same solve is made, in the same order of batches; what changes is where:

- a batch's body contacts and self contacts are added in one launch;
- a point's springs are added in its elastic solve (from a list of springs per point) instead of a launch over springs;
- the forces and hessians are cleared for the next iteration by the solve that has just used them, the truncation
  factors by the step that has just applied them, so the five clears are left once per substep only;
- the positions are copied to the output state once, after the last iteration.

The sums run in another order, so the last bits of a result differ, as they do between two runs on a GPU.
"""
import numpy as np
import warp as wp
from native_experimental_contacts import BodyArgs, BodyArgs_func, SelfArgs, SelfArgs_func
from native_experimental_packed import half_sum_mat, half_sum_vec
from native_experimental_small_tiles import sum_1_mat, sum_1_vec, sum_8_mat, sum_8_vec
from newton._src.solvers.vbd.particle_vbd_kernels import (
    NUM_THREADS_PER_COLLISION_PRIMITIVE, SIMSPIKE_BUCKLE_RATIO, SIMSPIKE_MEMBRANE_BW, MeshAdjacencyData,
    ParticleFlags, ac9_accumulate_pin_force_and_hessian, apply_planar_truncation_parallel_by_collision,
    evaluate_bw_membrane_force_hessian, evaluate_dihedral_angle_based_bending_force_hessian,
    evaluate_neo_hookean_membrane_force_hessian, evaluate_spring_force_and_hessian, get_vertex_adjacent_edge_id_order,
    get_vertex_adjacent_face_id_order, get_vertex_num_adjacent_edges, get_vertex_num_adjacent_faces,
    simspike_buckle_factor)

BLOCK = 32                      # lanes of an elastic block: 2 points of 16 lanes or 4 of 8
CONTACT_BLOCK = 128
# cfg 'chebyshev' (default on, false = off): each iteration's result is carried on along its change from two iterations
# back, for one more operation an iteration. One frame against 400 iterations, on the CPU, mean error: a test skirt being
# sewn 0.66 mm with 20 plain iterations and 0.51 with these 10; a two-piece garment falling 0.66 and 0.62, settling 0.28
# and 0.26; pulled by hand 0.70-0.76 and 0.64-0.68. Cloth held by its contacts gains nothing: two sheets pressed on each
# other and pinned, 0.10 and 0.12. rho 0.98 with 8 iterations was as near in one frame but never came to rest (p99 0.8-1 mm a frame).
CHEBYSHEV = {'iterations': 10, 'rho': 0.95, 'start': 2}
BODY_FIELDS = (
    'dt', 'current_color', 'pos_anchor', 'pos', 'particle_colors', 'friction_epsilon', 'particle_radius',
    'body_particle_contact_indices', 'body_particle_contact_count', 'body_particle_contact_max',
    'body_particle_contact_penalty_k', 'body_particle_contact_material_ke', 'body_particle_contact_material_kd',
    'body_particle_contact_material_mu', 'shape_body', 'body_q', 'body_q_prev', 'body_qd', 'body_com',
    'contact_shape', 'contact_body_pos', 'contact_body_vel', 'contact_normal', 'shape_margin',
    'contact_barycentric', 'fric_anchor', 'fric_n', 'fric_hit', 'particle_forces', 'particle_hessians')


@wp.kernel(enable_backward=False, module='unique')
def accumulate_contacts(args: SelfArgs, body: BodyArgs, indices: wp.array[int], counts: wp.array[int], capacity: int,
                        stride: int):
    """One batch's self contacts (from the sparse queue) and body contacts."""
    task = wp.tid()
    count = counts[args.current_color]
    while task < count * NUM_THREADS_PER_COLLISION_PRIMITIVE:
        primitive = indices[args.current_color * capacity + task // NUM_THREADS_PER_COLLISION_PRIMITIVE]
        original_tid = primitive * NUM_THREADS_PER_COLLISION_PRIMITIVE + task % NUM_THREADS_PER_COLLISION_PRIMITIVE
        SelfArgs_func(
            args.dt, args.current_color, args.pos_prev, args.pos, args.particle_colors, args.tri_indices,
            args.edge_indices, args.collision_info_array, args.collision_radius, args.soft_contact_ke,
            args.soft_contact_kd, args.friction_mu, args.friction_epsilon, args.edge_edge_parallel_epsilon,
            args.ac9_layer, args.ac9_tri_sign, args.ac9_wrong, args.ac9_pairs, args.particle_forces,
            args.particle_hessians,
            original_tid)
        task += stride
    task = wp.tid()
    contacts = wp.min(body.body_particle_contact_max, body.body_particle_contact_count[0])
    while task < contacts:
        BodyArgs_func(
            body.dt, body.current_color, body.pos_anchor, body.pos, body.particle_colors, body.friction_epsilon,
            body.particle_radius, body.body_particle_contact_indices, body.body_particle_contact_count,
            body.body_particle_contact_max, body.body_particle_contact_penalty_k,
            body.body_particle_contact_material_ke, body.body_particle_contact_material_kd,
            body.body_particle_contact_material_mu, body.shape_body, body.body_q, body.body_q_prev, body.body_qd,
            body.body_com, body.contact_shape, body.contact_body_pos, body.contact_body_vel, body.contact_normal,
            body.shape_margin, body.contact_barycentric, body.fric_anchor, body.fric_n, body.fric_hit,
            body.particle_forces, body.particle_hessians,
            task)
        task += stride


@wp.kernel(enable_backward=False)
def apply_and_reset_truncation(pos: wp.array[wp.vec3], displacement: wp.array[wp.vec3], truncation_ts: wp.array[float],
                               max_displacement: float, pos_out: wp.array[wp.vec3]):
    """Newton's apply_truncation_ts, then the factor back to 1 for the next batch."""
    i = wp.tid()
    d = displacement[i] * truncation_ts[i]
    length = wp.length(d)
    if length > max_displacement:
        d = d * max_displacement / length
    displacement[i] = d
    pos_out[i] = pos[i] + d
    truncation_ts[i] = 1.0


@wp.kernel(enable_backward=False)
def extrapolate(displacement: wp.array[wp.vec3], before: wp.array[wp.vec3], omega: float):
    """Chebyshev: this iteration's result carried on along its change from the result two iterations back."""
    i = wp.tid()
    displacement[i] = before[i] + (displacement[i] - before[i]) * omega


@wp.kernel(enable_backward=False)
def apply_reset_and_keep(pos: wp.array[wp.vec3], displacement: wp.array[wp.vec3], truncation_ts: wp.array[float],
                         max_displacement: float, pos_out: wp.array[wp.vec3], last: wp.array[wp.vec3],
                         before: wp.array[wp.vec3]):
    """apply_and_reset_truncation at an iteration's end, keeping the accepted results of the last two iterations."""
    i = wp.tid()
    d = displacement[i] * truncation_ts[i]
    length = wp.length(d)
    if length > max_displacement:
        d = d * max_displacement / length
    displacement[i] = d
    pos_out[i] = pos[i] + d
    truncation_ts[i] = 1.0
    before[i] = last[i]
    last[i] = d


def _solver(width, sum_vec, sum_mat):
    """The elastic solve of one batch on `width` lanes a point, with the point's springs and the clears."""
    @wp.kernel(module='unique', enable_backward=False, module_options={'enable_backward': False})
    def solve_elasticity_fused(
            dt: float, particle_ids_in_color: wp.array[wp.int32], pos_prev: wp.array[wp.vec3], pos: wp.array[wp.vec3],
            mass: wp.array[float], inertia: wp.array[wp.vec3], particle_flags: wp.array[wp.int32],
            tri_indices: wp.array2d[wp.int32], tri_poses: wp.array[wp.mat22], tri_materials: wp.array2d[float],
            tri_areas: wp.array[float], edge_indices: wp.array2d[wp.int32], edge_rest_angles: wp.array[float],
            edge_rest_length: wp.array[float], edge_bending_properties: wp.array2d[float], ac9_bf: wp.array2d[float],
            particle_adjacency: MeshAdjacencyData, spring_offsets: wp.array[int], spring_ids: wp.array[int],
            spring_indices: wp.array[int], spring_rest_length: wp.array[float], spring_stiffness: wp.array[float],
            spring_damping: wp.array[float], particle_forces: wp.array[wp.vec3], particle_hessians: wp.array[wp.mat33],
            particle_displacements: wp.array[wp.vec3]):
        tid = wp.tid()
        block_idx = tid // width
        lane = tid % width
        i = int(0)
        valid = block_idx < particle_ids_in_color.shape[0]
        active = bool(False)
        if valid:
            i = particle_ids_in_color[block_idx]
            active = bool(particle_flags[i] & ParticleFlags.ACTIVE) and mass[i] != 0.0
            if not active and lane == 0:
                particle_displacements[i] = wp.vec3(0.0)
        dt_sqr_reciprocal = 1.0 / (dt * dt)
        f = wp.vec3(0.0)
        h = wp.mat33(0.0)
        if active:
            k = int(lane)
            n = get_vertex_num_adjacent_faces(particle_adjacency, i)
            while k < n:
                t, order = get_vertex_adjacent_face_id_order(particle_adjacency, i, k)
                k += width
                if tri_materials[t, 0] > 0.0 or tri_materials[t, 1] > 0.0:
                    if SIMSPIKE_MEMBRANE_BW == 1:
                        f_t, h_t = evaluate_bw_membrane_force_hessian(
                            t, order, pos, pos_prev, tri_indices, tri_poses[t], tri_areas[t], tri_materials[t, 0],
                            tri_materials[t, 1], tri_materials[t, 3], tri_materials[t, 2], dt)
                    else:
                        f_t, h_t = evaluate_neo_hookean_membrane_force_hessian(
                            t, order, pos, pos_prev, tri_indices, tri_poses[t], tri_areas[t], tri_materials[t, 0],
                            tri_materials[t, 1], tri_materials[t, 2], dt)
                    f += f_t
                    h += h_t
            if edge_indices.shape[0] > 0:
                k = int(lane)
                n = get_vertex_num_adjacent_edges(particle_adjacency, i)
                while k < n:
                    e, order_e = get_vertex_adjacent_edge_id_order(particle_adjacency, i, k)
                    k += width
                    if edge_bending_properties[e, 0] > 0.0:
                        bend_ke = edge_bending_properties[e, 0]
                        if SIMSPIKE_BUCKLE_RATIO > 0.0:
                            bend_ke = bend_ke * simspike_buckle_factor(e, edge_indices, pos, tri_indices, tri_poses,
                                                                       particle_adjacency)
                        f_e, h_e = evaluate_dihedral_angle_based_bending_force_hessian(
                            e, order_e, pos, pos_prev, edge_indices, edge_rest_angles, edge_rest_length, bend_ke,
                            edge_bending_properties[e, 1], dt, ac9_bf)
                        f += f_e
                        h += h_e
            k = spring_offsets[i] + lane
            n = spring_offsets[i + 1]
            while k < n:
                f_s, h_s = evaluate_spring_force_and_hessian(
                    i, spring_ids[k], dt, pos, pos_prev, spring_indices, spring_rest_length, spring_stiffness,
                    spring_damping)
                k += width
                f += f_s
                h += h_s
        f_total = sum_vec(f)
        h_total = sum_mat(h)
        if lane == 0 and valid:
            if active:
                h_total = h_total + mass[i] * dt_sqr_reciprocal * wp.identity(n=3, dtype=float) + particle_hessians[i]
                if abs(wp.determinant(h_total)) > 1e-08:
                    f_total = f_total + mass[i] * (inertia[i] - pos[i]) * dt_sqr_reciprocal + particle_forces[i]
                    particle_displacements[i] = particle_displacements[i] + wp.inverse(h_total) * f_total
            particle_forces[i] = wp.vec3(0.0)
            particle_hessians[i] = wp.mat33(0.0)
    return solve_elasticity_fused


solve_fused_16 = _solver(16, half_sum_vec, half_sum_mat)
solve_fused_8 = _solver(8, sum_8_vec, sum_8_mat)
solve_fused_1 = _solver(1, sum_1_vec, sum_1_mat)            # one lane a point: runs on the CPU too (tests)


def spring_lists(indices, points):
    """(offsets, ids): the springs of each point, a spring in both of its points' lists."""
    pairs = np.asarray(indices, np.int64).reshape(-1, 2)
    ends = pairs.ravel()
    order = np.argsort(ends, kind='stable')
    offsets = np.r_[0, np.cumsum(np.bincount(ends, minlength=points))]
    return offsets.astype(np.int32), (order // 2).astype(np.int32)


def chebyshev_settings(value):
    """The checked settings of cfg 'chebyshev' (true, or a dict laid over CHEBYSHEV)."""
    if value is not True and not isinstance(value, dict):
        raise ValueError('chebyshev must be true or a table of settings')
    given = {} if value is True else value
    unknown = set(given) - set(CHEBYSHEV)
    if unknown:
        raise ValueError('chebyshev has unknown settings: ' + ', '.join(sorted(unknown)))
    out = dict(CHEBYSHEV, **given)
    for key, least in (('iterations', 1), ('start', 2)):
        if isinstance(out[key], bool) or int(out[key]) != out[key] or out[key] < least:
            raise ValueError(f'chebyshev {key} must be a whole number of at least {least}')
        out[key] = int(out[key])
    out['rho'] = float(out['rho'])
    if not 0.0 < out['rho'] < 1.0:
        raise ValueError('chebyshev rho must be over 0 and under 1')
    return out


def omegas(iterations, rho, start):
    """The factor of each iteration: 1 up to `start`, then Chebyshev's for an error shrinking by rho an iteration."""
    out, w = [], 1.0
    for k in range(iterations):
        if k >= start:
            w = 2.0 / (2.0 - rho * rho) if k == start else 4.0 / (4.0 - rho * rho * w)
        out.append(w)
    return out


def refusal(solver, diag=False):
    """Why this solver keeps the separate launches, or None."""
    m = solver.model
    if getattr(solver, 'ac9_self_contact_queue', None) is None or not solver.particle_enable_self_contact:
        return 'no sparse contact queue'
    if getattr(solver, 'ac9_bound_constraints', None) is not None:
        return 'dependent points'
    if hasattr(solver, 'ac9_layer_crossings'):
        return 'Piece Layer recovery'
    if m.body_count or m.tet_count:
        return 'moving bodies or solids'
    if diag:
        return 'the diagnostic reads the truncation factors'
    return None


class FusedPasses:
    """Held by the solver as ac9_fused; newton_patch/solver_vbd.py hands it the iteration after the detection."""

    def __init__(self, solver, widths=None, chebyshev=None):
        self.solver = solver
        m = solver.model
        offsets, ids = spring_lists(m.spring_indices.numpy()[:2 * m.spring_count] if m.spring_count else [],
                                    m.particle_count)
        self.offsets = wp.array(offsets, dtype=int, device=solver.device)
        self.ids = wp.array(ids if len(ids) else np.zeros(1, np.int32), dtype=int, device=solver.device)
        self.widths = widths
        self.omega = None if chebyshev is None else omegas(solver.iterations, chebyshev['rho'], chebyshev['start'])
        if self.omega is not None:
            self.last = wp.zeros(m.particle_count, dtype=wp.vec3, device=solver.device)
            self.before = wp.zeros(m.particle_count, dtype=wp.vec3, device=solver.device)

    def begin(self):
        """Once per substep: the clears each iteration made. Later ones are made by the kernels themselves."""
        s = self.solver
        s.particle_forces.zero_()
        s.particle_hessians.zero_()
        s.truncation_ts.fill_(1.0)

    def finish(self, state_in, state_out):
        wp.copy(state_out.particle_q, state_in.particle_q)

    def iteration(self, state_in, contacts, dt, body_q, body_q_prev, body_qd, index):
        s = self.solver
        m = s.model
        q = state_in.particle_q
        queue = s.ac9_self_contact_queue
        layers = s._ac9_layer_arrays()
        pins = getattr(s, 'ac9_pin_index', None)
        maximum = s._self_contact_query_radius * s.particle_conservative_bound_relaxation * 0.5
        for color, group in enumerate(m.particle_color_groups):
            own = SelfArgs()
            for name, value in zip(queue.fields, (
                    dt, color, s.particle_q_prev, q, m.particle_colors, m.tri_indices, m.edge_indices,
                    s.trimesh_collision_info, s.particle_self_contact_margin, m.soft_contact_ke, m.soft_contact_kd,
                    m.soft_contact_mu, s.friction_epsilon, s._self_contact_edge_edge_parallel_epsilon, *layers[:4],
                    s.particle_forces, s.particle_hessians), strict=True):
                setattr(own, name, value)
            body = BodyArgs()
            for name, value in zip(BODY_FIELDS, (
                    dt, color, s.particle_q_prev, q, m.particle_colors, s.friction_epsilon, m.particle_radius,
                    contacts.soft_contact_indices, contacts.soft_contact_count, contacts.soft_contact_max,
                    s.body_particle_contact_penalty_k, s.body_particle_contact_material_ke,
                    s.body_particle_contact_material_kd, s.body_particle_contact_material_mu, m.shape_body, body_q,
                    body_q_prev, body_qd, m.body_com, contacts.soft_contact_shape, contacts.soft_contact_body_pos,
                    contacts.soft_contact_body_vel, contacts.soft_contact_normal, m.shape_margin,
                    contacts.soft_contact_barycentric, s.ac9_fric_anchor, s.ac9_fric_n, s.ac9_fric_hit,
                    s.particle_forces, s.particle_hessians), strict=True):
                if value is not None:
                    setattr(body, name, value)
            wp.launch(accumulate_contacts, dim=queue.stride, block_dim=CONTACT_BLOCK,
                      inputs=[own, body, queue.indices, queue.counts, queue.capacity, queue.stride], device=s.device)
            if pins is not None and pins.shape[0]:
                wp.launch(ac9_accumulate_pin_force_and_hessian, dim=pins.shape[0],
                          inputs=[color, q, m.particle_colors, pins, s.ac9_pin_target, s.ac9_pin_stiffness],
                          outputs=[s.particle_forces, s.particle_hessians], device=s.device)
            width = (self.widths or s.ac9_native_elastic_widths)[color]
            kernel = {16: solve_fused_16, 8: solve_fused_8, 1: solve_fused_1}[width]
            points = BLOCK // width
            wp.launch(kernel, dim=(group.size + points - 1) // points * BLOCK, block_dim=BLOCK,
                      inputs=[dt, group, s.particle_q_prev, q, m.particle_mass, s.inertia, m.particle_flags,
                              m.tri_indices, m.tri_poses, m.tri_materials, m.tri_areas, m.edge_indices,
                              m.edge_rest_angle, m.edge_rest_length, m.edge_bending_properties, s.ac9_bend_fric,
                              s.particle_adjacency, self.offsets, self.ids, m.spring_indices, m.spring_rest_length,
                              m.spring_stiffness, m.spring_damping, s.particle_forces, s.particle_hessians],
                      outputs=[s.particle_displacements], device=s.device)
            ending = self.omega is not None and color == len(m.particle_color_groups) - 1
            if ending and self.omega[index] != 1.0:
                # before the last batch's truncation, which then holds the carried-on step back from the contacts too
                wp.launch(extrapolate, dim=m.particle_count,
                          inputs=[s.particle_displacements, self.before, self.omega[index]], device=s.device)
            queue.launch_planar(kernel=apply_planar_truncation_parallel_by_collision,
                                inputs=[s.pos_prev_collision_detection, s.particle_displacements, m.tri_indices,
                                        m.edge_indices, s.trimesh_collision_info,
                                        s._self_contact_edge_edge_parallel_epsilon,
                                        s.particle_conservative_bound_relaxation, *layers[:4]],
                                outputs=[s.truncation_ts])
            step = [s.pos_prev_collision_detection, s.particle_displacements, s.truncation_ts, maximum, q]
            if ending:
                wp.launch(apply_reset_and_keep, dim=m.particle_count, inputs=step + [self.last, self.before],
                          device=s.device)
            else:
                wp.launch(apply_and_reset_truncation, dim=m.particle_count, inputs=step, device=s.device)
