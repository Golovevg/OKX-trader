import unittest
from decimal import Decimal as D
from portfolio_v3 import Instrument,Series,simulate_portfolio
from strategies import Signal

class CashSpotTests(unittest.TestCase):
    def series(self,side=1,leverage=D(1),carry=D(0)):
        rows=[[str(i*300000),"100","101","99","100","1","1","100","1"] for i in range(3)]
        return Series(Instrument("spot","crypto",D(".001"),D(".001"),D(1),D(".001"),D(0),leverage),rows,{"s":[Signal(i*300000,side,10) for i in range(3)]},[carry]*3)
    def test_long(self):
        r=simulate_portfolio({"BTC":self.series()},"5m")
        self.assertEqual(len(r["trades"]),1)
        self.assertEqual(r["carry"],0)
        self.assertLess(r["final"],D(100))
    def test_no_short(self):
        self.assertEqual(simulate_portfolio({"BTC":self.series(-1)},"5m")["trades"],[])
    def test_no_borrow(self):
        for s in (self.series(leverage=D(2)),self.series(carry=D(".001"))):
            with self.assertRaises(ValueError):simulate_portfolio({"BTC":s},"5m")
