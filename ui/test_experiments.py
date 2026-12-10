import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import app

class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"OKX_UI_DB":self.temp.name+"/db.sqlite"})
        self.env.start()
        self.client=TestClient(app)
        self.body={"name":"Test","strategy":"all","assets":["BTC"],"timeframes":["5m","15m"],"markets":["SWAP","SPOT"]}
    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()
    def test_persistence(self):
        a=self.client.post("/api/experiments",json=self.body)
        self.assertEqual(a.status_code,201,a.text)
        self.assertEqual(a.json()["base_variants"],80)
        self.assertFalse(a.json()["execution_supported"])
        self.assertIsNone(a.json()["result"])
        self.assertEqual(a.json()["id"],self.client.post("/api/experiments",json=self.body).json()["id"])
        self.assertEqual(len(self.client.get("/api/experiments").json()),1)
    def test_invalid_dates(self):
        self.body["holdout_start"]="2025-01-01"
        self.assertEqual(self.client.post("/api/experiments",json=self.body).status_code,422)
    def test_invalid_leverage(self):
        self.body["max_leverage"]=11
        self.assertEqual(self.client.post("/api/experiments",json=self.body).status_code,422)
    def test_duplicate_assets(self):
        self.body["assets"]=["BTC","BTC"]
        self.assertEqual(self.client.post("/api/experiments",json=self.body).status_code,422)
    def test_missing_combination(self):
        self.body.update(strategy="combination",combination_id="a"*64)
        self.assertEqual(self.client.post("/api/experiments",json=self.body).status_code,422)
    def test_combination_snapshot(self):
        c=self.client.post("/api/combinations",json={"name":"C","mode":"AND","components":[{"strategy":"donchian","timeframe":"15m"}]}).json()
        self.body.update(strategy="combination",combination_id=c["id"],timeframes=["15m"],risks_pct=[0.5])
        x=self.client.post("/api/experiments",json=self.body)
        self.assertEqual(x.status_code,201,x.text)
        self.assertEqual(x.json()["combination_snapshot"]["components"],c["components"])
        self.assertEqual(x.json()["base_variants"],2)
