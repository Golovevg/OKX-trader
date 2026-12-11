import unittest,tempfile
from pathlib import Path
from decimal import Decimal as D
from multi_runtime import MultiRuntime
from risk_engine import Request
class Store:
    def status(self): return dict(mode='research',paused=False)
class SettlementTests(unittest.TestCase):
    def test_funding_restart(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'state'; r=MultiRuntime(p,Store(),D(100))
            req=Request('entry','BTC','crypto',1,D(100),D(95),D('.001'),D('.001'),D(1),D(1),D('.0005'),D(0),0)
            self.assertTrue(r.submit(req,D(110),0).accepted)
            r.tick('BTC',1,D(99),D(100),D(1)); q=r.ledger.positions['BTC'].quantity
            before=r.account()['equity']; self.assertTrue(r.accrue_funding('BTC',2,D(100),D('.001')))
            self.assertEqual(r.account()['equity'],before-q*D('.1'))
            r=MultiRuntime(p,Store(),D(100)); self.assertEqual(r.account()['equity'],before-q*D('.1'))
            self.assertFalse(r.accrue_funding('BTC',2,D(100),D('.001')))
            with self.assertRaises(ValueError): r.accrue_funding('BTC',2,D(100),D('.002'))
    def test_same_timestamp_requires_historical_reconciliation(self):
        from funding_reconcile import reconcile
        with tempfile.TemporaryDirectory() as t:
            r=MultiRuntime(Path(t)/'state',Store(),D(100))
            req=Request('entry','BTC','crypto',1,D(100),D(95),D('.001'),D('.001'),D(1),D(1),D('.0005'),D(0),0)
            self.assertTrue(r.submit(req,D(110),0).accepted)
            r.tick('BTC',1,D(99),D(100),D(1))
            before=r.account()['equity']
            with self.assertRaises(ValueError):r.accrue_funding('BTC',1,D(100),D('.001'))
            self.assertFalse(r.cash_events)
            self.assertEqual(reconcile(r,'BTC',[(1,D(100),D('.001'))],1),1)
            self.assertEqual(r.account()['equity'],before)
            self.assertFalse(r.accrue_funding('BTC',1,D(100),D('.001')))
    def test_flat_and_late(self):
        with tempfile.TemporaryDirectory() as t:
            r=MultiRuntime(Path(t)/'state',Store(),D(100)); r.tick('BTC',5,D(99),D(100),D(1))
            with self.assertRaises(ValueError): r.accrue_funding('BTC',4,D(100),D('.001'))
            r.accrue_funding('BTC',6,D(100),D('.001')); self.assertEqual(r.account()['equity'],D(100))
