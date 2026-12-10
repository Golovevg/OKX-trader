import os
import tempfile
import unittest
from decimal import Decimal
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import app

class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"OKX_UI_DB":self.temp.name+"/db.sqlite"})
        self.env.start()
        self.client=TestClient(app)
        self.body={"name":"Test","capital":100,"reserve_pct":20,"allocations":[{"kind":"strategy","reference":"donchian","weight":1},{"kind":"strategy","reference":"ema_trend","weight":3}]}
    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()
    def test_allocation(self):
        r=self.client.post("/api/portfolios",json=self.body)
        self.assertEqual(r.status_code,201,r.text)
        p=r.json()
        self.assertEqual([Decimal(x["capital"]) for x in p["details"]],[Decimal(20),Decimal(60)])
        self.assertEqual(Decimal(p["reserve"]),20)
        self.assertFalse(p["portfolio_risk_verified"])
        self.assertIsNone(p["metrics"])
        self.assertEqual(p["id"],self.client.post("/api/portfolios",json=self.body).json()["id"])
        self.assertEqual(len(self.client.get("/api/portfolios").json()),1)
    def test_equal(self):
        self.body["method"]="equal"
        p=self.client.post("/api/portfolios",json=self.body).json()
        self.assertEqual([Decimal(x["capital"]) for x in p["details"]],[Decimal(40),Decimal(40)])
    def test_duplicate(self):
        self.body["allocations"].append(self.body["allocations"][0])
        self.assertEqual(self.client.post("/api/portfolios",json=self.body).status_code,422)
    def test_unknown(self):
        self.body["allocations"][0]["reference"]="unknown"
        self.assertEqual(self.client.post("/api/portfolios",json=self.body).status_code,422)
    def test_limits(self):
        self.body["max_drawdown_pct"]=16
        self.assertEqual(self.client.post("/api/portfolios",json=self.body).status_code,422)
    def test_combination_snapshot(self):
        c=self.client.post("/api/combinations",json={"name":"C","mode":"AND","components":[{"strategy":"donchian","timeframe":"15m"}]}).json()
        self.body["allocations"]=[{"kind":"combination","reference":c["id"]}]
        r=self.client.post("/api/portfolios",json=self.body)
        self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(r.json()["details"][0]["snapshot"]["components"],c["components"])
