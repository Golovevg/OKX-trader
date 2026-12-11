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
    def test_reject_validation_crossing_holdout(self):
        from okx_reference import timestamp
        p=self.payload()
        p["result"]["folds"][0]["test_end_exclusive"]=timestamp("2026-01-02")
        with self.assertRaisesRegex(ValueError,"cross holdout"):freeze(p)
        p=self.payload();p["result"]["folds"].append(dict(p["result"]["folds"][0]))
        with self.assertRaisesRegex(ValueError,"overlap"):freeze(p)
        p=self.payload();p["result"]["folds"][0]["selected"]=-1
        p["result"]["folds"][0]["scores"]=[{"index":-1,"eligible":True}]
        with self.assertRaises(ValueError):freeze(p)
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

    def test_fixed_candidate_qualification(self):
        from evaluation_protocol import qualify_fixed
        result={"trades":[{"net":D(2)}]*100+[{"net":D(-1)}]*100,
                "sharpe":1.2,"max_dd":D(".1"),"final":D(200),"halted":False,"unclosed_positions":{}}
        self.assertTrue(qualify_fixed(result,D(100),Limits())["fixed_candidate_qualified"])
        missing=dict(result);del missing["unclosed_positions"]
        self.assertFalse(qualify_fixed(missing,D(100),Limits())["fixed_candidate_qualified"])
        for changes in ({"unclosed_positions":None},{"unclosed_positions":{"BTC":D(1)}},
                        {"halted":0},{"max_dd":D("-.1")},{"max_dd":D("NaN")},
                        {"final":D("Infinity")},{"sharpe":True}):
            with self.subTest(changes=changes):
                self.assertFalse(qualify_fixed({**result,**changes},D(100),Limits())["fixed_candidate_qualified"])
        for changes in ({"trades":result["trades"][:-1]},{"sharpe":.9},{"sharpe":float("nan")},
                        {"max_dd":D(".16")},{"halted":True},{"final":D(100)},
                        {"trades":[{"net":D(1)}]*100+[{"net":D(-1)}]*100},
                        {"trades":[{"net":D(1)}]*200}):
            with self.subTest(changes=changes):
                self.assertFalse(qualify_fixed({**result,**changes},D(100),Limits())["fixed_candidate_qualified"])
