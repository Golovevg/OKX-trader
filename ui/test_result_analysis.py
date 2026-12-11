import unittest
from result_analysis import metrics
class AnalysisTests(unittest.TestCase):
    def test_metrics(self):
        p={"manifest":{"instruments":{"BTC-USDT":{"spec":{},"candles":"/x"}},"start":"a","end":"b","settings":{},"limits":{"risk":".005","drawdown":".15"},"candidates":[[]]},"inputs_sha256":{"/x":"a"},"code_sha256":{},"result":{"initial":"100","final":"103","folds":[{"test_start":1,"test_end_exclusive":2,"selected":0,"out_of_sample":{"trades":[{"net":"4"},{"net":"-1"}],"fees":"0.2"}}]}}
        m=metrics(p)
        self.assertEqual(m["profit_factor"],"4")
        self.assertEqual(m["trade_count"],2)
        self.assertEqual(m["return_pct"],"3.00")
        p["manifest"]["limits"]["risk"]=".01"
        self.assertEqual(metrics(p)["comparison_scope"],m["comparison_scope"])
        p["inputs_sha256"]["/x"]="b"
        self.assertNotEqual(metrics(p)["comparison_scope"],m["comparison_scope"])

    def test_comparison_scope_distinguishes_actual_validation_periods(self):
        p={"manifest":{"instruments":{"BTC-USDT":{"spec":{},"candles":"/x"}},"start":"a","end":"b","holdout_start":"c","settings":{},"limits":{"risk":".005","drawdown":".15"},"candidates":[[]]},"inputs_sha256":{"/x":"a"},"code_sha256":{},"result":{"initial":"100","final":"103","folds":[{"test_start":1,"test_end_exclusive":2,"selected":None,"out_of_sample":None},{"test_start":2,"test_end_exclusive":4,"selected":None,"out_of_sample":None}]}}
        first=metrics(p)["comparison_scope"]
        p["result"]["folds"][0]["test_end_exclusive"]=3
        with self.assertRaisesRegex(ValueError,"Invalid validation periods"):metrics(p)
        p["result"]["folds"][1]["test_start"]=3
        self.assertNotEqual(metrics(p)["comparison_scope"],first)
        p["result"]["folds"][0]["test_start"]=True
        with self.assertRaises(ValueError):metrics(p)

    def test_portfolio_daily_rejects_invalid_equity_and_timestamp_order(self):
        from portfolio_analysis import daily
        from copy import deepcopy
        curve=[[i*300000,"100"] for i in range(30*288)]
        payload={"mode":"scenario_only","result":{"initial":"100","equity":curve}}
        self.assertEqual(len(daily(payload)),30)
        for index,value in ((0,[0.0,"100"]),(1,[300000,"NaN"]),
                            (2,[600000,"Infinity"]),(len(curve)-1,[curve[-1][0],"0"]),
                            (len(curve)-1,[curve[-1][0],"-1"])):
            with self.subTest(index=index,value=value):
                bad=deepcopy(payload);bad["result"]["equity"][index]=value
                with self.assertRaises(ValueError):daily(bad)
        bad=deepcopy(payload)
        bad["result"]["equity"][:288],bad["result"]["equity"][288:576]=bad["result"]["equity"][288:576],bad["result"]["equity"][:288]
        with self.assertRaises(ValueError):daily(bad)
        for value in ("NaN","Infinity","0","-1"):
            with self.subTest(initial=value):
                bad={**payload,"result":{**payload["result"],"initial":value}}
                with self.assertRaises(ValueError):daily(bad)
