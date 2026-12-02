# SPDX-License-Identifier: GPL-3.0-or-later
"""External observer: independent sampling, cancellation and parent lifetime."""
import ctypes,importlib.util,json,os,pathlib,subprocess,sys,tempfile,time,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('disk_test',ROOT/'disk_observer.py')
D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)


class CounterTests(unittest.TestCase):
    def test_delta_and_reset(self):
        a=dict(query_time_100ns=10000000,read_bytes=100,write_bytes=200,idle_time_100ns=0,queue_depth=0)
        b=dict(query_time_100ns=20000000,read_bytes=300,write_bytes=600,idle_time_100ns=2500000,queue_depth=3)
        r=D.difference(a,b)
        self.assertEqual(r['read_bytes_s'],200);self.assertEqual(r['write_bytes_s'],400)
        self.assertEqual(r['busy_fraction'],.75);self.assertEqual(r['queue_depth'],3)
        self.assertIsNone(D.difference(b,a));self.assertIsNone(D.difference({'error':'denied'},b))

    @unittest.skipUnless(os.name=='nt','Windows counters')
    def test_observer_samples_while_python_gil_is_held(self):
        with tempfile.TemporaryDirectory() as d:
            folder=pathlib.Path(d);control=folder/'control.json';token='owned-test'
            row=dict(token=token,parent=os.getpid(),drives=['C:'])
            control.write_text(json.dumps(row))
            p=subprocess.Popen([sys.executable,'-I',str(ROOT/'disk_observer.py'),'--control',str(control),'--token',token],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                deadline=time.monotonic()+60   # readiness: a wait, not a speed claim
                while not list(folder.glob('disk_*.jsonl')) and time.monotonic()<deadline:time.sleep(.02)
                self.assertTrue(list(folder.glob('disk_*.jsonl')))
                k=ctypes.PyDLL('kernel32');k.Sleep.argtypes=[ctypes.c_uint32]
                # 4 s with the GIL held: samples every 0.5 s, so 2 of about 8 still arrive when the machine is loaded
                # (1.4 s gave 1 sample under a parallel run's load)
                before=time.time_ns();k.Sleep(4000);after=time.time_ns()
                row['stop']=True;control.write_text(json.dumps(row));p.wait(timeout=30)
                samples=[json.loads(line) for f in folder.glob('disk_*.jsonl') for line in f.read_text().splitlines()]
                during=[s for s in samples if before<s['wall_ns']<after]
                self.assertGreaterEqual(len(during),2)
                self.assertTrue(all('error' not in s['drives']['C:']['counters'] for s in during))
                self.assertTrue(all('cpu_100ns' in s['process'] and 'read_bytes' in s['process'] for s in during))
                self.assertTrue(all('total_100ns' in s['system_cpu'] for s in during))
                self.assertEqual(p.returncode,0)
            finally:
                if p.poll() is None:p.terminate();p.wait(timeout=3)

    @unittest.skipUnless(os.name=='nt','Windows counters')
    def test_parent_exit_stops_observer(self):
        with tempfile.TemporaryDirectory() as d:
            folder=pathlib.Path(d);launcher=folder/'parent.py'
            launcher.write_text('import pathlib,json,os,subprocess,sys,time\n'
                f'p=pathlib.Path({str(folder)!r})\n'
                'c=p/"control.json";c.write_text(json.dumps(dict(token="t",parent=os.getpid(),drives=["C:"])))\n'
                f'child=subprocess.Popen([sys.executable,"-I",{str(ROOT/"disk_observer.py")!r},"--control",str(c),"--token","t"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)\n'
                '(p/"pid").write_text(str(child.pid))\ntime.sleep(.8)\n',encoding='utf-8')
            parent=subprocess.Popen([sys.executable,str(launcher)])
            parent.wait(timeout=60)
            observer=int((folder/'pid').read_text())
            try:
                counters=D.WindowsCounters(observer)
            except OSError as exc:
                # the observer had already ended with its parent (seen under load): what is tested
                self.assertEqual(exc.errno,87,exc)
                return
            try:
                deadline=time.monotonic()+30   # the observer ends after its parent: eventually
                while counters.alive() and time.monotonic()<deadline:time.sleep(.05)
                self.assertFalse(counters.alive())
            finally:counters.close()


if __name__=='__main__':unittest.main()
