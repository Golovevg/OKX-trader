import unittest
from decimal import Decimal as D
from market_adapters import Market,Instrument,Intent
from market_coordinator import Coordinator,CapitalPolicy
from risk_engine import Snapshot,Limits

class MarketTests(unittest.TestCase):
    def setUp(self):
        self.c=Coordinator(Limits(group_risk=D(".02")))
        self.s=Snapshot(D(100),D(100),D(100),0,True,True,True)
        self.p=CapitalPolicy({m:D(".2") for m in Market},D(".2"))
    def intent(self,market=Market.SPOT,side=1,id="a",base="BTC"):
        suffix={Market.SPOT:"",Market.MARGIN:"",Market.SWAP:"-SWAP",Market.FUTURES:"-271231"}[market]
        spec=Instrument(market,base+"-USDT"+suffix,D(".001"),D(".001"),D(".01"),D(1),D(1),9999999999999 if market==Market.FUTURES else None)
        return Intent(id,spec,side,D(100),D(99 if side==1 else 101),D(".001"),D(0),0)
    def test_unconfigured(self):
        self.assertEqual(self.c.reserve(self.intent(),self.s,0).reason,"allocation_unconfigured")
    def test_approval(self):
        with self.assertRaises(ValueError):self.c.configure(self.p)
    def test_markets(self):
        for m in Market:
            c=Coordinator();c.configure(self.p,approved=True)
            self.assertTrue(c.reserve(self.intent(m),self.s,0).accepted)
            self.assertLessEqual(c.risk.pending["a"].margin,D(20))
    def test_cash_short(self):
        self.c.configure(self.p,approved=True)
        self.assertFalse(self.c.reserve(self.intent(side=-1),self.s,0).accepted)
    def test_shared_exposure(self):
        self.c.configure(self.p,approved=True)
        self.assertTrue(self.c.reserve(self.intent(),self.s,0).accepted)
        self.assertFalse(self.c.reserve(self.intent(Market.SWAP,id="b"),self.s,0).accepted)
    def test_bad_policy(self):
        with self.assertRaises(ValueError):CapitalPolicy({m:D(".3") for m in Market},D(0))
    def test_confirmed_release(self):
        self.c.configure(self.p,approved=True);self.c.reserve(self.intent(),self.s,0)
        with self.assertRaises(ValueError):self.c.release("a")
        self.c.release("a",confirmed_cancelled=True)
        self.assertFalse(self.c.risk.pending)
