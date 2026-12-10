import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from market_gateway import Gateway,ApprovedPlan
from market_adapters import Market,Instrument
from market_coordinator import CapitalPolicy
from durable_capital import DurableCapital
from risk_engine import Limits,Snapshot

class GatewayTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.path=Path(t.name)/"db";self.c=DurableCapital(self.path,Limits(group_risk=D(".02")))
        self.g=Gateway(self.c)
        self.p=CapitalPolicy({m:D(".2") for m in Market},D(".2"))
        symbols=("BTC-USDT","ETH-USDT","SOL-USDT-SWAP","XRP-USDT-271231")
        self.specs=tuple(Instrument(m,s,D(".001"),D(".001"),D(".01"),D(1),D(1),9999999999999 if m==Market.FUTURES else None) for m,s in zip(Market,symbols))
        self.plan=ApprovedPlan(self.p,self.specs)
        self.s=Snapshot(D(100),D(100),D(100),0,True,True,True)
    def start(self):
        self.g.configure(self.plan,approved=True);self.g.start_offline(operator_confirmed=True)
    def enter(self,s,side=1,price=D(100)):
        return self.g.plan_entry(s.market.value,s.market,s.symbol,side,price,D(90 if side==1 else 110),D(".001"),D(0),0,self.s,0)
    def test_unconfigured(self):
        self.assertFalse(self.enter(self.specs[0]).accepted)
    def test_four_markets(self):
        self.start()
        for s in self.specs:
            self.assertTrue(self.enter(s,1 if s.market==Market.SPOT else -1).accepted)
        r=self.c.status()["reservations"]
        self.assertEqual({x["market"] for x in r},{m.value for m in Market})
        self.assertLessEqual(D(self.c.status()["held_margin"]),D(80))
    def test_spot_short(self):
        self.start();self.assertFalse(self.enter(self.specs[0],-1).accepted)
    def test_tick(self):
        self.start();self.assertFalse(self.enter(self.specs[0],price=D("100.001")).accepted)
    def test_restart_requires_plan(self):
        self.start();self.assertTrue(self.enter(self.specs[0]).accepted)
        g=Gateway(DurableCapital(self.path,self.c.limits))
        self.assertFalse(g.status()["plan_configured"]);self.assertTrue(g.status()["capital"]["halted"])
    def test_disabled_market(self):
        with self.assertRaises(ValueError):ApprovedPlan(self.p,self.specs[:1])
    def test_halt(self):
        self.start();self.g.halt();self.assertFalse(self.enter(self.specs[0]).accepted)
    def test_policy_change(self):
        self.start()
        self.c.configure(CapitalPolicy({m:D(".1") for m in Market},D(".6")),approved=True)
        self.c.resume_offline(operator_confirmed=True)
        self.assertFalse(self.enter(self.specs[0]).accepted)
