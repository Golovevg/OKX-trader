import unittest,tempfile
from pathlib import Path
from decimal import Decimal as D
from multi_runtime import MultiRuntime
from risk_engine import Request
from funding_reconcile import reconcile
class Store:
    def status(self): return dict(mode='research',paused=False)
class ReconcileTests(unittest.TestCase):
    def test_closed_position_and_restart(self):
        for side in (1,-1):
            with tempfile.TemporaryDirectory() as t:
                path=Path(t)/'state'; r=MultiRuntime(path,Store(),D(100))
                req=Request('entry','BTC','crypto',side,D(100),D(100-5*side),D('.001'),D('.001'),D(1),D(1),D('.0005'),D(0),0)
                self.assertTrue(r.submit(req,D(100+10*side),0).accepted)
                r.tick('BTC',1,D(100),D(100),D(1)); q=r.ledger.positions['BTC'].quantity
                r.apply_signal('BTC',0,2); r.tick('BTC',3,D(100),D(100),D(1))
                before=r.account()['equity']; self.assertEqual(reconcile(r,'BTC',[(2,D(100),D('.001'))],4),1)
                self.assertEqual(r.account()['equity'],before-q*D('.1'))
                r=MultiRuntime(path,Store(),D(100)); self.assertEqual(reconcile(r,'BTC',[(2,D(100),D('.001'))],4),0)
    def test_invalid_batch(self):
        with tempfile.TemporaryDirectory() as t:
            r=MultiRuntime(Path(t)/'state',Store(),D(100))
            with self.assertRaises(ValueError): reconcile(r,'BTC',[(1,D(100),D('.001')),(3,D(100),D('.001'))],2)
            self.assertFalse(r.cash_events)
            with self.assertRaises(ValueError): reconcile(r,'BTC',[(1,D(100),D('.001')),(1,D(100),D('.002'))],2)
            self.assertFalse(r.cash_events)
    def test_storage_failure_during_cash_batch_halts_and_recovers_committed_state(self):
        import sqlite3
        from unittest.mock import patch
        from runtime_cache import DiskMap
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'state'
            r=MultiRuntime(path,Store(),D(100))
            before=r.account().copy()
            original=DiskMap.__setitem__
            def fail_second(mapping,key,value):
                if mapping is r.cash_events and key=='funding:BTC:2':
                    raise sqlite3.OperationalError('injected disk write fault')
                return original(mapping,key,value)
            with patch.object(DiskMap,'__setitem__',fail_second):
                with self.assertRaises(sqlite3.OperationalError):
                    reconcile(r,'BTC',[(1,D(100),D('.001')),(2,D(100),D('.001'))],2)
            self.assertTrue(r.risk.halted)
            self.assertTrue(r.sim.halted)
            self.assertFalse(r.ready())
            restored=MultiRuntime(path,Store(),D(100))
            self.assertTrue(restored.risk.halted)
            self.assertFalse(restored.cash_events)
            self.assertEqual(restored.account(),before)
