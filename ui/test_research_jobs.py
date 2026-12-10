import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from experiments import Experiment,save_experiment
from research_jobs import enqueue,jobs,claim,finish,manifest_for

class ResearchJobsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        env=patch.dict(os.environ,{"OKX_UI_DB":str(self.root/"db.sqlite"),"OKX_RESEARCH_INPUTS":str(self.root),"OKX_RESEARCH_RESULTS":str(self.root/"results")})
        env.start();self.addCleanup(env.stop)
        self.plan=save_experiment(Experiment(name="scenario",strategy="momentum",assets=["BTC"],timeframes=["5m"],markets=["SPOT"],risks_pct=[0.5]))
        self.config={"instruments":{"BTC-USDT":{"spec":{"market":"margin","group":"crypto","leverage":"1","fee":"0.001","slippage":"0.001","lot_step":"0.001","min_lots":"0.001","base_per_lot":"1"},"candles":"candles.csv","borrow_per_bar":"0.000001"}}}
    def prepare(self):
        (self.root/"candles.csv").touch()
        (self.root/"scenario.json").write_text(json.dumps(self.config))
    def test_missing_inputs(self):
        with self.assertRaises(ValueError):enqueue(self.plan["id"])
    def test_queue(self):
        self.prepare()
        j=enqueue(self.plan["id"])
        self.assertEqual(claim(),j["id"])
        self.assertIsNone(claim())
        finish(j["id"],"failed","test")
        self.assertEqual(jobs()[0]["status"],"failed")
    def test_holdout(self):
        self.prepare()
        m=manifest_for(self.plan)
        self.assertEqual(m["end"],self.plan["holdout_start"])
        self.assertEqual(m["settings"]["train"]+m["settings"]["warmup"],266*288)
    def test_path_escape(self):
        self.prepare()
        self.config["instruments"]["BTC-USDT"]["candles"]="/etc/passwd"
        (self.root/"scenario.json").write_text(json.dumps(self.config))
        with self.assertRaises(ValueError):enqueue(self.plan["id"])
    def test_multi_risk_rejected(self):
        self.prepare()
        with self.assertRaises(ValueError):manifest_for({**self.plan,"risks_pct":[0.5,1]})

    def test_batch(self):
        self.prepare()
        p=save_experiment(Experiment(name="batch",strategy="momentum",assets=["BTC"],timeframes=["5m"],markets=["SPOT"],risks_pct=[0.25,0.5,1,1.5,2]))
        j=enqueue(p["id"])
        self.assertEqual(len(j["job_ids"]),5)
        risks={json.loads((self.root/"results"/i/"manifest.json").read_text())["limits"]["risk"] for i in j["job_ids"]}
        self.assertEqual({float(v) for v in risks},{.0025,.005,.01,.015,.02})
