import unittest
from dataclasses import replace
from decimal import Decimal as D
from market_adapters import Market,Instrument
from offline_order_plan import OrderPlan,build

class OfflineOrderPlanTests(unittest.TestCase):
    def plan(self,m):
        symbol={Market.SPOT:"BTC-USDT",Market.MARGIN:"BTC-USDT",Market.SWAP:"BTC-USDT-SWAP",Market.FUTURES:"BTC-USDT-271231"}[m]
        s=Instrument(m,symbol,D(1),D(1),D(".1"),D(".01") if m in (Market.SWAP,Market.FUTURES) else D(1),D(1) if m==Market.SPOT else D(3),2000 if m==Market.FUTURES else None)
        return OrderPlan(s,"abc",1,D(2),D(100),"entry")
    def test_four_markets(self):
        for m in Market:
            p=build(self.plan(m),1000)
            self.assertEqual(p["market"],m.value)
            self.assertFalse(p["exchange_submission_enabled"])
            self.assertEqual(D(p["base_quantity"]),D(".02") if m in (Market.SWAP,Market.FUTURES) else D(2))
    def test_exit_not_reversal(self):
        for m in Market:
            p=replace(self.plan(m),purpose="exit",direction=-1,position_lots=D(2))
            self.assertEqual(build(p,1000)["purpose"],"exit")
            with self.assertRaises(ValueError):build(replace(p,lots=D(3)),1000)
    def test_short_cash_rejected(self):
        with self.assertRaises(ValueError):build(replace(self.plan(Market.SPOT),direction=-1),1000)
    def test_expired_futures(self):
        with self.assertRaises(ValueError):build(self.plan(Market.FUTURES),2000)
    def test_bad_tick_and_lot(self):
        p=self.plan(Market.SWAP)
        for q in (replace(p,lots=D("1.5")),replace(p,limit=D("100.01"))):
            with self.assertRaises(ValueError):build(q,1000)
