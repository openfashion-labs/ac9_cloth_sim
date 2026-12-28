# SPDX-License-Identifier: GPL-3.0-or-later
"""Resident Live (solver/resident_runner.py) without a GPU: which changes keep the model (the structure key), which
statements of newton_vbd.py are the heavy ones a begin skips, and the shapes that are never kept."""
import os, sys, tempfile, types, unittest
from pathlib import Path
import numpy as np

SOLVER = Path(__file__).resolve().parent.parent / 'solver'
sys.path.insert(0, str(SOLVER))
import resident_runner as RR


def K(name):
    return '{"idx": "%s", "avatar": "a", "cfg": {}}' % name


def _npz(path, **arrays):
    np.savez(path, **arrays); return path


class StructureKey(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        F = np.array([[0, 1, 2]], np.int32)
        self.idx = str(_npz(d / 'a.idx.npz', F=F, Xinit=np.zeros((3, 3)), Xclo=np.zeros((3, 3))))
        self.idx_moved = str(_npz(d / 'b.idx.npz', F=F, Xinit=np.ones((3, 3)), Xclo=np.ones((3, 3))))
        self.idx_other = str(_npz(d / 'c.idx.npz', F=F[:, ::-1].copy(), Xinit=np.zeros((3, 3)), Xclo=np.zeros((3, 3))))
        self.avatar = str(_npz(d / 'av.npz', V=np.zeros((3, 3))))
        self.cfg = dict(edge_ke=1e-4, edge_kd=1e-8, density=0.14, tri_ke=280.0, tri_ka=280.0, tri_kd=1e-3, tri_ks=26.0,
                        seam_bend={'pairs': 'all', 'ke': 3e-4, 'rest_deg': 0}, grab_file=str(d / 'g1.json'),
                        fabric_pieces={'P': {'D': 5e-5, 'rho': 0.17}}, mi={'D': 6.5e-7, 'ref_mm': 6.0})

    def tearDown(self):
        self.tmp.cleanup()

    def key(self, idx=None, **change):
        c = dict(self.cfg); c.update(change)
        return RR.structure_key(idx or self.idx, self.avatar, c)

    def test_values_and_start_shape_keep_the_model(self):
        base = self.key()
        self.assertEqual(base, self.key(idx=self.idx_moved))                       # another start shape
        self.assertEqual(base, self.key(edge_ke=2e-4, tri_ke=300.0, density=0.2))  # fabric numbers
        self.assertEqual(base, self.key(seam_bend={'pairs': 'all', 'ke': 5e-4, 'rest_deg': 0}))
        self.assertEqual(base, self.key(fabric_pieces={'P': {'D': 6e-5, 'rho': 0.2}}, mi={'D': 7e-7, 'ref_mm': 6.0}))
        self.assertEqual(base, self.key(grab_file='elsewhere.json'))              # where a job's files are
        pins = self.key(pin_move_file='job1/pin_move.json', pin_state_file='job1/pin_state.json')
        self.assertEqual(pins, self.key(pin_move_file='job2/pin_move.json', pin_state_file='job2/pin_state.json'))

    def test_structure_builds_fresh(self):
        base = self.key()
        self.assertNotEqual(base, self.key(idx=self.idx_other))                    # another mesh
        self.assertNotEqual(base, self.key(tri_ks=30.0))                           # read outside finalize_values
        self.assertNotEqual(base, self.key(fabric_pieces={'P': {'D': 5e-5, 'rho': 0.17, 'ku': 300.0}}))
        self.assertNotEqual(base, self.key(fabric_pieces={'Q': {'D': 5e-5, 'rho': 0.17}}))
        self.assertNotEqual(base, self.key(mi={'D': 0.0, 'ref_mm': 6.0}))            # the block on / off
        self.assertNotEqual(base, self.key(seam_bend={'pairs': 'all', 'ke': 3e-4, 'rest_deg': 10}))
        self.assertNotEqual(base, self.key(pin_move_file='job1/pin_move.json'))   # given or not: the pin walk is built

    def test_literal_method_names_do_not_probe_cwd_and_unknown_files_still_invalidate(self):
        from unittest.mock import patch
        with patch.object(RR.os.path,'isfile',side_effect=AssertionError('literal lookup forbidden')):
            self.key(membrane='bw',stitch_ramp_shape='ease_out')
        asset=Path(self.tmp.name)/'input.dat';asset.write_bytes(b'first')
        first=self.key(**{'membrane[plugin]':str(asset)})
        asset.write_bytes(b'second')
        self.assertNotEqual(first,self.key(**{'membrane[plugin]':str(asset)}))


class Statements(unittest.TestCase):
    def test_begin_failure_after_claim_never_retries_fresh(self):
        from unittest.mock import patch,Mock
        runtime=types.SimpleNamespace(claimed=True,closed=False,close=Mock())
        runner=object.__new__(RR.Resident);runner.g={'_NATIVE_RUNTIME':runtime};runner.key='key';runner.last=None;runner.snap={}
        runner._begin=Mock(side_effect=OSError('phase write failed after claim'))
        with patch.object(RR,'structure_key',return_value='key'),patch.object(runner,'_fresh',side_effect=AssertionError('must not retry')) as fresh:
            with self.assertRaisesRegex(OSError,'after claim'):runner.run('idx','body',{}, {})
        fresh.assert_not_called();self.assertIsNone(runner.g)

    def _builder(self, kept_key):
        from unittest.mock import Mock
        R=object.__new__(RR.Resident);R.g={'model':'kept'} if kept_key else None;R.key=kept_key;R.last=None;R.snap={}
        R.runtime=None;R.codes=[];R.loop_i=0;R.vram=lambda:{};R.i_heavy={2,5};R.i_loop_tail=9;R.ready=None;R.stopped=None
        R._begin=Mock(side_effect=AssertionError('a build never begins'))
        def fresh(init,mark,upto=None):
            R.upto=upto
            R.g={'model':K('new')};return dict(setup_s=1.0,keepable=R.keepable,why_not=None)
        R._fresh=Mock(side_effect=fresh);R.keepable=True
        return R

    def test_build_only_keeps_the_new_model_and_runs_no_frame(self):
        from unittest.mock import patch
        R=self._builder(K('old'));R.codes=[compile('raise AssertionError("the loop ran")','<loop>','exec')]
        with patch.object(RR,'structure_key',return_value=K('new')):info=R.run('idx','body',{},{},build_only=True)
        self.assertEqual((info['mode'],R.key,R.g),('build',K('new'),{'model':K('new')}))
        R._fresh.assert_called_once()
        # a ready build runs every statement up to the loop's last few (DESIGN_ready_build); off, it stops after
        # the last heavy statement and a begin runs every later one again
        self.assertEqual(R.upto,9)
        with patch.dict(os.environ,{'AC9_RESIDENT_READY':'0'}),patch.object(RR,'structure_key',return_value=K('newer')):
            R.run('idx','body',{},{},build_only=True)
        self.assertEqual(R.upto,6)

    def test_a_press_builds_up_to_the_loop(self):
        from unittest.mock import patch
        R=self._builder(K('old'))
        with patch.object(RR,'structure_key',return_value=K('new')):R.run('idx','body',{},{})
        self.assertIsNone(R.upto)

    def test_build_only_of_the_kept_structure_does_nothing(self):
        from unittest.mock import patch
        R=self._builder(K('same'))
        with patch.object(RR,'structure_key',return_value=K('same')):info=R.run('idx','body',{},{},build_only=True)
        self.assertEqual((info['mode'],R.key,R.g),('kept',K('same'),{'model':'kept'}))
        R._fresh.assert_not_called()

    def test_build_only_of_an_unkeepable_garment_keeps_nothing(self):
        from unittest.mock import patch
        R=self._builder(K('old'));R.keepable=False
        with patch.object(RR,'structure_key',return_value=K('new')):info=R.run('idx','body',{},{},build_only=True)
        self.assertEqual((info['mode'],R.key,R.g),('build',None,None))

    def test_unknown_builder_keeps_its_post_edge_spring_positions(self):
        from unittest.mock import patch
        from types import SimpleNamespace as NS
        class Builder:
            def add_triangles(self,*args,**kw):
                self.tri_areas=[.75];self.tri_poses=[np.eye(2)];self.tri_materials=[[1.,1.,1.,0.,0.]]
                return [.5]
            def add_edges(self,*args):
                self.edge_rest_angle=[0.];self.edge_rest_length=[1.]
                self.particle_q[1]=[2.,0.,0.]
        R=object.__new__(RR.Resident);R.wp=NS()
        st=dict(n_particles=3,tri=np.array([[0,1,2]]),edges=np.array([[-1,-1,0,1]]),springs=np.array([[0,1]]),e0=1,rest_s=0.,hstar=[],dihedral=None,tri_cfg=(1.,1.,1.))
        cfg=dict(tri_ke=1.,tri_ka=1.,tri_kd=1.,edge_ke=1.,edge_kd=1.)
        positions=np.array([[0,0,0],[1,0,0],[0,1,0]],np.float32)
        with patch.dict(sys.modules,{'newton':NS(ModelBuilder=Builder)}):values,_=R._finalize_values(positions,positions,st,cfg)
        self.assertEqual(values['spring_rest_length'].tolist(),[2.])
        self.assertEqual(values['tri_areas'].tolist(),[.75])

    def test_setup_cancellation_drops_model_and_closes_input_archive(self):
        class Cancelled(Exception):pass
        R=object.__new__(RR.Resident)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'input.npz';np.savez(path,x=np.zeros(1))
            archive=np.load(path)
            def fail(*a):
                R.g=dict(model=object(),input=archive);R.key='old';R.snap={}
                raise Cancelled()
            R._run=fail
            with self.assertRaises(Cancelled):R.run('idx','body',{}, {})
            self.assertIsNone(R.g);self.assertIsNone(R.key);self.assertIsNone(R.snap)
            self.assertIsNone(archive.zip)

    def test_lifecycle_modules_are_not_restored_with_physics_module_state(self):
        from unittest.mock import patch
        R=object.__new__(RR.Resident);R.source=str(SOLVER.resolve())
        modules={n:types.SimpleNamespace(__file__=str(SOLVER/(n+'.py'))) for n in ('job_cancel','lifecycle_trace','some_physics')}
        with patch.dict(sys.modules,modules):
            selected=R._mods()
        self.assertNotIn(modules['job_cancel'],selected)
        self.assertNotIn(modules['lifecycle_trace'],selected)
        self.assertIn(modules['some_physics'],selected)

    def test_newton_vbd_split(self):
        fake = types.ModuleType('warp')
        old = sys.modules.get('warp'); sys.modules['warp'] = fake
        try:
            R = RR.Resident(SOLVER / 'newton_vbd.py', SOLVER)
        finally:
            if old is None: sys.modules.pop('warp', None)
            else: sys.modules['warp'] = old
        self.assertLess(R.i_builder, R.i_final); self.assertLess(R.i_final, R.loop_i)
        # a build stops after the last heavy statement: everything a begin restores is taken before it
        self.assertLess(R.i_final, max(R.i_heavy)); self.assertLess(R.i_filters_end, max(R.i_heavy))
        heads = sorted(R.heads[i].split('(')[0].split(chr(10))[0] for i in R.i_heavy)
        # the solver, the collision pipeline and the Native 3 block only (not the checkpoint branch)
        self.assertEqual(heads, ['if NATIVE_THREE:', 'pipe = newton.CollisionPipeline', 'solver = newton.solvers.SolverVBD'])

    def test_restored_filter_maps_do_not_accumulate_layer_exclusions(self):
        state={k:None for k in RR.FILTER_OUTPUTS}
        state.update(vfilter={1:{2,3}},efilter={4:{5}})
        saved=dict(stitch_filters=state,stitch_filter_log={'edge_keys':1})
        g=dict(cfg={'layer_order':[{}]},OL_KIN=[],log={})
        RR.Resident._restore_stitch_filters(g,saved)
        g['vfilter'][1].add(999);g['efilter'][4].add(888)
        RR.Resident._restore_stitch_filters(g,saved)
        self.assertEqual(g['vfilter'],{1:{2,3}})
        self.assertEqual(g['efilter'],{4:{5}})

    def test_batched_hinge_test_matches_scalar_at_threshold_and_random_shapes(self):
        def dih(a,b,k,l,P):
            n1=np.cross(P[k]-P[a],P[l]-P[a]);n2=np.cross(P[l]-P[b],P[k]-P[b])
            return np.degrees(np.arccos(np.clip(n1@n2/(np.linalg.norm(n1)*np.linalg.norm(n2)+1e-18),-1,1)))
        random=np.random.default_rng(42)
        for points in [random.normal(size=(80,3)) for _ in range(4)]:
            hinges=[tuple(q) for q in random.integers(0,len(points),size=(200,4))]
            rows=[('F',i,i,q) for i,q in enumerate(hinges)]
            on,seen,added,skipped,_=RR.Resident._hstar_switch(rows,points,points,dih)
            expected={i:True for i,q in enumerate(hinges) if dih(*q,points)<=120}
            self.assertEqual(on,expected)
            self.assertEqual((len(seen),added+skipped),(200,200))
        for degrees in (119.99999999,120.,120.00000001):
            theta=np.radians(degrees)
            P=np.array([[0,1,0],[0,-np.cos(theta),np.sin(theta)],[0,0,0],[1,0,0]],float)
            on,*_=RR.Resident._hstar_switch([('F',0,0,(0,1,2,3))],P,P,dih)
            self.assertEqual(bool(on),bool(dih(0,1,2,3,P)<=120))

    def test_unmade_hinge_uses_its_key_and_is_dropped(self):
        # a hinge newton_vbd never made (not four different points) has row None: it uses up its key as the fresh
        # build does, is never switched on, and is counted as dropped, not skipped
        dih=lambda *a:0.0
        P=np.zeros((6,3))
        rows=[('F','k',None,(0,0,1,2)),('F','k',5,(0,3,1,2)),('N','m',0,1,[(1,None,(0,1,1,2))])]
        on,seen,added,skipped,dropped=RR.Resident._hstar_switch(rows,P,P,dih)
        self.assertEqual((on,added,skipped,dropped),({},0,0,2))
        self.assertEqual(seen,{'k','m'})


class NotKept(unittest.TestCase):
    def test_reasons(self):
        plain = dict(cfg={}, BOUND_COUPLING=False, WELD=None)
        self.assertEqual([w for _, t, w in RR.NOT_KEPT if t(plain)], [])
        for g in (dict(plain, BOUND_COUPLING=True), dict(plain, WELD=object()), dict(plain, cfg={'anchor_ke': 1.0}),
                  dict(plain, cfg={'seam_paths': [[1, 2]]}), dict(plain, cfg={'sym_color': True, 'mirror_map': 'm.npz'}),
                  dict(plain, cfg={'ghost_pieces': ['P']})):
            self.assertEqual(len([w for _, t, w in RR.NOT_KEPT if t(g)]), 1, g)


class Continue(unittest.TestCase):
    """A Live stopped and pressed again with nothing edited goes on; anything else is begun as before."""
    def setUp(self):
        from types import SimpleNamespace as NS
        self.tmp = tempfile.TemporaryDirectory(); self.d = Path(self.tmp.name)
        self.X = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [5, 5, 5]], np.float64)     # mm; point 3 not simulated
        q = (self.X[:3] / 1000.0).astype(np.float32)
        s0 = NS(particle_q=NS(numpy=lambda: q.copy()))
        self.cfg = dict(live=True, native_three=True, edge_ke=1e-4, tri_ke=280.0, fabric_pieces={'P': {'D': 5e-5}})
        R = object.__new__(RR.Resident)
        R.g = dict(s0=s0, X_full=self.X.copy(), sel=np.arange(3), N_G=3, NATIVE_THREE=True, WELD=None, BIND=None,
                   cfg=dict(self.cfg))
        R.stopped = dict(values=RR._values(self.cfg))
        self.R = R

    def tearDown(self):
        self.tmp.cleanup()

    def idx(self, X, Xclo=None):
        p = self.d / ('i%d.npz' % len(list(self.d.iterdir())))
        np.savez(p, Xinit=X, Xclo=X if Xclo is None else Xclo); return str(p)

    def test_the_stopped_shape_goes_on(self):
        self.assertIsNone(self.R._continue_check(self.idx(self.X), dict(self.cfg)))

    def test_a_moved_point_begins(self):
        X = self.X.copy(); X[1, 0] += 0.01                                    # 0.01 mm on a simulated point
        self.assertIn('start shape', self.R._continue_check(self.idx(X), dict(self.cfg)))
        X = self.X.copy(); X[3, 2] += 0.01                                    # and on one held still
        self.assertIn('start shape', self.R._continue_check(self.idx(X), dict(self.cfg)))

    def test_changed_fabric_numbers_begin(self):
        self.assertEqual(self.R._continue_check(self.idx(self.X), dict(self.cfg, edge_ke=2e-4)), 'fabric numbers changed')
        c = dict(self.cfg, fabric_pieces={'P': {'D': 6e-5}})
        self.assertEqual(self.R._continue_check(self.idx(self.X), c), 'fabric numbers changed')

    def test_a_run_that_did_not_end_at_a_stop_begins(self):
        self.R.stopped = None
        self.assertIn('Stop', self.R._continue_check(self.idx(self.X), dict(self.cfg)))

    def test_another_hinge_shape_begins(self):
        self.assertIn('Xclo', self.R._continue_check(self.idx(self.X, Xclo=self.X + 1), dict(self.cfg)))

    def test_switch_off(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {'AC9_RESIDENT_CONTINUE': '0'}):
            self.assertIn('off', self.R._continue_check(self.idx(self.X), dict(self.cfg)))

    def test_a_continue_keeps_the_settings_the_run_built(self):
        """newton_vbd changes cfg while it builds (stitch_cap_N from the sewing frames, untangle_free dropped): a
        continue keeps those and takes only the job's own keys (Fable REVIEW_fable_ready_build2 B)."""
        from unittest.mock import patch
        class Frames:
            def __init__(self, first, keep): self.recent = {}
        built = dict(self.cfg, stitch_cap_N=5.4, grab_file=str(self.d / 'old.json'), live_keep='sew')
        g = self.R.g; g['cfg'] = dict(built)
        g.update(TIMING={}, out=str(self.d), log={}, f=7, _LastFrames=Frames)
        self.R.codes = []; self.R.i_loop_tail = self.R.loop_i = 0
        job = dict(self.cfg, grab_file=str(self.d / 'new.json'), live_keep='all', native_runtime_token=None)
        job.pop('native_runtime_token')
        stage = self.d / 'stage'; stage.mkdir()
        with patch.object(sys, 'argv', ['x', 'i', 'a', str(self.d / 'c.json'), str(stage)]):
            self.R._continue('i', 'a', job, {})
        self.assertEqual(g['cfg'], dict(built, grab_file=str(self.d / 'new.json'), live_keep='all'))
        self.assertIs(g['log']['cfg'], g['cfg'])



