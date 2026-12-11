"""Actual offline calculation, through HTTP submission and worker; synthetic inputs only."""
import csv
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import app
from research_jobs import run_one
from okx_data import FIELDS

class ResearchE2E(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        env=patch.dict(os.environ,{"OKX_UI_DB":str(self.root/"db.sqlite"),"OKX_RESEARCH_INPUTS":str(self.root),"OKX_RESEARCH_RESULTS":str(self.root/"results")})
        env.start()
        self.addCleanup(env.stop)
        self.client=TestClient(app)
        self.start=int(datetime(2025,1,1,tzinfo=timezone.utc).timestamp()*1000)
        self.end=self.start+3*86400000
        spec={"market":"margin","group":"crypto","leverage":"1","fee":"0.001","slippage":"0.001","lot_step":"0.001","min_lots":"0.001","base_per_lot":"1"}
        (self.root/"scenario.json").write_text(json.dumps({"instruments":{"BTC-USDT":{"spec":spec,"candles":"candles.csv","borrow_per_bar":"0.000001"}}}))
    def candles(self,extra=0,missing=False):
        with (self.root/"candles.csv").open("w",newline="") as f:
            w=csv.writer(f);w.writerow(FIELDS)
            for i in range(864+extra):
                if missing and i==100:continue
                w.writerow([self.start+i*300000,"100","100","100","100","1","1","100","1"])
    def submit(self,**changes):
        p=self.client.post("/api/experiments",json={**{"name":"Synthetic flat E2E","strategy":"momentum","assets":["BTC"],"timeframes":["5m"],"markets":["MARGIN"],"risks_pct":[0.5],"start":"2025-01-01","validation_start":"2025-01-03","holdout_start":"2025-01-04","end_exclusive":"2025-01-05"},**changes})
        self.assertEqual(p.status_code,201,p.text)
        r=self.client.post("/api/experiments/"+p.json()["id"]+"/run")
        self.assertEqual(r.status_code,202,r.text)
        return r.json()["id"]
    def test_complete_real_engine(self):
        self.candles()
        ident=self.submit()
        self.assertTrue(run_one())
        job=self.client.get("/api/jobs").json()[0]
        self.assertEqual(job["status"],"completed",job)
        s=job["summary"]
        self.assertEqual(Decimal(s["final"]),Decimal("100"))
        self.assertEqual(Decimal(s["max_dd"]),Decimal("0"))
        self.assertEqual(s["folds"],1)
        self.assertEqual(s["selected_folds"],0)
        self.assertEqual(len(s["equity"]),288)
        self.assertTrue(all(t<self.end for t,v in s["equity"]))
        payload=json.loads((self.root/"results"/ident/"result.json").read_text())
        self.assertEqual(payload["mode"],"scenario_only")
        self.assertEqual(len(payload["inputs_sha256"]),2)
        import hashlib
        self.assertEqual(s["result_sha256"],hashlib.sha256((self.root/"results"/ident/"result.json").read_bytes()).hexdigest())
    def test_missing_candle_fails(self):
        self.candles(missing=True)
        self.submit()
        self.assertTrue(run_one())
        job=self.client.get("/api/jobs").json()[0]
        self.assertEqual(job["status"],"failed")
        self.assertIsNone(job["summary"])
    def test_holdout_rejected(self):
        self.candles(extra=1)
        self.submit()
        self.assertTrue(run_one())
        self.assertEqual(self.client.get("/api/jobs").json()[0]["status"],"failed")

    def test_combination_modes(self):
        self.candles()
        for mode in ("AND","OR","weighted"):
            c=self.client.post("/api/combinations",json={"name":mode,"mode":mode,"components":[{"strategy":"momentum","timeframe":"5m"},{"strategy":"donchian","timeframe":"5m"}]})
            self.assertEqual(c.status_code,201,c.text)
            ident=self.submit(strategy="combination",combination_id=c.json()["id"])
            self.assertTrue(run_one())
            j=next(x for x in self.client.get("/api/jobs").json() if x["id"]==ident)
            self.assertEqual(j["status"],"completed",j)
            self.assertEqual(Decimal(j["summary"]["final"]),Decimal("100"))
    def test_batch_runs(self):
        self.candles()
        self.submit(risks_pct=[0.25,0.5,1,1.5,2])
        for _ in range(5):self.assertTrue(run_one())
        self.assertFalse(run_one())
        js=self.client.get("/api/jobs").json()
        self.assertEqual(len(js),5)
        self.assertTrue(all(j["status"]=="completed" for j in js),js)
        self.assertEqual({Decimal(j["summary"]["risk_pct"]) for j in js},{Decimal(str(x)) for x in (.25,.5,1,1.5,2)})
    def test_grid_runs(self):
        self.candles()
        self.submit(parameter_grid={"momentum":{"lookback":{"start":10,"end":20,"step":5}}})
        self.assertTrue(run_one())
        j=self.client.get("/api/jobs").json()[0]
        self.assertEqual(j["status"],"completed",j)
        self.assertEqual(j["summary"]["candidate_count"],3)
