# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in recorder, including its child launched from Blender's bundled interpreter.

The standard runner selects Blender for this integration test (the helper uses
sys.prefix/bin/python.exe), rather than the unrelated Newton venv.
"""
import bpy  # Disk observer integration requires Blender's bundled Python layout.
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

FILE = Path(__file__).resolve().parents[1] / 'latency_trace.py'
spec = importlib.util.spec_from_file_location('latency_test', FILE)
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)


def rows(folder):
    return [json.loads(line) for p in Path(folder).glob('*.jsonl') for line in p.read_text().splitlines()]


class TraceTests(unittest.TestCase):
    def tearDown(self):
        if L._recorder:
            L._recorder.close()
        L._recorder = None
        L._pending.clear()

    def test_disabled_is_transparent(self):
        marker = object()
        self.assertIs(L.wrap(lambda: marker, 'off')(), marker)
        self.assertFalse(L._pending)

    def test_begin_is_readable_before_return_and_exception_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            L._recorder = L.Recorder(d)
            error = ValueError('same exception')
            def callback(_self, _ctx):
                self.assertTrue(any(r['event']=='begin' for r in rows(d)))
                raise error
            with self.assertRaises(ValueError) as caught:
                L.wrap(callback, 'op.execute', method=True)(None, None)
            self.assertIs(caught.exception, error)
            L._recorder.close()
            records=rows(d)
            begin=next(r for r in records if r['event']=='begin')
            end=next(r for r in records if r['event']=='end')
            self.assertEqual(begin['token'], end['token'])
            self.assertEqual(end['error'], 'ValueError')
            self.assertGreaterEqual(end['seconds'], 0)

    def test_stall_sample_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            r=L.Recorder(d, stall_s=.1)
            span=r.begin('slow_prepare', durable=True)
            time.sleep(.32)
            r.end(span);r.pulse();r.close();r.thread.join(1)
            sample=next(x for x in rows(d) if x['event']=='stall_sample')
            self.assertEqual(sample['active'][0]['label'], 'slow_prepare')
            self.assertIn('test_stall_sample', sample['python_stack'])
            self.assertFalse(r.thread.is_alive())

    def test_rotation_is_bounded_and_other_session_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            old=Path(d)/'earlier';old.mkdir();keep=old/'keep';keep.write_text('keep')
            r=L.Recorder(Path(d)/'session', limit=400)
            for i in range(50):r.write('sample', i=i, payload='a'*150)
            r.close()
            self.assertLessEqual(len(list((Path(d)/'session').glob('*.jsonl'))),4)
            self.assertEqual(keep.read_text(),'keep')
            self.assertTrue(any(x.get('i')==49 for x in rows(Path(d)/'session')))

    def test_fast_noise_has_no_begin_end_records(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            L._recorder=L.Recorder(d)
            fn=L.wrap(lambda *_: {'RUNNING_MODAL'},'op.modal',method=True)
            self.assertEqual(fn(None,None,SimpleNamespace(type='MOUSEMOVE',value='NOTHING')),{'RUNNING_MODAL'})
            self.assertFalse(any(x['event'] in ('begin','end') for x in rows(d)))
            self.assertFalse(L._pending)
            L._recorder.close()

    def test_disk_failure_does_not_replace_operation_result(self):
        with tempfile.TemporaryDirectory() as d:
            r=L.Recorder(d);L._recorder=r
            class Broken:
                def tell(self):raise OSError('full')
                def close(self):pass
            r.stream.close();r.stream=Broken()
            self.assertEqual(L.wrap(lambda *_:{'FINISHED'},'op.execute',method=True)(None,None),{'FINISHED'})
            self.assertIn('full',r.error)

    def test_process_exit_preserves_unfinished_begin(self):
        with tempfile.TemporaryDirectory() as d:
            runner=Path(d)/'child.py'
            runner.write_text('import importlib.util,os\n'
                f's=importlib.util.spec_from_file_location("l",{str(FILE)!r})\n'
                'm=importlib.util.module_from_spec(s);s.loader.exec_module(m)\n'
                f'r=m.Recorder({str(Path(d)/"logs")!r})\n'
                'r.begin("interrupted",durable=True)\nos._exit(17)\n',encoding='utf-8')
            child=subprocess.run([sys.executable,str(runner)],capture_output=True,timeout=10)
            self.assertEqual(child.returncode,17)
            records=rows(Path(d)/'logs')
            self.assertTrue(any(r['event']=='begin' and r['label']=='interrupted' for r in records))
            self.assertFalse(any(r['event']=='session_end' for r in records))

    def test_close_failure_is_fail_open_and_stop_detaches(self):
        from types import SimpleNamespace as NS
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            r=L.Recorder(d)
            real=r.stream
            class CloseFails:
                def tell(self):return real.tell()
                def write(self,value):return real.write(value)
                def flush(self):return real.flush()
                def close(self):
                    real.close()
                    raise OSError('close failed')
            r.stream=CloseFails();r.close();r.thread.join(1)
            self.assertTrue(r.closed);self.assertEqual(r.error,'close failed')
        detached=[];handle=object();L._draw_handle=handle
        class RecorderFails:
            def close(self):raise OSError('injected close')
        L._recorder=RecorderFails()
        bpy=NS(app=NS(timers=NS(is_registered=lambda _:True,unregister=lambda _:detached.append('timer'))),
               types=NS(SpaceView3D=NS(draw_handler_remove=lambda h,_:detached.append(('draw',h)))))
        with patch.dict(sys.modules,{'bpy':bpy}):L.stop()
        self.assertEqual(detached,['timer',('draw',handle)])
        self.assertIsNone(L._recorder);self.assertIsNone(L._draw_handle)

    @unittest.skipUnless(sys.platform=='win32','Windows disk helper')
    def test_disk_observer_start_stop_and_same_session(self):
        with tempfile.TemporaryDirectory() as d:
            recorder=L.Recorder(d)
            try:
                launch_ns=time.perf_counter_ns()
                recorder.observe_disks(['C:'])
                launch_return_ns=time.perf_counter_ns()
                process=recorder.disk_process
                self.assertIsNotNone(process)
                # Readiness is a wait for something that eventually happens, not a speed claim: under the
                # load of a parallel test run the first sample took 9.3 s (green alone). The deadline is
                # far above any load; the readiness time is printed so a slow start stays visible.
                deadline=time.monotonic()+60
                while not list(Path(d).glob('disk_*.jsonl')) and time.monotonic()<deadline:time.sleep(.02)
                print('disk observer readiness s',round((time.perf_counter_ns()-launch_ns)/1e9,2))
                if not list(Path(d).glob('disk_*.jsonl')):
                    # Only after failure, gather bounded evidence before close removes
                    # the control and the TemporaryDirectory erases the cause.
                    diagnostic_deadline=time.monotonic()+10
                    while (process.poll() is None and not list(Path(d).glob('disk_*.jsonl'))
                           and not (Path(d)/'disk_error.json').exists()
                           and time.monotonic()<diagnostic_deadline):time.sleep(.02)
                    evidence=dict(launch_ns=launch_ns,launch_return_ns=launch_return_ns,
                                  observed_ns=time.perf_counter_ns(),exit=process.poll(),
                                  files={p.name:p.stat().st_size for p in Path(d).iterdir() if p.is_file()})
                    error=Path(d)/'disk_error.json'
                    if error.exists():evidence['helper_error']=error.read_text(encoding='utf8')[:4096]
                    for p in Path(d).glob('disk_*.jsonl'):
                        try:
                            evidence['first_row_ns']=json.loads(p.read_text(encoding='utf8').splitlines()[0])['monotonic_ns']
                        except (ValueError,IndexError,KeyError):pass
                        break
                    self.fail('Observer missed readiness: '+json.dumps(evidence))
                recorder.include_disk('O:')
                control=json.loads((Path(d)/'disk.control.json').read_text())
                self.assertIn('O:',control['drives'])
                recorder.close();process.wait(timeout=30)
                self.assertEqual(process.returncode,0)
            finally:recorder.close()

    def test_disk_launch_failure_is_fail_open(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            recorder=L.Recorder(d)
            with patch.object(L.os,'name','nt'),patch.object(L.subprocess,'Popen',side_effect=OSError('launch refused')):
                recorder.observe_disks(['C:'])
            self.assertIn('launch refused',recorder.error)
            self.assertIsNone(recorder.disk_process)
            recorder.close()

    @unittest.skipUnless(sys.platform=='win32','Windows disk helper')
    def test_cleanup_thread_failure_still_closes_and_unregisters(self):
        from types import SimpleNamespace as NS
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            recorder=L.Recorder(d);L._recorder=recorder
            recorder.observe_disks(['C:']);process=recorder.disk_process
            self.assertIsNotNone(process)
            handlers=NS(load_pre=[L._load_pre],load_post=[L._load_post])
            bpy=NS(app=NS(handlers=handlers,timers=NS(is_registered=lambda _:False)))
            try:
                with patch.dict(sys.modules,{'bpy':bpy}),patch.object(L.threading.Thread,'start',side_effect=RuntimeError('cannot start cleanup')):
                    L.unregister()
                self.assertTrue(recorder.stream.closed)
                self.assertTrue(any(r['event']=='session_end' for r in rows(d)))
                self.assertFalse(handlers.load_pre);self.assertFalse(handlers.load_post)
                self.assertIsNone(L._recorder)
                self.assertIn('cannot start cleanup',recorder.error)
                process.wait(timeout=3)
                self.assertIsNotNone(process.returncode)
            finally:
                if process.poll() is None:process.terminate();process.wait(timeout=3)


if __name__=='__main__':unittest.main()
