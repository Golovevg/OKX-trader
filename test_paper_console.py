import unittest,json,tempfile
from pathlib import Path
from paper_console import Console,load,handler
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen,Request
from urllib.error import HTTPError
class ConsoleTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.p=Path(t.name); self.c=json.loads(Path('paper_config.example.json').read_text()); self.c['specifications_verified']=True; self.f=self.p/'config'; self.f.write_text(json.dumps(self.c)); self.r=Console(self.f,self.p/'state')
 def test_controls(self):
  self.assertTrue(self.r.snapshot()['paused']); self.r.action('start'); self.assertFalse(self.r.snapshot()['paused']); self.r.action('pause'); self.r.action('emergency'); self.assertTrue(self.r.snapshot()['halted']); self.assertRaises(ValueError,self.r.action,'start')
 def test_max_age_requires_exact_positive_integer(self):
  from copy import deepcopy
  from paper_console import load_config
  for value in (True,15000.5,'15000',0,-1):
   with self.subTest(value=value):
    config=deepcopy(self.c); config['limits']['max_age_ms']=value
    with self.assertRaises(ValueError): load_config(config)
  config=deepcopy(self.c); config['limits']['max_age_ms']=15000
  self.assertEqual(load_config(config)[2].max_age_ms,15000)
 def test_config(self):
  self.c['mode']='live'; self.f.write_text(json.dumps(self.c)); self.assertRaises(ValueError,load,self.f)
 def test_http(self):
  s=ThreadingHTTPServer(('127.0.0.1',0),handler(self.r)); t=Thread(target=s.serve_forever,daemon=True); t.start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown); u=f'http://127.0.0.1:{s.server_port}/'; self.assertIn(b'simulation only',urlopen(u).read()); self.assertRaises(HTTPError,urlopen,Request(u,data=b'token=wrong&action=start')); self.assertTrue(self.r.gate.paused)

 def test_snapshot_is_detached(self):
  self.r.report={'audit':[['id','accepted']]}
  s=self.r.snapshot()
  s['report']['audit'][0][1]='changed'
  s['config']['capital']='999'
  self.assertEqual(self.r.report['audit'][0][1],'accepted')
  self.assertEqual(self.r.config['capital'],'100')
 def test_control_invalidates_previous_report(self):
  self.r.report={'halted':False}
  self.r.action('emergency')
  s=self.r.snapshot()
  self.assertTrue(s['halted'])
  self.assertIsNone(s['report'])
 def test_failed_cycle_invalidates_report(self):
  from unittest.mock import patch
  self.r.report={'halted':False}
  with patch.object(self.r.cycle,'step',side_effect=RuntimeError('test')):
   self.r.step()
  s=self.r.snapshot()
  self.assertTrue(s['halted'])
  self.assertIsNone(s['report'])
  self.assertEqual(s['error'],'RuntimeError')

 def test_control_observations_on_disk(self):
  path=self.p/'state'/'report.json'
  for action,paused,halted in [('start',False,False),('pause',True,False),('emergency',True,True)]:
   self.r.action(action)
   r=json.loads(path.read_text())
   self.assertEqual((r['paused'],r['halted']),(paused,halted))
 def test_failed_cycle_publishes_halt(self):
  from unittest.mock import patch
  self.r.action('start')
  with patch.object(self.r.cycle,'step',side_effect=RuntimeError('test')):
   self.r.step()
  r=json.loads((self.p/'state'/'report.json').read_text())
  self.assertTrue(r['paused'])
  self.assertTrue(r['halted'])
  self.assertEqual(r['error'],'RuntimeError')

 def test_authenticated_bridge(self):
  self.r.bridge_token='x'*40
  s=ThreadingHTTPServer(('127.0.0.1',0),handler(self.r))
  t=Thread(target=s.serve_forever,daemon=True);t.start();self.addCleanup(s.server_close);self.addCleanup(s.shutdown)
  url=f'http://127.0.0.1:{s.server_port}/bridge/'
  self.assertRaises(HTTPError,urlopen,url+'status')
  def call(action):
   return json.loads(urlopen(Request(url+action,headers={'Authorization':'Bearer '+'x'*40},data=None if action=='status' else b'')).read())
  self.assertTrue(call('status')['paused'])
  self.assertFalse(call('start')['paused'])
  self.assertTrue(call('pause')['paused'])
  self.assertTrue(call('emergency')['halted'])
  self.assertRaises(HTTPError,call,'start')
  self.assertFalse(call('status')['live_trading'])

 def test_apply_supported_draft(self):
  draft=dict(mode='paper',revision=1,capital='100',reserve_pct='0',risk_pct='.25',drawdown_pct='10',markets={k:dict(enabled=k=='SWAP',weight_pct='100' if k=='SWAP' else '0',leverage='2' if k=='SWAP' else None) for k in ('SWAP','SPOT','MARGIN','FUTURES')})
  self.assertEqual(self.r.apply_draft(draft)['applied_revision'],1)
  from decimal import Decimal as D
  self.assertEqual(self.r.runtime.risk.limits.risk,D('.0025'))
  self.assertEqual(self.r.runtime.risk.limits.drawdown,D('.1'))
  self.assertTrue(all(x.leverage==D(2) for x in self.r.cycle.specs.values()))
  self.assertTrue(self.r.gate.paused)
  self.assertRaises(ValueError,self.r.apply_draft,draft)
  self.assertRaises(ValueError,self.r.apply_draft,{**draft,'revision':2,'mode':'live'})
  self.assertRaises(ValueError,self.r.apply_draft,{**draft,'revision':2,'capital':'101'})
  self.r.action('start')
  self.assertRaises(ValueError,self.r.apply_draft,{**draft,'revision':2})

 def test_applied_revision_survives_restart(self):
  draft=dict(mode='paper',revision=1,capital='100',reserve_pct='0',risk_pct='.25',drawdown_pct='10',markets={k:dict(enabled=k=='SWAP',weight_pct='100' if k=='SWAP' else '0',leverage='2' if k=='SWAP' else None) for k in ('SWAP','SPOT','MARGIN','FUTURES')})
  self.r.apply_draft(draft)
  restored=Console(self.f,self.p/'state')
  from decimal import Decimal as D
  self.assertEqual(restored.control_state()['applied_revision'],1)
  self.assertEqual(restored.runtime.risk.limits.risk,D('.0025'))
  self.assertTrue(restored.gate.paused)
  self.assertTrue(restored.control_state()['halted'])
  saved=self.p/'state'/'applied_config.json'
  saved.write_text('{}')
  with self.assertRaises((ValueError,KeyError)): Console(self.f,self.p/'state')

 def test_exclusive_state(self):
  from paper_console import exclusive_state
  with exclusive_state(self.p/'state'):
   with self.assertRaises(RuntimeError):
    with exclusive_state(self.p/'state'): pass
  with exclusive_state(self.p/'state'): pass
 def test_shutdown_guard(self):
  self.r.action('start')
  with self.assertRaises(ValueError): self.r.request_shutdown()
  self.r.action('pause')
  self.r.runtime.meta['test']={}
  with self.assertRaises(ValueError): self.r.request_shutdown()
  del self.r.runtime.meta['test']
  self.assertTrue(self.r.request_shutdown()['paused'])
  self.assertTrue(self.r.stop_requested.is_set())

 def test_failed_control_persistence_invalidates_report(self):
  from unittest.mock import patch
  self.r.action('start')
  path=self.p/'state'/'report.json'
  with patch.object(self.r.runtime,'persist',side_effect=OSError('disk')):
   with self.assertRaises(OSError): self.r.action('emergency')
  self.assertFalse(path.exists())
  self.assertTrue(self.r.gate.paused)
  self.assertTrue(self.r.runtime.risk.halted)
 def test_failed_cycle_persistence_invalidates_report(self):
  from unittest.mock import patch
  self.r.action('start')
  path=self.p/'state'/'report.json'
  with patch.object(self.r.cycle,'step',side_effect=RuntimeError('cycle')),patch.object(self.r.runtime,'persist',side_effect=OSError('disk')):
   self.r.step()
  self.assertFalse(path.exists())
  self.assertTrue(self.r.runtime.risk.halted)

 def test_explicit_shutdown_can_restart_paused(self):
  self.r.request_shutdown()
  self.r.worker()
  restored=Console(self.f,self.p/'state')
  self.assertTrue(restored.gate.paused)
  self.assertFalse(restored.runtime.risk.halted)
  self.assertFalse(restored.runtime.ready())
 def test_emergency_shutdown_cannot_clear_halt(self):
  self.r.action('emergency')
  self.r.request_shutdown()
  self.r.worker()
  restored=Console(self.f,self.p/'state')
  self.assertTrue(restored.runtime.risk.halted)

 def test_emergency_during_blocked_market_request(self):
  from threading import Event,Thread
  entered=Event(); release=Event(); stopped=Event()
  self.r.action('start')
  def blocked(*args):
   entered.set()
   if not release.wait(5): raise RuntimeError('test timeout')
   raise OSError('network unavailable')
  self.r.cycle.get=blocked
  poll=Thread(target=self.r.step,daemon=True); poll.start()
  try:
   self.assertTrue(entered.wait(2))
   def emergency():
    self.r.action('emergency'); stopped.set()
   control=Thread(target=emergency,daemon=True); control.start()
   self.assertTrue(stopped.wait(2),'emergency blocked by market request')
   self.assertTrue(self.r.gate.paused)
   self.assertTrue(self.r.runtime.risk.halted)
   self.assertTrue(poll.is_alive())
  finally:
   release.set(); poll.join(6)
  self.assertFalse(poll.is_alive())
  self.assertTrue(self.r.runtime.risk.halted)

 def test_apply_draft_rejects_active_poll_without_mutation(self):
  draft=dict(mode='paper',revision=1,capital='100',reserve_pct='0',risk_pct='.25',drawdown_pct='10',markets={k:dict(enabled=k=='SWAP',weight_pct='100' if k=='SWAP' else '0',leverage='2' if k=='SWAP' else None) for k in ('SWAP','SPOT','MARGIN','FUTURES')})
  before=self.r.snapshot()['config']
  with self.r.cycle.poll_lock:
   with self.assertRaisesRegex(ValueError,'market polling'):
    self.r.apply_draft(draft)
  self.assertEqual(self.r.config,before)
  self.assertFalse(self.r.settings_path.exists())
  self.r.report={'timestamp':1}
  self.r.apply_draft(draft)
  self.assertIsNone(self.r.report)

 def test_flat_guard_includes_active_orders(self):
  from decimal import Decimal as D
  from execution_sim import Order
  self.r.runtime.sim.submit(Order('orphan','BTC',1,D(1),100))
  self.assertFalse(self.r.control_state()['flat'])
  with self.assertRaises(ValueError): self.r.request_shutdown()
  self.r.runtime.sim.cancel('orphan')
  self.assertTrue(self.r.control_state()['flat'])
 def test_failed_pause_persistence_blocks_restart(self):
  from unittest.mock import patch
  self.r.action('start')
  with patch.object(self.r.runtime,'persist',side_effect=OSError('disk')):
   with self.assertRaises(OSError): self.r.action('pause')
  self.assertTrue(self.r.gate.paused)
  self.assertTrue(self.r.runtime.risk.halted)
  self.assertEqual(self.r.error,'OSError')
  with self.assertRaises(ValueError): self.r.action('start')

 def test_worker_progress_observed_independently_of_control_reports(self):
  from threading import Event
  from unittest.mock import patch
  started=Event(); release=Event()
  def cycle():
   started.set()
   if not release.wait(5): raise RuntimeError('test timeout')
   self.r.stop_requested.set()
  before=self.r.control_state()
  self.assertFalse(before['worker_alive'])
  self.assertIsNone(before['last_cycle_age_ms'])
  with patch.object(self.r,'step',side_effect=cycle):
   self.r.start_worker()
   try:
    self.assertTrue(started.wait(2))
    state=self.r.control_state()
    self.assertTrue(state['worker_alive'])
    self.assertTrue(state['cycle_in_progress'])
    self.assertIsNotNone(state['cycle_elapsed_ms'])
    self.assertIsNone(state['last_cycle_age_ms'])
   finally:
    release.set(); self.r.worker_thread.join(6)
  after=self.r.control_state()
  self.assertFalse(after['worker_alive'])
  self.assertFalse(after['cycle_in_progress'])
  self.assertIsNotNone(after['last_cycle_duration_ms'])
  self.assertIsNotNone(after['last_cycle_age_ms'])

 def test_checkpoint_telemetry_matches_saved_size_and_keeps_failures_visible(self):
  from unittest.mock import patch
  r=self.r.runtime
  before=r.telemetry.snapshot()
  r.persist()
  after=r.telemetry.snapshot()
  self.assertEqual(after['checkpoint_successes'],before['checkpoint_successes']+1)
  self.assertEqual(after['checkpoint_bytes'],r.path.stat().st_size)
  with patch.object(r,'_persist',side_effect=OSError('disk')):
   with self.assertRaises(OSError): r.persist()
  self.assertEqual(r.telemetry.snapshot()['checkpoint_failures'],before['checkpoint_failures']+1)
