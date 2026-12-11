import os
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import app

class TradingConfigTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        env=patch.dict(os.environ,{"OKX_UI_DB":str(Path(t.name)/"ui.sqlite")})
        env.start();self.addCleanup(env.stop)
        self.client=TestClient(app)
    def get(self):return self.client.get("/api/trading/config").json()
    def test_empty(self):
        r=self.get()
        self.assertIsNone(r["draft"]["capital"]);self.assertFalse(r["allocation_complete"])
        self.assertTrue(all(not m["enabled"] and m["weight_pct"] is None for m in r["draft"]["markets"].values()))
    def test_persistence_and_conflict(self):
        d=self.get()["draft"];d["mode"]="live"
        r=self.client.post("/api/trading/config",json=d)
        self.assertEqual(r.status_code,200);self.assertEqual(self.get()["draft"]["revision"],1)
        self.assertFalse(r.json()["trading_enabled"]);self.assertFalse(r.json()["approved"])
        self.assertEqual(self.client.post("/api/trading/config",json=d).status_code,409)
    def test_enabled_requires_explicit_boolean(self):
        d=self.get()["draft"]
        for value in ("true",1,"false",0):
            with self.subTest(value=value):
                d["markets"]["SWAP"]["enabled"]=value
                self.assertEqual(self.client.post("/api/trading/config",json=d).status_code,422)
                self.assertEqual(self.get()["draft"]["revision"],0)
    def test_overallocation(self):
        d=self.get()["draft"];d["reserve_pct"]="60";d["markets"]["SWAP"].update(enabled=True,weight_pct="50")
        self.assertEqual(self.client.post("/api/trading/config",json=d).status_code,422)
    def test_spot_leverage(self):
        d=self.get()["draft"];d["markets"]["SPOT"].update(enabled=True,leverage="2")
        self.assertEqual(self.client.post("/api/trading/config",json=d).status_code,422)
    def test_complete_draft_not_approval(self):
        d=self.get()["draft"];d.update(mode="paper",capital="100",reserve_pct="20",risk_pct=".5",drawdown_pct="15")
        for m in d["markets"].values():m["weight_pct"]="0"
        d["markets"]["SPOT"].update(enabled=True,weight_pct="80",leverage="1")
        r=self.client.post("/api/trading/config",json=d).json()
        self.assertTrue(r["allocation_complete"]);self.assertFalse(r["approved"]);self.assertFalse(r["trading_enabled"])
    def test_no_injected_approval(self):
        d=self.get()["draft"];d["approved"]=True
        self.assertEqual(self.client.post("/api/trading/config",json=d).status_code,422)

    def test_persisted_revision_mismatch_rejected(self):
        import json
        from contextlib import closing
        from trading_config import db,load
        d=self.get()["draft"]
        self.assertEqual(self.client.post("/api/trading/config",json=d).status_code,200)
        with closing(db()) as c,c:
            payload=json.loads(c.execute("SELECT payload FROM trading_drafts WHERE revision=1").fetchone()[0])
            payload["revision"]=2
            c.execute("UPDATE trading_drafts SET payload=? WHERE revision=1",(json.dumps(payload),))
        with self.assertRaisesRegex(ValueError,"Stored draft revision mismatch"):
            load()