class ReadyInputs(unittest.TestCase):
    """A ready build is started from only when every input is the build's (Fable REVIEW_fable_ready_build must 1)."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        F = np.array([[0, 1, 2]], np.int32)
        self.idx = str(_npz(d / 'a.idx.npz', F=F, Xinit=np.zeros((3, 3)), Xclo=np.zeros((3, 3))))
        self.idx_same = str(_npz(d / 'a2.idx.npz', F=F, Xinit=np.zeros((3, 3)), Xclo=np.zeros((3, 3))))
        self.idx_moved = str(_npz(d / 'b.idx.npz', F=F, Xinit=np.zeros((3, 3)) + 1e-9, Xclo=np.zeros((3, 3))))
        self.idx_extra = str(_npz(d / 'c.idx.npz', F=F, Xinit=np.zeros((3, 3)), Xclo=np.ones((3, 3))))
        self.avatar = str(_npz(d / 'av.npz', V=np.zeros((3, 3))))
        self.avatar2 = str(_npz(d / 'av2.npz', V=np.ones((3, 3))))
        self.cfg = dict(edge_ke=1e-4, live=True, live_keep='sew', grab_file=str(d / 'g1.json'), pin_move_file=str(d / 'p1.json'),
                        fabric_pieces={'P': {'D': 5e-5}})

    def tearDown(self):
        self.tmp.cleanup()

    def diff(self, idx=None, avatar=None, **change):
        c = dict(self.cfg); c.update(change)
        return RR.ready_differs(RR.ready_inputs(self.idx, self.avatar, self.cfg),
                                RR.ready_inputs(idx or self.idx, avatar or self.avatar, c))

    def test_the_same_inputs_in_other_places_match(self):
        self.assertEqual(self.diff(idx=self.idx_same, grab_file='elsewhere/g2.json', pin_move_file='elsewhere/p2.json',
                                   native_runtime_dir='r', native_runtime_token='t'), [])

    def test_every_other_input_differs(self):
        self.assertEqual(self.diff(idx=self.idx_moved), ['idx:Xinit'])
        self.assertEqual(self.diff(idx=self.idx_extra), ['idx:Xclo'])
        self.assertEqual(self.diff(avatar=self.avatar2), ['avatar:V'])
        self.assertEqual(self.diff(edge_ke=2e-4), ['cfg:edge_ke'])
        self.assertEqual(self.diff(live_keep='all'), ['cfg:live_keep'])
        self.assertEqual(self.diff(live=False), ['cfg:live'])
        self.assertEqual(self.diff(fabric_pieces={'P': {'D': 6e-5}}), ['cfg:fabric_pieces'])
        self.assertEqual(self.diff(pin_move_file=None), ['cfg:given:pin_move_file'])
        self.assertEqual(self.diff(checkpoint_in='x'), ['cfg:given:checkpoint_in'])
        self.assertEqual(self.diff(start_check=False), ['cfg:start_check'])

    def test_the_built_settings_stay_but_the_jobs_own_keys(self):
        kept = dict(edge_ke=1e-4, stitch_cap_N=5.4, grab_file='old/g.json', native_runtime_dir='old')
        cfg = dict(edge_ke=1e-4, grab_file='new/g.json', native_runtime_token='t')
        RR.Resident._job_cfg(kept, cfg, RR.PATH_KEYS | RR.PRESENCE_KEYS | RR.READY_RUNTIME_KEYS)
        self.assertEqual(kept, dict(edge_ke=1e-4, stitch_cap_N=5.4, grab_file='new/g.json', native_runtime_token='t'))

    def test_a_build_folder_left_is_found(self):
        place = os.path.normcase(os.path.abspath('some/build/folder'))
        g = dict(a=1, LIVEP={'path': os.path.join('some/build/folder', 'params.json')}, log={'x': ['ok']},
                 obj=types.SimpleNamespace(output=os.path.abspath('some/build/folder/fast_live')))
        found = RR._strings_with(g, place)
        self.assertIn('obj.output', found)
        g['obj'].output = 'elsewhere'
        self.assertEqual(RR._strings_with(dict(log={'x': ['ok']}, obj=g['obj']), place), [])



class ReadyPress(unittest.TestCase):
    """Which press starts from the ready build: one press only, the inputs the build's, else begun as before."""
    def runner(self):
        from unittest.mock import Mock
        R = object.__new__(RR.Resident); R.g = {'model': 'kept', 'cfg': {}}; R.key = K('same'); R.last = None; R.snap = {}
        R.runtime = None; R.codes = []; R.loop_i = 0; R.vram = lambda: {}; R.i_heavy = {2}; R.i_loop_tail = 1
        R.stopped = None; R.why = None
        R.ready = dict(inputs='built', out='o', files={}, roots=[])
        R._ready = Mock(return_value=dict(setup_s=0.0, keepable=True, why_not=None, mode='ready'))
        R._begin = Mock(return_value=dict(setup_s=0.5, keepable=True, why_not=None))
        R._fresh = Mock(side_effect=AssertionError('no fresh'))
        return R

    def press(self, R, inputs='built', cfg=None):
        from unittest.mock import patch
        with patch.object(RR, 'structure_key', return_value=K('same')), patch.object(RR, 'ready_inputs', return_value=inputs), \
             patch.object(RR, 'ready_differs', side_effect=lambda a, b: [] if a == b else ['cfg:edge_ke']):
            return R.run('idx', 'body', cfg or {}, {})

    def test_the_builds_inputs_start_ready_once(self):
        R = self.runner()
        self.assertEqual(self.press(R)['mode'], 'ready')
        self.assertIsNone(R.ready)
        R._begin.assert_not_called()
        info = self.press(R)                          # the next press: no ready state, begun
        self.assertEqual(info['mode'], 'begin'); R._begin.assert_called_once()

    def test_other_inputs_are_begun(self):
        R = self.runner()
        info = self.press(R, inputs='other')
        self.assertEqual((info['mode'], info['ready_rejected']), ('begin', 'inputs: cfg:edge_ke'))
        R._ready.assert_not_called(); self.assertIsNone(R.ready)

    def test_a_checkpoint_is_begun(self):
        R = self.runner()
        info = self.press(R, cfg={'checkpoint_in': 'x'})
        self.assertEqual((info['mode'], info['ready_rejected']), ('begin', 'checkpoint_in'))

    def test_a_ready_that_cannot_be_used_is_begun(self):
        R = self.runner(); R._ready.return_value = None; R.ready_why = 'build folder left in: x'
        def no_ready(*a, **k):
            R.ready_why = 'build folder left in: x'; return None
        R._ready.side_effect = no_ready
        info = self.press(R)
        self.assertEqual((info['mode'], info['ready_rejected']), ('begin', 'fallback: build folder left in: x'))
        self.assertIsNone(R.ready)


