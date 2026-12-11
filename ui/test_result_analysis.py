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
