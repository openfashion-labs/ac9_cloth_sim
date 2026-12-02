"""Presentation of periodic checks, independently of a garment or GPU worker."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

ROOT=Path(__file__).resolve().parents[1]


def load_prepare(source,scope):
    fn=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='_session_prepare')
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'<production preload presentation>','exec'),scope)


class PresentationTests(unittest.TestCase):
    def setUp(self):
        self.session=NS(lease=None);self.snapshot={'scene':1};self.receipt=None
        self.requests=[];self.cancels=0;self.takes=0
        self.scope=dict(json=json,time=NS(time=lambda:10),_SESSION_FOREGROUND=False,
            _SESSION_WARM_FAILURE=None,_SESSION_PRELOAD_OBSERVED=None,
            _STANDBY=dict(proc=None,used=10),STANDBY_IDLE_S=900,_SESSION_ACQUIRE=None,
            _LIVE_SESSION=self.session,_PREPARED=NS(candidate=None),
            _PRELOAD=dict(state='ready',completed=4,total=4,phase='imports'),
            _session_snapshot=lambda context:dict(self.snapshot),_session_acquired=self.take,
            _session_request=self.request,_session_invalidate=self.cancel,_session_end=self.end,
            _prepared_end=lambda *a:None,_prepared_automatic=lambda context:None,
            reap_retired=lambda:None,retired_running=lambda:False)
        load_prepare((ROOT/'dress.py').read_text(encoding='utf8'),self.scope)
    def key(self):return json.dumps(self.snapshot,sort_keys=True)
    def ready(self,state='ready'):
        self.scope['_SESSION_PRELOAD_OBSERVED']=(self.scope['_LIVE_SESSION'],self.key(),state)
    def request(self,key,factory):
        self.requests.append(key)
        if self.scope['_SESSION_ACQUIRE'] is None:
            self.scope['_SESSION_ACQUIRE']=NS(key=key,session=self.scope['_LIVE_SESSION'])
        return True
    def cancel(self):self.cancels+=1;self.scope['_SESSION_ACQUIRE']=None
    def end(self):
        self.cancel();self.scope['_LIVE_SESSION']=None;self.scope['_SESSION_PRELOAD_OBSERVED']=None
    def take(self):
        self.takes+=1
        result,self.receipt=self.receipt,None
        if isinstance(result,Exception):raise result
        if result is not None:
            self.scope['_SESSION_ACQUIRE']=None
            if result.get('owned'):self.scope['_LIVE_SESSION']=result['session']
            if result['state']=='incompatible':self.end()
        return result
    def tick(self,receipt=None):
        self.receipt=receipt;self.scope['_session_prepare'](None)
        return dict(self.scope['_PRELOAD'])
    def result(self,state='ready',**kw):return dict(state=state,session=self.session,owned=False,allow_prepared=False,**kw)
    def test_ready_rechecks_keep_three_checks_without_any_zero_percent_bar(self):
        self.ready()
        states=[self.tick(None if n%2==0 else self.result()) for n in range(6)]
        self.assertEqual(len(self.requests),3)
        self.assertTrue(all(r['state']=='ready' and r['completed']==4 for r in states))
        self.assertIs(self.scope['_LIVE_SESSION'],self.session)
    def test_initial_acquisition_still_has_a_progress_bar(self):
        self.scope['_LIVE_SESSION']=None;self.scope['_PRELOAD']['state']='waiting'
        self.assertEqual(self.tick()['state'],'loading')
        result=self.result();result['owned']=True
        self.assertEqual(self.tick(result)['state'],'ready')
        self.assertIs(self.scope['_SESSION_PRELOAD_OBSERVED'][0],self.session)
    def test_no_confirmed_receipt_does_not_inherit_old_ready(self):
        self.assertEqual(self.tick()['state'],'loading')
    def test_changed_key_cancels_old_result_and_shows_new_preparation(self):
        self.ready();self.tick();self.snapshot['scene']=2
        takes=self.takes
        self.assertEqual(self.tick(self.result())['state'],'loading')
        self.assertEqual(self.takes,takes);self.assertEqual(self.cancels,1)
        self.assertIsNone(self.scope['_SESSION_PRELOAD_OBSERVED'])
    def test_same_key_different_session_is_not_confirmation(self):
        self.ready();self.scope['_LIVE_SESSION']=NS(lease=None)
        self.assertEqual(self.tick()['state'],'loading')
    def test_replaced_session_cancels_borrowed_late_result(self):
        self.ready();self.tick();replacement=NS(lease=None);self.scope['_LIVE_SESSION']=replacement
        takes=self.takes
        self.assertEqual(self.tick(self.result())['state'],'loading')
        self.assertEqual(self.takes,takes);self.assertIs(self.scope['_LIVE_SESSION'],replacement)
        self.assertEqual(self.cancels,1)
    def test_real_borrowed_loading_revokes_ready(self):
        self.ready();self.tick()
        self.assertEqual(self.tick(self.result('loading'))['state'],'loading')
        self.assertIsNone(self.scope['_SESSION_PRELOAD_OBSERVED'])
    def test_incompatible_session_shows_actual_restart(self):
        self.ready();self.tick()
        self.assertEqual(self.tick(self.result('incompatible'))['state'],'loading')
        self.assertIsNone(self.scope['_LIVE_SESSION'])
    def test_failure_and_exception_remain_visible(self):
        for result in (self.result('failed'),OSError('guarded startup failed')):
            with self.subTest(result=str(result)):
                self.setUp();self.ready();self.tick()
                self.assertEqual(self.tick(result)['state'],'failed')
                self.assertIsNone(self.scope['_SESSION_PRELOAD_OBSERVED'])
    def test_gpu_wait_recheck_does_not_flash_zero_percent(self):
        self.scope['_LIVE_SESSION']=None
        self.scope['_PRELOAD'].update(state='gpu_wait',completed=0)
        self.ready('gpu_wait')
        self.assertEqual(self.tick()['state'],'gpu_wait')
        self.assertEqual(self.tick(self.result('gpu_wait'))['state'],'gpu_wait')
        self.assertEqual(len(self.requests),1)
    def test_other_producer_progress_is_preserved_during_ready_check(self):
        self.ready();self.scope['_PREPARED'].candidate=object()
        self.scope['_PRELOAD'].update(state='loading',completed=2,phase='model')
        before=dict(self.scope['_PRELOAD'])
        self.assertEqual(self.tick(),before)
        self.assertEqual(self.tick(self.result()),before)
    def test_cancelled_candidate_returns_display_to_confirmed_session(self):
        self.ready();self.scope['_PREPARED'].candidate=object()
        self.scope['_PRELOAD'].update(state='loading',completed=2,phase='model')
        def cancel(context):self.scope['_PREPARED'].candidate=None
        self.scope['_prepared_automatic']=cancel
        self.tick();result=self.result();result['allow_prepared']=True
        self.assertEqual(self.tick(result)['state'],'ready')
        self.assertEqual(self.scope['_PRELOAD']['completed'],4)
    def test_candidate_failure_remains_visible_when_it_is_retired(self):
        self.ready();self.scope['_PREPARED'].candidate=object()
        self.scope['_PRELOAD'].update(state='loading',completed=2)
        def fail(context):
            self.scope['_PREPARED'].candidate=None
            self.scope['_PRELOAD'].update(state='failed',completed=0)
        self.scope['_prepared_automatic']=fail
        self.tick();result=self.result();result['allow_prepared']=True
        self.assertEqual(self.tick(result)['state'],'failed')
    def test_already_cancelled_producer_cannot_keep_progress(self):
        self.ready();self.scope['_PRELOAD'].update(state='loading',completed=2)
        self.tick()
        self.assertEqual(self.tick(self.result())['state'],'ready')
    def test_unavailable_snapshot_withdraws_ready(self):
        self.ready();self.scope['_session_snapshot']=lambda context:None
        self.assertEqual(self.tick()['state'],'waiting')
        self.assertIsNone(self.scope['_SESSION_PRELOAD_OBSERVED'])


if __name__=='__main__':unittest.main()
