# SPDX-License-Identifier: GPL-3.0-or-later
"""Native 3's merged passes against the separate launches: the same step from the same state (no Blender).

On the CPU the one-lane solve stands in for the 8 and 16 lane ones, which come from the same template."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def scene(wp, np, newton, device, pinned=False):
    """Two sheets 4 mm apart, sewn along one side, coming down on a slab: every kind of force is present."""
    h, n = .01, 13
    grid = np.array([(i * h, j * h, 0.) for j in range(n) for i in range(n)], np.float32)
    faces = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            faces += [a, a + 1, a + n, a + 1, a + n + 1, a + n]
    b = newton.ModelBuilder()
    for z in (.0025, .0032):
        b.add_cloth_mesh(vertices=[wp.vec3(*p) for p in grid], indices=faces, pos=wp.vec3(0, 0, z),
                         rot=wp.quat_identity(), scale=1., vel=wp.vec3(0, 0, -.4 if z > .003 else 0.), density=.14,
                         tri_ke=300., tri_ka=300., tri_kd=1e-3, edge_ke=1e-3, edge_kd=1e-7, particle_radius=.0015)
    for j in range(n):
        b.add_spring(j * n, n * n + j * n, 1000., .01, 0.)
        b.add_spring(j * n, n * n + min(j + 1, n - 1) * n, 1000., .01, 0.)       # several springs on one point
    b.add_shape_box(-1, hx=.2, hy=.2, hz=.05, xform=wp.transform(wp.vec3(.05, .05, -.05), wp.quat_identity()))
    b.color(include_bending=True)
    model = b.finalize(device=device)
    s = newton.solvers.SolverVBD(model, iterations=8, particle_enable_self_contact=True,
                                 particle_self_contact_margin=.0008, particle_self_contact_gap=.0004,
                                 particle_topological_contact_filter_threshold=2)
    m = model.particle_count
    s.ac9_fric_anchor = wp.zeros(m, dtype=wp.vec3, device=device)
    s.ac9_fric_n = wp.zeros(m, dtype=wp.vec3, device=device)
    s.ac9_fric_hit = wp.zeros(m, dtype=int, device=device)
    s.ac9_bend_fric = wp.zeros((0, 3), dtype=float, device=device)
    from native_experimental_sparse_contacts import SparseContacts
    s.ac9_self_contact_queue = SparseContacts(s)
    s.ac9_self_contact_queue.stride = max(s.ac9_self_contact_queue.stride or 0, 512)
    s.ac9_self_contact_queue.enable_planar = True
    if pinned:
        s.ac9_pin_index = wp.array([0, 5], dtype=int, device=device)
        s.ac9_pin_target = wp.array([[0, 0, .02], [.05, 0, .02]], dtype=wp.vec3, device=device)
        s.ac9_pin_stiffness = wp.array([50., 50.], dtype=float, device=device)
    return model, s


def worker(folder):
    import runpy
    config = folder / 'config.json'
    config.write_text(json.dumps({'membrane': 'bw', 'bw_hess_reg': 1.0}))
    os.environ['AC9_LIFECYCLE_DIR'] = '0'
    code = ROOT / 'solver/newton_vbd.py'
    sys.path.insert(0, str(code.parent))
    sys.argv = [str(code), '', '', str(config)]
    try:
        runpy.run_path(str(code), run_name='__main__', init_globals={'_AC9_PREWARM': True})
    except SystemExit:
        pass
    import numpy as np
    import warp as wp
    import newton
    import native_fused
    rows = []
    for pinned, frozen in ((False, False), (True, True)):
        with wp.ScopedDevice('cpu'):
            model, s = scene(wp, np, newton, 'cpu', pinned)
            if frozen:
                mass, inverse = model.particle_mass.numpy(), model.particle_inv_mass.numpy()
                mass[20:30] = 0.; inverse[20:30] = 0.
                model.particle_mass.assign(mass); model.particle_inv_mass.assign(inverse)
            pipe = newton.CollisionPipeline(model)
            contacts, control, state = pipe.contacts(), model.control(), model.state()
            fused = native_fused.FusedPasses(s, widths=(1,) * len(model.particle_color_groups))
            start = state.particle_q.numpy()
            kept = [s.ac9_fric_anchor, s.ac9_fric_n, s.ac9_fric_hit]
            worst, seen, body = 0., 0, 0
            launches = {}
            for step in range(40):
                ends = []
                history = [a.numpy().copy() for a in kept]
                for s.ac9_fused in (None, fused):
                    for a, v in zip(kept, history):
                        a.assign(v)
                    a_, b_ = model.state(), model.state()
                    a_.particle_q.assign(state.particle_q); a_.particle_qd.assign(state.particle_qd)
                    a_.clear_forces()
                    pipe.collide(a_, contacts)
                    count = [0]
                    launch = wp.launch

                    def counted(*args, **kwargs):
                        count[0] += 1
                        return launch(*args, **kwargs)
                    wp.launch = counted
                    try:
                        s.step(a_, b_, control, contacts, 1 / 600)
                    finally:
                        wp.launch = launch
                    launches[s.ac9_fused is not None] = count[0]
                    ends.append((b_.particle_q.numpy(), b_.particle_qd.numpy(), s.ac9_fric_hit.numpy()))
                    seen = max(seen, int(s.ac9_self_contact_queue.counts.numpy()[-1]))
                    body = max(body, int(contacts.soft_contact_count.numpy()[0]))
                worst = max(worst, float(np.abs(ends[0][0] - ends[1][0]).max()))
                same_hits = bool((ends[0][2] == ends[1][2]).all())
                state = b_
            rows.append(dict(worst=worst, moved=float(np.abs(state.particle_q.numpy() - start).max()), self=seen,
                             body=body, same_hits=same_hits, finite=bool(np.isfinite(ends[1][0]).all()),
                             launches=[launches[False], launches[True]], colors=len(model.particle_color_groups)))
    # Chebyshev: its 10 iterations against 20 plain ones, both measured from 300, on cloth stretched in the air. (Between
    # contacts, where the penetration-free step holds the points back, it gains nothing: not asserted)
    ends = {}
    with wp.ScopedDevice('cpu'):
        model, s = scene(wp, np, newton, 'cpu')
        pipe = newton.CollisionPipeline(model)
        contacts, control, state = pipe.contacts(), model.control(), model.state()
        q = state.particle_q.numpy()
        half = len(q) // 2
        q[:, 0] *= 1.03; q[:, 2] += .1; q[half:, 2] += .01
        state.particle_q.assign(q)
    for name, count, table in (('true', 300, None), ('plain', 20, None), ('chebyshev', 10, native_fused.CHEBYSHEV)):
        with wp.ScopedDevice('cpu'):
            s.iterations = count
            s.ac9_fused = native_fused.FusedPasses(s, (1,) * len(model.particle_color_groups), table)
            a_, b_ = model.state(), model.state()
            a_.particle_q.assign(state.particle_q); a_.particle_qd.assign(state.particle_qd)
            a_.clear_forces()
            pipe.collide(a_, contacts)
            s.step(a_, b_, control, contacts, 1 / 600)
            ends[name] = b_.particle_q.numpy()
    error = {name: float(np.linalg.norm(q - ends['true'], axis=1).mean()) for name, q in ends.items()}
    (folder / 'result.json').write_text(json.dumps(dict(rows=rows, error=error)))


@unittest.skipUnless(importlib.util.find_spec('warp') and importlib.util.find_spec('newton'),
                     'Newton/Warp are required')
class NativeFusedTests(unittest.TestCase):
    def test_same_step_as_the_separate_launches(self):
        with tempfile.TemporaryDirectory() as name:
            done = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--worker', name],
                                  capture_output=True, text=True, timeout=600)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            result = json.loads((Path(name) / 'result.json').read_text())
        rows, error = result['rows'], result['error']
        for row in rows:
            self.assertTrue(row['finite'] and row['same_hits'], row)
            self.assertGreater(row['self'], 50, 'no self contact was tested')
            self.assertGreater(row['body'], 50, 'no body contact was tested')
            self.assertGreater(row['moved'], 1e-4, 'nothing moved')
            self.assertLess(row['worst'], 2e-6, 'a step differs by more than rounding (m)')
            self.assertLess(row['launches'][1], row['launches'][0], row)

        self.assertGreater(error['plain'], 1e-6, 'nothing to converge')
        self.assertLess(error['chebyshev'], error['plain'], error)

    @unittest.skipUnless(importlib.util.find_spec('warp') and importlib.util.find_spec('newton'), 'Newton is required')
    def test_chebyshev_settings(self):
        import ast
        tree = ast.parse((ROOT / 'solver/native_fused.py').read_text(encoding='utf8'))
        keep = [n for n in tree.body if getattr(n, 'name', '') in ('chebyshev_settings', 'omegas') or
                isinstance(n, ast.Assign) and n.targets[0].id == 'CHEBYSHEV']
        space = {}
        exec(compile(ast.Module(keep, []), 'native_fused', 'exec'), space)
        read = space['chebyshev_settings']
        self.assertEqual(read(True), space['CHEBYSHEV'])
        self.assertEqual(read({'rho': .9})['rho'], .9)
        for bad in ('on', 1, {'rho': 1.}, {'rho': 0}, {'start': 1}, {'iterations': 0}, {'iterations': 2.5}, {'omega': 1}):
            with self.assertRaises(ValueError, msg=repr(bad)):
                read(bad)
        factors = space['omegas'](10, .95, 2)
        self.assertEqual(factors[:2], [1., 1.])
        self.assertTrue(all(1. < w < 2. for w in factors[2:]))

    def test_spring_lists(self):
        if str(ROOT / 'solver') not in sys.path:
            sys.path.insert(0, str(ROOT / 'solver'))
        import ast
        import numpy as np
        tree = ast.parse((ROOT / 'solver/native_fused.py').read_text(encoding='utf8'))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'spring_lists')
        space = {'np': np}
        exec(compile(ast.Module([fn], []), 'native_fused', 'exec'), space)
        offsets, ids = space['spring_lists']([0, 3, 3, 1, 0, 4], 6)
        self.assertEqual([sorted(ids[a:b].tolist()) for a, b in zip(offsets, offsets[1:])],
                         [[0, 2], [1], [], [0, 1], [2], []])
        self.assertEqual(space['spring_lists']([], 3)[0].tolist(), [0, 0, 0, 0])


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        worker(Path(sys.argv[2]))
    else:
        unittest.main()
