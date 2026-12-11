import unittest,json,tempfile
from pathlib import Path
from paper_admin import Admin,admin_handler
from test_paper_settings import Archive
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen,Request
from urllib.error import HTTPError
class AdminTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); p=Path(t.name); f=p/'config'; c=json.loads(Path('paper_config.example.json').read_text()); c['specifications_verified']=True; f.write_text(json.dumps(c)); self.a=Archive(); self.c=Admin(f,p/'state',self.a)
 def test_malformed_pending_archive_rejects_restart(self):
  for payload in ({},None,'',[[ 'unknown',{}]], [['fill',[]]], [['decision']]):
   with self.subTest(payload=payload):
    self.c.journal.write_text(json.dumps(payload))
    with self.assertRaisesRegex(ValueError,'invalid pending archive journal'):
     Admin(self.c.manager.path,self.c.journal.parent,self.a)
    self.assertEqual(json.loads(self.c.journal.read_text()),payload)
  self.c.journal.write_text('[]')
  restored=Admin(self.c.manager.path,self.c.journal.parent,self.a)
  self.assertEqual(restored.pending,[])
 def test_gate(self):
  self.assertRaises(ValueError,self.c.action,'start'); self.c.db_ok=True; self.c.action('start'); self.assertFalse(self.c.gate.paused)
 def test_flush(self):
  self.c.pending=[('decision',{'index':1})]; self.c.flush(); self.assertEqual(self.a.events,[('decision',{'index':1})]); self.assertEqual(json.loads(self.c.journal.read_text()),[])
 def test_http(self):
  s=ThreadingHTTPServer(('127.0.0.1',0),admin_handler(self.c)); Thread(target=s.serve_forever,daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown); u=f'http://127.0.0.1:{s.server_port}/settings'; self.assertIn(b'Rollback',urlopen(u).read()); self.assertRaises(HTTPError,urlopen,Request(u,data=b'token=wrong&action=apply'))

 def test_fill_archive_only_new_immutable_events(self):
  from decimal import Decimal as D
  from execution_sim import Order
  r=self.c.runtime
  r.sim.submit(Order('test','BTC',1,D(2),100))
  r.sim.tick('BTC',101,D(99),D(100),D(1))
  self.c.collect(); self.c.flush()
  r.sim.tick('BTC',102,D(99),D(100),D(1))
  self.c.collect(); self.c.flush()
  self.c.collect(); self.c.flush()
  fills=[p for k,p in self.a.events if k=='fill']
  self.assertEqual(len(fills),2)
  self.assertNotIn('order',fills[0])
  self.assertEqual(fills[0]['fill']['timestamp_ms'],101)
  self.assertEqual(fills[1]['fill']['timestamp_ms'],102)
 def test_rolling_audit_sequence(self):
  scanner=self.c.cycle.scanner
  scanner.finish_decision(scanner.begin_decision('first'),'first','accepted')
  self.c.collect(); self.c.flush()
  scanner.finish_decision(scanner.begin_decision('second'),'second','rejected')
  scanner.audit=[]  # display window is not the archive authority
  self.c.collect(); self.c.flush()
  decisions=[p for k,p in self.a.events if k=='decision']
  self.assertEqual([p['index'] for p in decisions],[0,1])
  self.assertEqual(decisions[0]['session'],decisions[1]['session'])
  self.assertEqual(scanner.journal.acknowledged(),2)
  self.assertEqual(scanner.journal.after(2),[])

 def test_emergency_not_blocked_by_archive(self):
  from threading import Event,Thread
  from unittest.mock import patch
  entered=Event(); release=Event(); completed=Event()
  def blocked(*args):
   entered.set()
   if not release.wait(5): raise RuntimeError('timeout')
  with patch.object(self.a,'record',side_effect=blocked),patch('paper_dashboard.Dashboard.step'):
   worker=Thread(target=self.c.step,daemon=True); worker.start()
   try:
    self.assertTrue(entered.wait(2))
    def emergency():
     self.c.action('emergency'); completed.set()
    control=Thread(target=emergency,daemon=True); control.start()
    self.assertTrue(completed.wait(2))
    self.assertTrue(self.c.runtime.risk.halted)
   finally:
    release.set(); worker.join(6)
   self.assertFalse(worker.is_alive())
 def test_post_cycle_archive_failure_halts(self):
  from unittest.mock import patch
  with patch('paper_dashboard.Dashboard.step'),patch.object(self.c,'collect',side_effect=[None,OSError('journal')]):
   self.c.step()
  self.assertFalse(self.c.db_ok)
  self.assertTrue(self.c.gate.paused)
  self.assertTrue(self.c.runtime.risk.halted)
  self.assertEqual(self.c.error,'OSError')

 def test_failed_journal_write_does_not_advance_cursor_or_memory(self):
  from unittest.mock import patch
  scanner=self.c.cycle.scanner
  scanner.finish_decision(scanner.begin_decision('first'),'first','accepted')
  with patch('paper_admin.atomic_write',side_effect=OSError('disk')):
   with self.assertRaises(OSError): self.c.collect()
  self.assertEqual(self.c.pending,[])
  self.assertEqual(self.c.audit_seen,0)
  self.assertEqual(self.c.fill_offset,0)
  self.c.collect(); self.c.flush()
  self.assertEqual(len([p for k,p in self.a.events if k=='decision']),1)
 def test_failed_archive_retains_durable_pending_for_retry(self):
  from unittest.mock import patch
  scanner=self.c.cycle.scanner
  scanner.finish_decision(scanner.begin_decision('first'),'first','accepted')
  self.c.collect()
  saved=self.c.journal.read_bytes()
  with patch.object(self.a,'record',side_effect=OSError('database')):
   with self.assertRaises(OSError): self.c.flush()
  self.assertEqual(self.c.journal.read_bytes(),saved)
  self.assertEqual(len(self.c.pending),1)
  self.c.flush()
  self.assertEqual(json.loads(self.c.journal.read_text()),[])
  self.assertEqual(len([p for k,p in self.a.events if k=='decision']),1)

 def test_unarchived_decisions_survive_rolling_display_window(self):
  scanner=self.c.cycle.scanner
  with scanner.journal.transaction() as conn:
   conn.executemany("INSERT INTO decisions(order_id,reason) VALUES (?,?)",[(str(i),'reserved') for i in range(1005)])
  scanner.audit=[('1004','reserved')]
  self.c.drain()
  decisions=[p for k,p in self.a.events if k=='decision']
  self.assertEqual(len(decisions),1005)
  self.assertEqual([p['index'] for p in decisions],list(range(1005)))
  self.assertEqual(scanner.journal.acknowledged(),1005)

 def test_idle_archive_never_rewrites_journal_or_cursor(self):
  from unittest.mock import patch
  with patch('paper_admin.atomic_write') as write,patch.object(self.a,'record') as record,patch.object(self.c.cycle.scanner.journal,'acknowledge') as ack:
   self.c.collect(); self.c.flush(); self.c.collect(); self.c.flush()
   write.assert_not_called()
   record.assert_not_called()
   ack.assert_not_called()
 def test_decision_pending_lookup_uses_partial_index(self):
  journal=self.c.cycle.scanner.journal
  with journal.transaction() as conn:
   conn.executemany("INSERT INTO decisions(order_id,reason) VALUES (?,?)",[(str(i),'reserved') for i in range(10000)])
   plan=conn.execute("EXPLAIN QUERY PLAN SELECT 1 FROM decisions WHERE seq<=? AND reason IS NULL LIMIT 1",(10000,)).fetchall()
   self.assertTrue(any("decisions_unconfirmed_idx" in row[3] for row in plan),plan)
  journal.acknowledge(10000)
  journal.acknowledge(10000)
  self.assertEqual(journal.after(10000),[])

 def test_archive_batches_mixed_fills_and_decisions_without_loss(self):
  from decimal import Decimal as D
  from execution_sim import Order
  from unittest.mock import patch
  self.c.ARCHIVE_BATCH=3
  r=self.c.runtime
  r.sim.submit(Order('test','BTC',1,D(5),0))
  for t in range(1,6): r.sim.tick('BTC',t,D(99),D(100),D(1))
  scanner=self.c.cycle.scanner
  for i in range(7):
   scanner.finish_decision(scanner.begin_decision(str(i)),str(i),'reserved')
  sizes=[]
  original=self.c.flush
  def flush():
   sizes.append(len(self.c.pending))
   return original()
  with patch.object(self.c,'flush',side_effect=flush): self.c.drain()
  self.assertLessEqual(max(sizes),3)
  self.assertEqual(self.c.fill_offset,5)
  self.assertEqual(scanner.journal.acknowledged(),7)
  self.assertEqual(len([v for k,v in self.a.events if k=='fill']),5)
  self.assertEqual([v['index'] for k,v in self.a.events if k=='decision'],list(range(7)))
  self.assertEqual(json.loads(self.c.journal.read_text()),[])
  self.c.drain()
  self.assertEqual(len(self.a.events),12)
