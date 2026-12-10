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
