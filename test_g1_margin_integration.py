import unittest
from decimal import Decimal as D
from portfolio_v3 import Instrument,Series,simulate_portfolio
from strategies import Signal

class MarginIntegration(unittest.TestCase):
    def run_side(self,side,rate):
        rows=[[str(i*300000),"100","101","99","100","1","1","100","1"] for i in range(3)]
        s=Series(Instrument("margin","crypto",D(".001"),D(".001"),D(1),D(".001"),D(0),D(2)),rows,{"s":[Signal(i*300000,side,10) for i in range(3)]},[D(rate)]*3)
        return simulate_portfolio({"BTC":s},"5m")
    def test_long_interest(self):
        r=self.run_side(1,".01");t=r["trades"][0]
        self.assertEqual(r["carry"],t["quantity"]*D(100)/2*D(".02"))
        self.assertEqual(r["final"],D(100)+t["net"])
    def test_short_interest_and_buyback_fee(self):
        r=self.run_side(-1,".01");t=r["trades"][0]
        self.assertEqual(r["carry"],t["quantity"]*D(100)*D(".02"))
        self.assertEqual(r["fees"],t["quantity"]*D(100)*D(".001")*D("2.02"))
        self.assertEqual(r["final"],D(100)+t["net"])
