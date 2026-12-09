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
