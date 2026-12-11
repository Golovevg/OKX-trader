import unittest
from decimal import Decimal as D
from g1_019_fixed import independent_metrics, DAY, STEP

class FixedEvidenceTests(unittest.TestCase):
    def fixture(self):
        initial=D("100")
        curve=[(i*STEP, D("100") if i<288 else D("101")) for i in range(576)]
        # First complete day return zero, second 1%; one positive closed trade.
        from math import sqrt
        return dict(equity=curve,final=D("101"),trades=[dict(entry_ts=0,exit_ts=STEP,net=D("1"))],
            max_dd=D(0),halted=False,unclosed_positions={},fixed_candidate_qualified=False,
            fixed_candidate_trade_count=1,fixed_candidate_profit_factor=None,sharpe=sqrt(365/2))
    def check(self,r):
        return independent_metrics(r,0,2*DAY,D("100"),D(".15"),
            dict(min_trades=200,min_profit_factor="1.5",min_sharpe=1))
    def test_insufficient_sample(self):
        self.assertFalse(self.check(self.fixture())["qualified_scenario"])
    def test_reject_incomplete_curve(self):
        r=self.fixture();r["equity"].pop()
        with self.assertRaisesRegex(ValueError,"Incomplete"):self.check(r)
    def test_reject_tampered_qualification(self):
        r=self.fixture();r["fixed_candidate_qualified"]=True
        with self.assertRaisesRegex(ValueError,"qualification mismatch"):self.check(r)
    def test_reject_tampered_cash(self):
        r=self.fixture();r["trades"][0]["net"]=D("2")
        with self.assertRaisesRegex(ValueError,"cash reconciliation"):self.check(r)
    def test_reject_outside_trade(self):
        r=self.fixture();r["trades"][0]["exit_ts"]=2*DAY
        with self.assertRaisesRegex(ValueError,"outside evaluation"):self.check(r)
    def test_reject_understated_drawdown(self):
        r=self.fixture();r["equity"][2]=(2*STEP,D("90"))
        with self.assertRaisesRegex(ValueError,"drawdown smaller"):self.check(r)
    def test_reject_tampered_sharpe(self):
        r=self.fixture();r["sharpe"]=1
        with self.assertRaisesRegex(ValueError,"Sharpe mismatch"):self.check(r)

if __name__=="__main__":unittest.main()
