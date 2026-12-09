import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from continuous_runtime import ContinuousRuntime
from risk_engine import Request
class Store:
    def status(self): return dict(mode='research',paused=False)
class ContinuousTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory(); self.addCleanup(t.cleanup); self.p=Path(t.name)/'state'; self.r=ContinuousRuntime(self.p,Store(),D(10000))
    def req(self,id='a',t=0): return Request(id,'BTC','crypto',1,D(100),D(90),D(1),D(1),D(1),D(1),D('.0005'),D(0),t)
    def test_cycle(self):
        self.assertTrue(self.r.submit(self.req(),D(120),0).accepted)
        self.r.tick('BTC',1,D(99),D(100),D(100))
        self.r.tick('BTC',2,D(120),D(121),D(100))
        self.r.tick('BTC',3,D(119),D(120),D(1))
        self.assertIsNotNone(self.r.meta)
        self.r.tick('BTC',4,D(119),D(120),D(100))
        self.assertIsNone(self.r.meta); self.assertGreater(self.r.account()['realized'],0)
        self.assertTrue(self.r.submit(self.req('b',4),D(120),4).accepted)
    def test_restart(self):
        self.r.submit(self.req(),D(120),0); self.r.tick('BTC',1,D(99),D(100),D(1))
        r=ContinuousRuntime(self.p,Store(),D(10000)); self.assertEqual(r.ledger.positions,self.r.ledger.positions); self.assertFalse(r.ready()); self.assertEqual(r.meta,self.r.meta)
    def test_stop(self):
        self.r.submit(self.req(),D(120),0); self.r.tick('BTC',1,D(99),D(100),D(100)); self.r.tick('BTC',2,D(89),D(90),D(100)); self.r.tick('BTC',3,D(88),D(89),D(100)); self.assertLess(self.r.account()['realized'],0)
