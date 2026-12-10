import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from durable_capital import DurableCapital
from market_gateway import Gateway,ApprovedPlan
from market_adapters import Market,Instrument
from market_coordinator import CapitalPolicy
from risk_engine import Limits,Snapshot

class ReservedPlanTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.c=DurableCapital(Path(t.name)/"db",Limits())
        self.g=Gateway(self.c)
        p=CapitalPolicy({m:D(".8") if m==Market.SPOT else D(0) for m in Market},D(".2"))
        s=Instrument(Market.SPOT,"BTC-USDT",D(".001"),D(".001"),D(".01"),D(1),D(1))
        self.g.configure(ApprovedPlan(p,(s,)),approved=True)
        self.g.start_offline(operator_confirmed=True)
        self.s=Snapshot(D(100),D(100),D(100),0,True,True,True)
    def reserve(self):
        d=self.g.plan_entry("a",Market.SPOT,"BTC-USDT",1,D(100),D(90),D(".001"),D(0),0,self.s,0)
        self.assertTrue(d.accepted)
        return d
    def test_atomic_plan_and_consumption(self):
        d=self.reserve()
        plan=self.g.prepare_offline("a",0)
        self.assertEqual(D(plan["lots"]),d.lots)
        self.assertFalse(plan["exchange_submission_enabled"])
        self.assertEqual(self.c.ledger.states()[0]["state"],"unknown")
        with self.assertRaises(ValueError):self.g.prepare_offline("a",0)
    def test_stale(self):
        self.reserve()
        with self.assertRaises(ValueError):self.g.prepare_offline("a",16000)
        self.assertEqual(self.c.ledger.states(),[])
    def test_halt(self):
        self.reserve();self.g.halt()
        with self.assertRaises(ValueError):self.g.prepare_offline("a",0)
    def test_no_reservation(self):
        with self.assertRaises(ValueError):self.g.prepare_offline("a",0)
