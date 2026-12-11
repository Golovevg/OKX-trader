import unittest
from decimal import Decimal as D
from paper_analytics import metrics,daily_sharpe,trade_stats
from paper_dashboard import refresh_specs,render
from execution_sim import ExecutionSimulator,Order
from position_ledger import Ledger
from types import SimpleNamespace
class DashboardTests(unittest.TestCase):
 def test_roundtrip(self):
  s=ExecutionSimulator(); s.submit(Order('BTC:momentum:1000:0','BTC',1,D(2),0)); s.tick('BTC',1,D(99),D(100),D(2)); s.submit(Order('exit:BTC:momentum:1000:0','BTC',-1,D(2),1)); s.tick('BTC',2,D(110),D(111),D(1)); self.assertEqual(trade_stats(SimpleNamespace(sim=s,ledger=Ledger(D(1000))))['total']['trades'],0); s.tick('BTC',3,D(110),D(111),D(1)); a=trade_stats(SimpleNamespace(sim=s,ledger=Ledger(D(1000)))); self.assertEqual(a['groups']['strategy:momentum']['net'],D('19.7900'))
 def test_specs(self):
  c={'instruments':{'BTC-USDT-SWAP':{}}}; r=dict(instId='BTC-USDT-SWAP',instType='SWAP',ctType='linear',settleCcy='USDT',ctValCcy='BTC',state='live',lotSz='1',minSz='1',ctVal='.01'); self.assertTrue(refresh_specs(c,lambda *a:[r])['specifications_verified']); r['ctValCcy']='USD'; self.assertRaises(ValueError,refresh_specs,c,lambda *a:[r])
 def test_missing(self):
  self.assertIsNone(metrics([])['win_rate']); self.assertIsNone(daily_sharpe([(0,'100'),(86400000,'101')]))
 def test_render(self):
  s=dict(account={'equity':D(100)},paused=True,halted=False,error=None,history=[[1,'100','100']],analytics={'total':metrics([]),'groups':{}},sharpe=None,positions={'<script>':1},fills=[],report=None,config={}); h=render(s,'token'); self.assertIn('&lt;script&gt;',h); self.assertIn('polyline',h); self.assertIn('simulation only',h)

 def test_compaction_preserves_daily_sharpe(self):
  from paper_dashboard import compact_history,HISTORY_RECENT,DAY_MS
  samples=[[d*DAY_MS+i*1000,str(100+d+(d%3)*i/1000),'200'] for d in range(45) for i in range(100)]
  compact=compact_history(samples)
  self.assertLessEqual(len(compact),HISTORY_RECENT+45)
  self.assertEqual(compact[-HISTORY_RECENT:],samples[-HISTORY_RECENT:])
  self.assertEqual(daily_sharpe([(t,e) for t,e,p in compact]),daily_sharpe([(t,e) for t,e,p in samples]))
  self.assertEqual(compact_history(compact),compact)

 def test_incremental_trade_stats_match_full_replay(self):
  from paper_analytics import TradeStats
  from unittest.mock import patch
  cache=TradeStats(); sim=ExecutionSimulator(); runtime=SimpleNamespace(sim=sim,ledger=Ledger(D(1000)))
  t=0
  for i in range(20):
   ident=f'BTC:momentum:1000:{i}'
   side=1 if i%2==0 else -1
   sim.submit(Order(ident,'BTC',side,D(2),t))
   t+=1; sim.tick('BTC',t,D(99),D(100),D(1))
   self.assertEqual(cache.update(runtime),trade_stats(runtime))
   t+=1; sim.tick('BTC',t,D(99),D(100),D(1))
   sim.submit(Order('exit:'+ident,'BTC',-side,D(2),t))
   t+=1; sim.tick('BTC',t,D(102),D(103),D(1))
   self.assertEqual(cache.update(runtime),trade_stats(runtime))
   t+=1; sim.tick('BTC',t,D(102),D(103),D(1))
   with patch.object(cache.ledger,'apply',wraps=cache.ledger.apply) as apply:
    self.assertEqual(cache.update(runtime),trade_stats(runtime))
    self.assertEqual(apply.call_count,1)
    cache.update(runtime); self.assertEqual(apply.call_count,1)
  runtime.sim=ExecutionSimulator()
  self.assertEqual(cache.update(runtime),trade_stats(runtime))

 def test_equity_history_bounds_recent_memory_preserves_daily_sharpe(self):
  import json,tempfile
  from pathlib import Path
  from equity_history import EquityHistory,HISTORY_RECENT,DAY_MS
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'equity_history.json'
   samples=[[day*DAY_MS+i*1000,str(100+day+(day%3)*i/1000),'200'] for day in range(45) for i in range(30)]
   path.write_text(json.dumps(samples))
   h=EquityHistory(path)
   expected=daily_sharpe([(t,e) for t,e,p in samples])
   self.assertEqual(h.sharpe(),expected)
   self.assertEqual(h.recent(),samples[-HISTORY_RECENT:])
   self.assertEqual(len(json.loads(path.read_text())),HISTORY_RECENT)
   t=45*DAY_MS; h.append(t,'150','200')
   samples.append([t,'150','200'])
   restored=EquityHistory(path)
   self.assertEqual(restored.sharpe(),daily_sharpe([(t,e) for t,e,p in samples]))
   self.assertEqual(restored.recent(),samples[-HISTORY_RECENT:])
   restored.path.unlink()
   with self.assertRaises(ValueError): EquityHistory(path)
