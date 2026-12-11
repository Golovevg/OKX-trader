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

    def test_invalid_persisted_metrics_cannot_rank_or_hide_valid_results(self):
        from unittest.mock import patch
        from result_analysis import comparison
        summary=dict(comparison_scope="scope",trade_count=200,halted=False,
                     return_pct="10",max_dd=".05",drawdown_limit=".15",
                     sharpe=1.5,profit_factor="2",profit_factor_state="finite")
        def job(ident,s):
            return dict(id=ident,experiment_id="e",instruments=["BTC-USDT"],
                        risk_pct=".5",status="completed",summary=s)
        cases=[("return_pct","Infinity"),("return_pct","NaN"),("max_dd","-.01"),
               ("drawdown_limit","Infinity"),("profit_factor","Infinity"),
               ("trade_count",200.5),("trade_count",True),("halted",0),
               ("sharpe",float("inf")),("sharpe",float("nan")),("sharpe","2")]
        for field,value in cases:
            with self.subTest(field=field,value=value):
                with patch("result_analysis.jobs",return_value=[job("bad",{**summary,field:value}),job("valid",summary)]), patch("result_analysis.verified_result",return_value={"mode":"scenario_only","result":{"sharpe":1.5,"halted":False,"max_dd":".05"},"manifest":{"instruments":{"BTC-USDT":{}},"limits":{"risk":".005"}}}), patch("result_analysis.metrics",return_value={k:v for k,v in summary.items() if k not in ("sharpe","halted","max_dd")}):
                    rows=comparison()["groups"][0]["rows"]
                    self.assertEqual([r["id"] for r in rows],["valid"])
                    self.assertEqual(rows[0]["rank"],1)

    def test_ranking_requires_sealed_result_and_matching_summary(self):
        import hashlib,json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from result_analysis import comparison
        p={"mode":"scenario_only","manifest":{"instruments":{"BTC-USDT":{"spec":{},"candles":"/x"}},"start":"a","end":"b","settings":{},"limits":{"risk":".005","drawdown":".15"},"candidates":[[]]},"inputs_sha256":{"/x":"a"},"code_sha256":{},"result":{"initial":"100","final":"110","sharpe":1.5,"halted":False,"max_dd":".05","folds":[{"test_start":1,"test_end_exclusive":2,"selected":0,"out_of_sample":{"trades":[{"net":"2"},{"net":"-1"}]*100,"fees":"0.2"}}]}}
        raw=json.dumps(p).encode()
        summary={**metrics(p),"sharpe":1.5,"halted":False,"max_dd":".05","result_sha256":hashlib.sha256(raw).hexdigest()}
        with TemporaryDirectory() as root:
            for ident in ("valid","tampered","unsealed","forged"):
                d=Path(root)/ident;d.mkdir()
                (d/"result.json").write_bytes(raw+b" " if ident=="tampered" else raw)
            def job(ident,s):
                return dict(id=ident,experiment_id="e",status="completed",summary=s,instruments=["WRONG"],risk_pct="99")
            rows=[job("valid",summary),job("tampered",summary),job("unsealed",{**summary,"result_sha256":None}),job("forged",{**summary,"return_pct":"999"})]
            with patch("research_jobs.job_dir",return_value=Path(root)),patch("result_analysis.jobs",return_value=rows):
                actual=comparison()["groups"][0]["rows"]
                self.assertEqual([r["id"] for r in actual],["valid"])
                self.assertEqual(actual[0]["instruments"],["BTC-USDT"])
                self.assertEqual(actual[0]["risk_pct"],"0.500")
                self.assertEqual(actual[0]["rank"],1)
