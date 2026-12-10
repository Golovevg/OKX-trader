import unittest
from evaluation_protocol import freeze,canonical_hash,evaluate
from portfolio import Instrument
from portfolio_walkforward_v3 import History
from decimal import Decimal as D
from risk_engine import Limits

class ProtocolTests(unittest.TestCase):
    def payload(self):
        return {"mode":"scenario_only","manifest":{"candidates":[[{"bar":"5m","strategy":"momentum","params":{}}]],"limits":{},"settings":{"initial":"100","warmup":200},"holdout_start":"2026-01-01","instruments":{}},"result":{"halted":False,"initial":"100","final":"101","folds":[{"selected":0,"scores":[{"index":0,"eligible":True}],"test_start":1,"test_end_exclusive":2}]},"code_sha256":{}}
    def test_freeze(self):
        f=freeze(self.payload())
        self.assertEqual(f["sha256"],canonical_hash(f["frozen"]))
        self.assertEqual(f["frozen"]["index"],0)
    def test_reject_flat(self):
        p=self.payload();p["result"]["final"]="100"
        with self.assertRaises(ValueError):freeze(p)
    def test_stress_flat(self):
        rows=[[str(i*300000),"100","100","100","100","1","1","100","1"] for i in range(220)]
        h=History(Instrument("margin","crypto",D(".001"),D(".001"),D(1),D(".001"),D(".001"),D(1)),rows,[D(0)]*220)
        for scenario in ("baseline","combined","fee_2x","slippage_2x","slippage_3x","carry_2x"):
            r=evaluate({"BTC-USDT":h},{("5m","momentum"):{}},start=200*300000,end=220*300000,warmup=200,initial=D(100),limits=Limits(),scenario=scenario)
            self.assertEqual(r["final"],D(100))
            self.assertEqual(len(r["equity"]),20)
