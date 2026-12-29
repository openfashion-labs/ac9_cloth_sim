# SPDX-License-Identifier: GPL-3.0-or-later
"""CPU-only preparation from a private Blender snapshot. No solver or source scene writes."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

SCHEMA = 1
PREPARE_SCALARS = ('floor', 'live_gravity', 'local_gravity', 'hold_while_sewing',
                   'mesh_size', 'draft_mode', 'native_three', 'fast_live', 'accurate_research',
                   'sim_solver', 'sim_iterations', 'sim_iterations_chebyshev',
                   'preset', 'fabric_weight', 'fabric_bending', 'watch')


def _inside(path, root):
    p=Path(path).resolve();base=Path(root).resolve()
    if p!=base and base not in p.parents:raise ValueError('Preparation path escaped its owned directory')
    return p


def _remove(root, token):
    root=Path(root).resolve()
    try:
        marker=json.loads((root/'owner.json').read_text(encoding='utf-8'))
        if marker.get('token')!=token or marker.get('schema')!=SCHEMA:return
        if root.parent!=(Path(tempfile.gettempdir())/'ac9_ahead_prepare').resolve():return
        shutil.rmtree(root)
    except OSError:pass


class Task:
    def __init__(self, root, token, process, owner, generation, snapshot_s):
        self.root=Path(root);self.token=token;self.process=process
        self.owner=owner;self.generation=generation;self.snapshot_s=snapshot_s
        self.started=time.monotonic();self.aborted=False

    def poll(self):return self.process.poll()

    def matches(self,context):
        try:
            if not self.owner.matches(context,content=True) or self.anchor!=_anchor(context,self.garment):return False
            if hasattr(self,'job'):
                import bpy
                from . import dress as DR
                if bpy.data.filepath!=self.source_file or _same_result(DR.job_of(self.garment),self.garment)!=self.result:
                    return False
            return True
        except (ReferenceError,AttributeError):return False

    def read(self):
        if self.poll()!=0:raise ValueError('Preparation process did not exit successfully')
        row=json.loads((self.root/'result.json').read_text(encoding='utf-8'))
        if row.get('schema')!=SCHEMA or row.get('token')!=self.token or row.get('generation')!=self.generation:raise ValueError('Unowned preparation reply')
        if not row.get('ok'):raise ValueError(row.get('error','Preparation failed'))
        for key in ('idx','avatar','cfg','stage'):
            path=_inside(row[key],self.root)
            if not (path.is_dir() if key=='stage' else path.is_file()):raise ValueError('Missing preparation output: '+key)
        if not isinstance(row.get('key'),str) or not row['key']:raise ValueError('Preparation has no structure key')
        def duration(value):
            return type(value) in (float,int) and math.isfinite(value) and value>=0
        for key in ('prepare_s','key_s','worker_s'):
            if not duration(row.get(key)):raise ValueError('Invalid preparation timing: '+key)
        if not isinstance(row.get('phases'),list) or any(not isinstance(p,dict) or not isinstance(p.get('name'),str)
                or not duration(p.get('seconds')) for p in row['phases']):raise ValueError('Invalid preparation phases')
        if not isinstance(row.get('solver_env'),dict) or any(not isinstance(k,str) or not isinstance(v,str)
                for k,v in row['solver_env'].items()):raise ValueError('Invalid preparation environment')
        return row

    def abort(self):
        if self.aborted:return
        self.aborted=True
        _retire(self.root,self.token,self.process)


class WarmTask(Task):
    """A request to the warm child: done when its result.json is there (the child stays). Given up: the child is
    told (a cancel file it reads before it starts), and the folder goes once the child has answered."""
    twin=None

    def read(self):
        row=super().read()
        if self.twin is not None:
            twin,self.twin=self.twin,None
            try:diff=compare_twin(row,twin)
            except Exception as exc:diff=['compare failed: '+repr(exc)[:200]]
            try:
                from . import dress as DR
                DR._trace('warm_verify',same=not diff,diff=diff[:20])
            except Exception:pass
            _retire(twin[0],twin[1],twin[2])
        return row

    def poll(self):
        if (self.root/'result.json').exists():return 0
        return 1 if self.process.poll() is not None else None

    def abort(self):
        if self.aborted:return
        self.aborted=True
        root,token,process=self.root,self.token,self.process
        try:(root/'cancel').write_text('1',encoding='utf-8')
        except OSError:pass
        def retire():
            t=time.monotonic()
            while not (root/'result.json').exists() and process.poll() is None and time.monotonic()-t<120:
                time.sleep(0.1)
            _remove(root,token)
        threading.Thread(target=retire,name='AC9 prepare cleanup',daemon=True).start()


def _cold_twin(base,root,meta):
    """AC9_AHEAD_WARM_VERIFY=1: the same snapshot prepared by a child started for it alone, to compare with the warm
    child's (a measuring run; the press does not wait for it)."""
    twin=Path(tempfile.mkdtemp(prefix=str(os.getpid())+'_twin_',dir=base));token=uuid.uuid4().hex
    (twin/'owner.json').write_text(json.dumps(dict(schema=SCHEMA,token=token)),encoding='utf-8')
    shutil.copy2(root/'scene.blend',twin/'scene.blend')
    m=dict(meta,root=str(twin),token=token)
    (twin/'request.json').write_text(json.dumps(m),encoding='utf-8')
    for name in ('config','extensions','tmp','cache'):(twin/name).mkdir()
    import bpy
    with (twin/'worker.log').open('wb') as log:
        p=subprocess.Popen([bpy.app.binary_path,'-b','--factory-startup','--disable-autoexec',
            '--python-exit-code','1','--python',str(Path(__file__).resolve()),'--',str(twin/'request.json')],
            cwd=twin,env=_child_env(twin),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return twin,token,p


def compare_twin(row,twin):
    """What differs between the warm child's reply and the cold twin's: [] when the structure key, the values a
    continue needs equal, every array of the index and the avatar, and the settings (paths left out) are the same."""
    import numpy as np
    root,token,p=twin
    try:p.wait(timeout=90)
    except subprocess.TimeoutExpired:p.kill();return ['twin timed out']
    try:other=json.loads((root/'result.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):return ['twin gave no reply']
    if not other.get('ok'):return ['twin failed: '+str(other.get('error'))[-200:]]
    diff=[]
    if row['key']!=other['key']:diff.append('structure key')
    from .solver import resident_runner as RR
    a,b=(json.loads(Path(r['cfg']).read_text(encoding='utf-8')) for r in (row,other))
    if RR._values(a)!=RR._values(b):diff.append('values')
    path_keys=set(RR.PATH_KEYS)
    for k in sorted(set(a)|set(b)):
        if k in path_keys:continue
        va,vb=a.get(k),b.get(k)
        if k in RR.PRESENCE_KEYS:                       # a file of each folder: only whether there is one counts
            va,vb=bool(va),bool(vb)
        if isinstance(va,str) and isinstance(vb,str) and os.path.isfile(va) and os.path.isfile(vb):
            if Path(va).read_bytes()!=Path(vb).read_bytes() and not va.endswith('.npz'):diff.append('cfg file '+k)
            continue
        if va!=vb:diff.append('cfg '+k)
    for key in ('idx','avatar'):
        x,y=np.load(row[key]),np.load(other[key])
        if set(x.files)!=set(y.files):diff.append(key+' names');continue
        for n in x.files:
            if x[n].dtype!=y[n].dtype or x[n].shape!=y[n].shape or x[n].tobytes()!=y[n].tobytes():diff.append(key+' '+n)
        x.close();y.close()
    return diff


WARM_ENV='AC9_AHEAD_WARM'
_WARM={'process':None,'dir':None,'token':None}


def warm_on():
    return os.environ.get(WARM_ENV)=='1'


def _child_env(root):
    return dict(os.environ,BLENDER_USER_CONFIG=str(root/'config'),BLENDER_USER_EXTENSIONS=str(root/'extensions'),
                TEMP=str(root/'tmp'),TMP=str(root/'tmp'),AC9_LIFECYCLE_DIR=str(root/'trace'),
                PYTHONIOENCODING='utf-8',CUDA_VISIBLE_DEVICES='')


def warm_process():
    """The warm child, started now if it is not running: (process, serving folder)."""
    import bpy
    p=_WARM['process']
    if p is not None and p.poll() is None:return p,_WARM['dir']
    stop_warm()
    base=Path(tempfile.gettempdir())/'ac9_ahead_prepare';base.mkdir(exist_ok=True)
    d=Path(tempfile.mkdtemp(prefix=str(os.getpid())+'_warm_',dir=base));token=uuid.uuid4().hex
    (d/'owner.json').write_text(json.dumps(dict(schema=SCHEMA,token=token)),encoding='utf-8')
    for name in ('config','extensions','tmp','cache','inbox'):(d/name).mkdir()
    with (d/'worker.log').open('wb') as log:
        p=subprocess.Popen([bpy.app.binary_path,'-b','--factory-startup','--disable-autoexec',
            '--python-exit-code','1','--python',str(Path(__file__).resolve()),'--','--serve',str(d),str(os.getpid())],
            cwd=d,env=_child_env(d),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    _WARM.update(process=p,dir=d,token=token,spawn_wall=time.time())
    return p,d


def stop_warm():
    """End the warm child (unregister, another file, the switch off): asked, then made to."""
    p,d,token=_WARM['process'],_WARM['dir'],_WARM['token']
    _WARM.update(process=None,dir=None,token=None)
    if p is None:return
    try:(d/'stop').write_text('1',encoding='utf-8')
    except OSError:pass
    def retire():
        try:p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            try:p.kill();p.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):return
        _remove(d,token)
    threading.Thread(target=retire,name='AC9 warm prepare stop',daemon=True).start()


def _retire(root,token,process):
        if process.poll() is None:
            try:process.terminate()
            except OSError:pass
        def retire():
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                try:process.kill();process.wait(timeout=5)
                except (OSError,subprocess.TimeoutExpired):return
            _remove(root,token)
        threading.Thread(target=retire,name='AC9 prepare cleanup',daemon=True).start()


def _same_result(job,g):
    """Which result `job` is, not where: its folder's name and g's generation. The copy of a result beside the .blend
    keeps its folder's name and generation (job_archive), and switching to it moved the path under a preparation
    made from the same files: it was thrown away as stale, every time the copy ended while it ran (2026-12-20)."""
    return (os.path.basename(os.path.normpath(job)) if job else None, g.get('ac9_job_generation'))


def _anchor(context,g):
    p=context.scene.ac9_cloth_sim
    body=p.body
    return (context.scene.frame_current,context.view_layer.name,body.session_uid if body else None,
            g.session_uid,_same_result(g.get('ac9_job'),g),
            g.get('ac9_reset_pieces'),g.get('ac9_from_frame'),
            tuple((ob.session_uid,ob.get('ac9_collider'),ob.get('ac9_job_generation'))
                  for ob in getattr(context.scene,'objects',())),
            tuple(getattr(p,name,None) for name in PREPARE_SCALARS))


def start(context, generation):
    import bpy
    from . import store,dress as DR
    marks={};tick=time.perf_counter()
    def mark(name):
        nonlocal tick
        now=time.perf_counter();marks[name]=now-tick;tick=now
    owner=store.edit_owner(context);sp,_=store.get(context)
    garment=DR.garment(sp);job=DR.job_of(garment) if garment else None
    if garment is None:raise ValueError('No result to prepare from')
    if not job:raise ValueError('No available result to prepare from')
    mark('source')
    base=Path(tempfile.gettempdir())/'ac9_ahead_prepare';base.mkdir(exist_ok=True)
    root=Path(tempfile.mkdtemp(prefix=str(os.getpid())+'_',dir=base));token=uuid.uuid4().hex
    (root/'owner.json').write_text(json.dumps(dict(schema=SCHEMA,token=token)),encoding='utf-8')
    mark('root')
    t=time.perf_counter()
    process=None
    try:
        # Libraries.write does not run save handlers or change the open file.
        ids=set(bpy.data.scenes)|set(bpy.data.objects)|set(bpy.data.collections)|set(bpy.data.texts)
        bpy.data.libraries.write(str(root/'scene.blend'),ids,path_remap='ABSOLUTE',compress=False)
        mark('snapshot')
        owner.require(context)
        anchor=_anchor(context,garment)
        source_file=bpy.data.filepath
        dependencies={x.session_uid for x in ids}
        dependencies.update(ob.data.session_uid for ob in bpy.data.objects if ob.data is not None)
        snapshot_s=time.perf_counter()-t
        meta=dict(schema=SCHEMA,token=token,root=str(root),source=str(Path(__file__).parent),
                  scene=context.scene.name,view_layer=context.view_layer.name,
                  spec_sha=hashlib.sha256(owner.body.encode()).hexdigest(),job=job,generation=generation,
                  mesh=float(context.scene.ac9_cloth_sim.sim_mm),
                  native_three=context.scene.ac9_cloth_sim.native_three,
                  fast_live=context.scene.ac9_cloth_sim.fast_live,
                  mesh_cache=str(DR.mesh_cache_dir(context)))
        # Draft's finish distance (core/draft_mesh.FINE, set by the sim_mm read above): the child builds with it, so
        # its small pieces and own distances follow the press's rule and its build key is the press's (Fable
        # REVIEW_fable_draft_impl must 1: without it the child made a different 12 mm garment, 2,397 vs 3,875 points)
        from .core import draft_mesh as DM
        meta['draft_fine']=DM.FINE[0]
        (root/'request.json').write_text(json.dumps(meta),encoding='utf-8')
        for name in ('config','extensions','tmp','cache'):(root/name).mkdir()
        mark('request')
        if warm_on():
            # the warm child: told by a file in its inbox (written whole, then renamed)
            process,serve_dir=warm_process()
            note=serve_dir/'inbox'/(token+'.tmp');note.write_text(json.dumps(dict(request=str(root/'request.json'))),encoding='utf-8')
            note.replace(note.with_suffix('.json'))
            mark('spawn')
            task=WarmTask(root,token,process,owner,generation,snapshot_s)
            task.spawn_wall=time.time()
            if os.environ.get('AC9_AHEAD_WARM_VERIFY')=='1':task.twin=_cold_twin(base,root,meta)
        else:
            # Keep the normal system startup safeguards; no user extensions are loaded.
            with (root/'worker.log').open('wb') as log:
                process=subprocess.Popen([bpy.app.binary_path,'-b','--factory-startup','--disable-autoexec',
                    '--python-exit-code','1','--python',str(Path(__file__).resolve()),'--',str(root/'request.json')],
                    cwd=root,env=_child_env(root),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            mark('spawn')
            task=Task(root,token,process,owner,generation,snapshot_s)
            task.spawn_wall=time.time()
        task.capture_phases=marks
        task.spec_sha=meta['spec_sha'];task.garment=garment;task.anchor=anchor
        task.job=job;task.result=_same_result(job,garment);task.source_file=source_file;task.dependencies=dependencies
        return task
    except Exception:
        if process is None:_remove(root,token)
        else:_retire(root,token,process)
        raise


# Where the child may write: the request's own folder (and, for the warm child, its serving folder). One audit hook
# for the life of the process (a hook cannot be taken away), reading this list.
_ALLOWED=[]
_DENIED=[]


def _audit(event,args):
    if not _ALLOWED:return
    def check(path):
        p=Path(os.fsdecode(path)).resolve()
        if not any(p==Path(b) or Path(b) in p.parents for b in _ALLOWED):
            if len(_DENIED)<20:_DENIED.append(event+' '+str(p)[:200])     # said in the reply even if a caller swallows it
            raise ValueError('Preparation path escaped its owned directory')
    if event=='open' and isinstance(args[0],(str,bytes)):
        mode,flags=args[1:3]
        writing=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or bool(flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC))
        if writing:check(args[0])
    elif event in ('os.mkdir','os.remove','os.rmdir'):check(args[0])
    elif event in ('os.rename','os.replace'):check(args[0]);check(args[1])


_BOOT={}


def _boot(source,row,t):
    """The add-on loaded once in this process, with the wrappers the preparation reads (measured phases, no
    environment switches): a warm child keeps all of it, and its kept meshes and shapes, between requests."""
    import bpy,importlib.util,sys
    if _BOOT:
        row['boot']['addon_s']=0.0
        return _BOOT
    sys.dont_write_bytecode=True
    sys.addaudithook(_audit)
    spec=importlib.util.spec_from_file_location('ac9_cloth_sim',Path(source)/'__init__.py',submodule_search_locations=[str(source)])
    addon=importlib.util.module_from_spec(spec);sys.modules['ac9_cloth_sim']=addon;spec.loader.exec_module(addon)
    from ac9_cloth_sim import properties
    properties.register();properties._drop_handler()
    row['boot']['addon_s']=round(time.perf_counter()-t,6)
    from ac9_cloth_sim import dress as DR,build_ahead as BA
    BA._QUIET['on']=True
    resolve=DR.PP.resolve
    def ui_inputs(*a,**kw):kw['environ']={};return resolve(*a,**kw)
    DR.PP.resolve=ui_inputs
    phases=[]
    def measured(obj,name):
        fn=getattr(obj,name)
        def call(*a,**kw):
            tick=time.perf_counter()
            try:return fn(*a,**kw)
            finally:phases.append(dict(name=name,seconds=round(time.perf_counter()-tick,6)))
        setattr(obj,name,call)
    for name in ('_build_cached','triangulate','initial_shape','_finish_start_shapes','shown_shape'):
        if hasattr(DR,name):measured(DR,name)
    _BOOT['phases']=phases
    return _BOOT


def worker(request,serve_dir=None):
    import bpy,traceback
    meta=json.loads(Path(request).read_text(encoding='utf-8'));root=Path(meta['root']).resolve()
    marker=json.loads((root/'owner.json').read_text(encoding='utf-8'))
    if marker!={'schema':SCHEMA,'token':meta['token']}:raise ValueError('Preparation request is not owned')
    row=dict(schema=SCHEMA,token=meta['token'],ok=False,generation=meta['generation'],phases=[])
    t=time.perf_counter()
    # where the child's start goes (Blender's own start before this line is entered_wall - the parent's spawn)
    row['boot']=dict(entered_wall=time.time(),warm=bool(_BOOT))
    try:
        # No preparation output may escape into the user's job or cache folders.
        _ALLOWED[:]=[str(root)]+([str(serve_dir)] if serve_dir else [])
        if (root/'cancel').exists():raise ValueError('cancelled')
        boot=_boot(meta['source'],row,t)
        boot['phases'].clear();row['phases']=boot['phases']
        from ac9_cloth_sim import store,dress as DR,build_ahead as BA,prepare_build as PB,job_archive as JA
        from ac9_cloth_sim.core import pattern_build
        bpy.ops.wm.open_mainfile(filepath=str(root/'scene.blend'),load_ui=False)
        row['boot']['opened_s']=round(time.perf_counter()-t,6)
        scene=bpy.data.scenes.get(meta['scene'])
        if scene is None:raise ValueError('Snapshot scene is missing')
        bpy.context.window.scene=scene
        layer=scene.view_layers.get(meta['view_layer'])
        if layer is None:raise ValueError('Snapshot view layer is missing')
        bpy.context.window.view_layer=layer
        props=scene.ac9_cloth_sim;props.fast_live=meta['fast_live'];props.native_three=meta['native_three']
        from ac9_cloth_sim.core import draft_mesh as DM
        DM.FINE[0]=meta.get('draft_fine')                     # the press's Draft finish distance (start(), above)
        if hashlib.sha256(store.text(bpy.context).as_string().encode()).hexdigest()!=meta['spec_sha']:
            raise ValueError('Snapshot pattern does not match its owner')
        JA.working_root=lambda ctx:root/'work'
        # the warm child keeps the pieces it meshed in its serving folder, between requests
        cache=str((Path(serve_dir) if serve_dir else root)/'cache')
        DR.mesh_cache_dir=lambda ctx:cache;pattern_build.CACHE_DIR=cache
        # the add-on's kept pieces, read only (written here only in its own cache): the press reads the same ones
        if meta.get('mesh_cache'):pattern_build.CACHE_READ_DIRS=(meta['mesh_cache'],)
        sp,_=store.get(bpy.context);g=DR.garment(sp)
        if g is None:raise ValueError('Snapshot garment is missing')
        job=meta['job']
        if not job or not DR.job_alive(job):raise ValueError('Snapshot has no available result')
        # a pattern edit the garment has not taken: carried first, as a press does (dress.py, before its prepare), so the
        # start shape is the press's (a ready build is started from only on equal inputs: the carry moved the start
        # shape 4.8 mm on the edited piece, 2026-12-20). Its result folder goes to this request's own folder
        carried=False
        if os.environ.get('AC9_AHEAD_CARRY','1')!='0':
            from ac9_cloth_sim import draft_tool as DT
            JA._recovery_root=lambda ctx:root/'work'/'AC9_ClothSim_recovery'/'AC9_ClothSim_jobs'
            frozen_pre=DR.frozen(g)
            carry_t=time.perf_counter()
            carried=bool(DT._carry_pending(bpy.context,g,store.get(bpy.context)[0]))
            row['carry_s']=time.perf_counter()-carry_t;row['carried']=carried
            if carried:
                g=DR.garment(store.get(bpy.context)[0])
                if g is None:raise ValueError('Carried garment is missing')
                job=DR.job_of(g)
                if not job:raise ValueError('Carried garment has no result')
        redo=DR.reset_pieces(g)
        redo_shown=(frozen_pre or bool(redo)) if carried else DR.frozen(g)
        owner=DR.Preparation(bpy.context)
        def allocate(*,allocator=None):
            owned=PB.OwnedJobDirectory.create(root/'output','prepared')
            owner.build.directories.append(owned);return owned
        owner.build.job_dir=allocate
        prepare_t=time.perf_counter()
        info,_=owner.prepare(meta['mesh'],xinit_from=None,continue_job=job,
            continue_shown=DR.shown_shape(bpy.context,g),live=True,redo=redo,
            redo_shown=redo_shown,for_build=True)
        row['prepare_s']=time.perf_counter()-prepare_t
        if len(info.get('stages',()))!=1:raise ValueError('Preparation has multiple stages')
        d=Path(info['dir']);cfg=json.loads((d/'s1/config.json').read_text(encoding='utf-8'))
        for k in BA.RUNTIME_KEYS:cfg.pop(k,None)
        stage=d/'build';stage.mkdir();cfg_path=stage/'config.json';cfg_path.write_text(json.dumps(cfg),encoding='utf-8')
        from ac9_cloth_sim import result_reference as RR
        idx,avatar=str(d/RR.INDEX),str(d/RR.AVATAR)
        key_t=time.perf_counter();key=BA._key(idx,avatar,cfg)
        if key is None:raise ValueError('Preparation structure key is missing')
        row.update(ok=True,idx=idx,avatar=avatar,cfg=str(cfg_path),stage=str(stage),key=key,
                   solver_env=info.get('solver_env',{}),key_s=time.perf_counter()-key_t)
    except Exception:row['error']=traceback.format_exc()
    row['phases']=list(row['phases'])
    row['denied']=list(_DENIED);_DENIED.clear()
    row['worker_s']=time.perf_counter()-t
    temp=root/'result.next.json';temp.write_text(json.dumps(row),encoding='utf-8');temp.replace(root/'result.json')


def _parent_alive(pid):
    if os.name!='nt':
        try:os.kill(pid,0);return True
        except OSError:return False
    import ctypes
    k=ctypes.windll.kernel32
    h=k.OpenProcess(0x00100000,False,pid)           # SYNCHRONIZE
    if not h:return False
    try:return k.WaitForSingleObject(h,0)==0x102     # WAIT_TIMEOUT: still running
    finally:k.CloseHandle(h)


def serve(serve_dir,parent_pid):
    """The warm child (AC9_AHEAD_WARM=1): Blender started once and kept waiting. Each request (a file in inbox naming
    a request.json) is prepared as the one-shot child does, in turn; it ends when the parent ends or asks it to."""
    serve_dir=Path(serve_dir).resolve();inbox=serve_dir/'inbox'
    _ALLOWED[:]=[str(serve_dir)]
    last_check=0.0
    while True:
        if (serve_dir/'stop').exists():return
        now=time.monotonic()
        if now-last_check>1.0:
            last_check=now
            if not _parent_alive(parent_pid):return
        try:names=sorted(inbox.iterdir(),key=lambda p:p.stat().st_mtime)
        except OSError:names=[]
        for item in names:
            if item.suffix!='.json':continue
            try:request=json.loads(item.read_text(encoding='utf-8'))['request']
            except (OSError,ValueError,KeyError):request=None
            _ALLOWED[:]=[str(serve_dir)]
            try:item.unlink()
            except OSError:pass
            if request:
                try:worker(request,serve_dir)
                except Exception:pass                   # an unowned request: no reply, the parent gives it up
            break
        time.sleep(0.05)


if __name__=='__main__':
    import sys
    if '--serve' in sys.argv:serve(sys.argv[-2],int(sys.argv[-1]))
    else:worker(sys.argv[-1])
