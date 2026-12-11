"""Exercise actual worker and frozen evaluation queue with synthetic candles.
The positive source selection is an explicitly fabricated fixture, not evidence of strategy performance.
"""
import csv
from decimal import Decimal
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from experiments import Experiment,save_experiment
from research_jobs import enqueue,run_one,jobs,job_dir
from evaluation_jobs import enqueue_evaluation
from result_analysis import comparison
from research_cli import research
from okx_data import FIELDS
from okx_reference import timestamp

class EvaluationQueueTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        env=patch.dict(os.environ,{"OKX_UI_DB":str(self.root/"db.sqlite"),"OKX_RESEARCH_INPUTS":str(self.root),"OKX_RESEARCH_RESULTS":str(self.root/"results")})
        env.start();self.addCleanup(env.stop)
        self.start=timestamp("2025-01-01");self.validation=timestamp("2025-01-03");self.holdout=timestamp("2025-01-04");self.end=timestamp("2025-01-05")
        self.candles("train.csv",self.start,self.holdout)
        self.candles("stress.csv",self.validation-200*300000,self.holdout)
        self.candles("holdout.csv",self.holdout-200*300000,self.end)
        spec={"market":"margin","group":"crypto","leverage":"1","fee":"0.001","slippage":"0.001","lot_step":"0.001","min_lots":"0.001","base_per_lot":"1"}
        (self.root/"scenario.json").write_text(json.dumps({"instruments":{"BTC-USDT":{"spec":spec,"candles":"train.csv","borrow_per_bar":"0.000001"}}}))
        (self.root/"evaluation_inputs.json").write_text(json.dumps({k:{"BTC-USDT":{"candles":k+".csv"}} for k in ("stress","holdout")}))
        plan=save_experiment(Experiment(name="synthetic evaluation",strategy="momentum",assets=["BTC"],timeframes=["5m"],markets=["MARGIN"],risks_pct=[.5],start="2025-01-01",validation_start="2025-01-03",holdout_start="2025-01-04",end_exclusive="2025-01-05"))
        self.source=enqueue(plan["id"])["id"];self.assertTrue(run_one())
        self.assertEqual(jobs()[0]["status"],"completed")
        path=job_dir()/self.source/"result.json"
        p=json.loads(path.read_text())
        # Exercise the freeze branch deterministically; the actual evaluation still runs the real kernel.
        p["result"]["final"]="101"
        p["result"]["folds"][0]["selected"]=0
        p["result"]["folds"][0]["scores"]=[{"index":0,"eligible":True}]
        self.write_fixture_result(p)
    def write_fixture_result(self,p):
        # Deliberately fabricated, resealed synthetic source for protocol tests only.
        import hashlib
        from research_jobs import db
        from contextlib import closing
        path=job_dir()/self.source/"result.json"
        raw=json.dumps(p).encode()
        path.write_bytes(raw)
        with closing(db()) as c,c:
            summary=json.loads(c.execute("SELECT summary FROM research_jobs WHERE id=?",(self.source,)).fetchone()[0])
            summary["result_sha256"]=hashlib.sha256(raw).hexdigest()
            c.execute("UPDATE research_jobs SET summary=? WHERE id=?",(json.dumps(summary),self.source))
    def candles(self,name,start,end):
        with (self.root/name).open("w",newline="") as f:
            w=csv.writer(f);w.writerow(FIELDS)
            for ts in range(start,end,300000):w.writerow([ts,100,100,100,100,1,1,100,1])
    def test_stress_holdout(self):
        for kind,scenario in (("stress","combined"),("holdout","baseline")):
            ident=enqueue_evaluation(self.source,kind,scenario)["id"]
            self.assertTrue(run_one())
            j=next(j for j in jobs() if j["id"]==ident)
            self.assertEqual(j["status"],"completed",j)
            self.assertEqual(Decimal(j["summary"]["final"]),Decimal("100"))
            self.assertEqual(j["summary"]["mode"],kind+"_scenario")
            self.assertNotIn("comparison_scope",j["summary"])
            self.assertFalse(j["summary"]["fixed_candidate_qualified"])
            self.assertEqual(j["summary"]["fixed_candidate_trade_count"],0)
        with self.assertRaises(ValueError):enqueue_evaluation(self.source,"holdout","baseline")
    def test_changed_candidate_cannot_reuse_holdout(self):
        enqueue_evaluation(self.source,"holdout","baseline")
        path=job_dir()/self.source/"result.json"
        payload=json.loads(path.read_text())
        payload["result"]["final"]="102"
        self.write_fixture_result(payload)
        with self.assertRaisesRegex(ValueError,"Overlapping holdout"):
            enqueue_evaluation(self.source,"holdout","baseline")
    def test_changed_result_rejected_before_holdout_consumption(self):
        path=job_dir()/self.source/"result.json"
        original=path.read_bytes()
        path.write_bytes(original+b" ")
        with self.assertRaisesRegex(ValueError,"integrity mismatch"):
            enqueue_evaluation(self.source,"holdout","baseline")
        path.write_bytes(original)
        self.assertEqual(enqueue_evaluation(self.source,"holdout","baseline")["status"],"queued")
    def test_wrong_endpoint_before_data(self):
        ident=enqueue_evaluation(self.source,"holdout","baseline")["id"]
        path=job_dir()/ident/"manifest.json";m=json.loads(path.read_text())
        m["end"]="2025-01-06"
        m["instruments"]["BTC-USDT"]["candles"]="/nonexistent"
        path.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError,"Invalid holdout"):research(path,job_dir()/ident/"test.json")