class ReadyFailures(unittest.TestCase):
    """Fable REVIEW_fable_ready_build2 must 2 and 3: a failed swap is begun, a cancel is passed on."""
    class CanceledJob(Exception):
        pass

    def runner(self):
        R = object.__new__(RR.Resident); R.g = {'log': {}}; R.ready = dict(out='o', files={}, roots=[])
        return R

    def test_a_swap_that_raises_is_begun(self):
        from unittest.mock import patch
        R = self.runner()
        with patch.object(sys, 'argv', ['x', 'i', 'a', 'c.json', 'stage']), \
             patch.object(RR.Resident, '_ready_swap', side_effect=ValueError('bad json')):
            self.assertIsNone(R._ready('i', 'a', {}, {}, None))
        self.assertIn('bad json', R.ready_why)

    def test_a_cancel_in_the_swap_is_passed_on(self):
        from unittest.mock import patch
        R = self.runner()
        with patch.object(sys, 'argv', ['x', 'i', 'a', 'c.json', 'stage']), \
             patch.object(RR.Resident, '_ready_swap', side_effect=self.CanceledJob()):
            with self.assertRaises(self.CanceledJob):
                R._ready('i', 'a', {}, {}, None)

    def test_a_cancel_in_a_builds_begin_is_passed_on(self):
        from unittest.mock import Mock, patch
        R = object.__new__(RR.Resident); R.g = {'model': 'kept'}; R.key = K('same'); R.last = None; R.snap = {}
        R.runtime = None; R.codes = []; R.loop_i = 0; R.vram = lambda: {}; R.i_heavy = {2}; R.i_loop_tail = 1
        R.ready = None; R.stopped = None
        R._begin = Mock(side_effect=self.CanceledJob()); R._fresh = Mock(side_effect=AssertionError('no fresh'))
        with patch.object(RR, 'structure_key', return_value=K('same')), patch.object(RR, 'ready_inputs', return_value='x'):
            with self.assertRaises(self.CanceledJob):
                R.run('idx', 'body', {}, {}, build_only=True)
        R._fresh.assert_not_called(); self.assertIsNone(R.g)


if __name__ == '__main__':
    unittest.main()
