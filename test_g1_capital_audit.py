import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from dataclasses import replace
from durable_capital import DurableCapital
from market_gateway import Gateway,ApprovedPlan
from market_coordinator import CapitalPolicy,Coordinator
from market_adapters import Market,Instrument,Intent
from risk_engine import Snapshot,Limits

class G1Tests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.path=Path(t.name)/"db";self.c=DurableCapital(self.path,Limits())
        self.p=CapitalPolicy({m:D(".8") if m==Market.SPOT else D(0) for m in Market},D(".2"))
        self.spec=Instrument(Market.SPOT,"BTC-USDT",D(".001"),D(".001"),D(".01"),D(1),D(1))
        self.g=Gateway(self.c);self.g.configure(ApprovedPlan(self.p,(self.spec,)),approved=True);self.g.start_offline(operator_confirmed=True)
        self.s=Snapshot(D(100),D(100),D(100),0,True,True,True)
    def enter(self,s=None):
        return self.g.plan_entry("a",Market.SPOT,"BTC-USDT",1,D(100),D(90),D(".001"),D(0),0,s or self.s,0)
    def test_drawdown_even_no_budget(self):
        co=Coordinator();co.configure(self.p,approved=True)
        i=Intent("a",self.spec,1,D(100),D(90),D(".001"),D(0),0)
        self.assertEqual(co.reserve(i,replace(self.s,equity=D(80),free_margin=D(0)),0).reason,"drawdown")
        self.assertTrue(co.risk.halted)
    def test_peak_persists_without_order(self):
        self.enter(replace(self.s,equity=D(120),peak=D(120),free_margin=D(0)))
        self.assertEqual(self.enter(self.s).reason,"drawdown")
        self.assertTrue(self.c.status()["halted"])
    def test_peak_survives_restart(self):
        self.enter(replace(self.s,equity=D(120),peak=D(120),free_margin=D(0)))
        c=DurableCapital(self.path,Limits());g=Gateway(c)
        g.configure(ApprovedPlan(self.p,(self.spec,)),approved=True);g.start_offline(operator_confirmed=True)
        self.assertEqual(g.plan_entry("b",Market.SPOT,"BTC-USDT",1,D(100),D(90),D(".001"),D(0),0,self.s,0).reason,"drawdown")
    def test_same_weights_different_specs(self):
        g2=Gateway(self.c);g2.configure(ApprovedPlan(self.p,(replace(self.spec,tick_size=D(".1")),)),approved=True);g2.start_offline(operator_confirmed=True)
        self.assertEqual(self.enter().reason,"plan_changed")
    def test_storage_fault_latched(self):
        import sqlite3
        with self.c.transaction() as c:c.execute("CREATE TRIGGER broken BEFORE INSERT ON capital_reservations BEGIN SELECT RAISE(ABORT,'test'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.enter()
        self.assertTrue(self.c.status()["storage_fault"])
        self.assertEqual(self.enter().reason,"storage_fault_latched")
