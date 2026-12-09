import unittest,tempfile
from pathlib import Path
from decimal import Decimal as D
from multi_runtime import MultiRuntime
from risk_engine import Request
from portfolio import consensus
from strategies import Signal
class Store:
 def status(self): return dict(mode='research',paused=False)
class ParityTests(unittest.TestCase):
 def test_consensus(self):
  self.assertEqual(consensus([Signal(0,1,2),Signal(0,-1,3)]),(0,None))
  self.assertEqual(consensus([Signal(0,1,2),Signal(0,1,3)]),(1,D(3)))
 def test_exit_100(self):
  with tempfile.TemporaryDirectory() as t:
   r=MultiRuntime(Path(t)/'state',Store(),D(100)); req=Request('BTC:momentum:1000:0','BTC','crypto',1,D(100),D(95),D('.001'),D('.001'),D(1),D(1),D('.0005'),D(0),0)
   self.assertTrue(r.submit(req,D(110),0).accepted)
   r.tick('BTC',1,D(99),D(100),D(1)); self.assertTrue(r.ledger.positions['BTC'].quantity)
   self.assertTrue(r.apply_signal('BTC',-1,2)); self.assertTrue(r.apply_signal('BTC',0,2)); r.tick('BTC',3,D(99),D(100),D(1)); self.assertNotIn('BTC',r.meta)
