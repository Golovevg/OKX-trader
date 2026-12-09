import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from integrated_runtime import Runtime
from risk_engine import Snapshot, Request

class Store:
    paused=False
    def status(self): return dict(mode='research',paused=self.paused)

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.path=Path(t.name)/'state.json'; self.store=Store()
        self.r=Runtime(self.path,self.store)
        self.s=Snapshot(D(10000),D(10000),D(10000),0,True,True,True)
        self.q=Request('a','BTC','crypto',1,D(100),D(90),D(1),D(1),D(1),D(1),D('.0005'),D(0),0)
    def test_fill_halts(self):
        self.assertTrue(self.r.submit(self.s,self.q,0).accepted)
        self.assertEqual(len(self.r.tick('BTC',1,D(99),D(100),D(1))),1)
        self.assertTrue(self.r.status()['halted'])
        self.assertEqual(self.r.tick('BTC',2,D(99),D(100),D(1)),[])
    def test_restart(self):
        self.assertTrue(self.r.submit(self.s,self.q,0).accepted)
        r=Runtime(self.path,self.store)
        self.assertTrue(r.status()['halted']); self.assertFalse(r.submit(self.s,self.q,0).accepted)
    def test_pause(self):
        self.store.paused=True
        self.assertFalse(self.r.submit(self.s,self.q,0).accepted)
    def test_duplicate(self):
        self.assertTrue(self.r.submit(self.s,self.q,0).accepted)
        self.assertFalse(self.r.submit(self.s,self.q,0).accepted)
