import unittest
from fastapi.testclient import TestClient
from backend import app

class ShellTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["trading_enabled"])

    def test_unknown_not_faked(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root, patch.dict("os.environ",{"OKX_PAPER_READ_DIR":root}):
            r = self.client.get("/api/status")
        self.assertEqual(r.status_code, 200)
        for key in ("engine", "exchange", "data"):
            self.assertEqual(r.json()[key]["state"], "unknown")

    def test_engine_status_matches_paper_observation(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json,time
        with TemporaryDirectory() as root, patch.dict("os.environ",{"OKX_PAPER_READ_DIR":root}):
            path=Path(root)/"report.json"
            report={"mode":"offline_paper","timestamp":int(time.time()*1000),"halted":False,"error":None,"account":{"equity":"100"},"positions":{},"audit":[]}
            for changes,expected in [({}, "recent_report"),({"paused":True},"paused"),({"paused":"true"},"invalid"),({"halted":True},"halted"),({"error":"failure"},"error_reported"),({"timestamp":0},"stale"),({"timestamp":int(time.time()*1000)+100000},"invalid")]:
                with self.subTest(expected=expected):
                    path.write_text(json.dumps({**report,**changes}))
                    r=self.client.get("/api/status").json()
                    self.assertEqual(r["engine"]["state"],expected)
                    self.assertFalse(r["engine"]["liveness_verified"])
                    self.assertFalse(r["trading_enabled"])
                    self.assertEqual(r["exchange"]["state"],"unknown")

    def test_no_trade_route(self):
        self.assertEqual(self.client.post("/api/trade").status_code, 404)

if __name__ == "__main__":
    unittest.main()
