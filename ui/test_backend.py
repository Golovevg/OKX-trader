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

    def test_paper_control_local_only(self):
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        client=TestClient(app,base_url="http://127.0.0.1:8080")
        with patch("backend.paper_bridge",return_value={"mode":"offline_paper","paused":True,"halted":False,"live_trading":False}) as bridge:
            self.assertEqual(client.post("/api/paper/control/pause").status_code,403)
            headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1"}
            self.assertEqual(client.post("/api/paper/control/pause",headers=headers).status_code,200)
            bridge.assert_called_once_with("pause")
            self.assertEqual(client.post("/api/paper/control/live",headers=headers).status_code,422)

    def test_engine_modes_are_isolated(self):
        from unittest.mock import patch
        with patch("backend.paper_bridge") as bridge:
            for mode in ("demo","live"):
                result=self.client.get(f"/api/engine/{mode}/control")
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json()["mode"],mode)
                self.assertFalse(result.json()["available"])
                self.assertIsNone(result.json()["paused"])
                for action in ("start","pause","emergency","apply"):
                    self.assertEqual(self.client.post(f"/api/engine/{mode}/control/{action}").status_code,409)
            bridge.assert_not_called()
            bridge.return_value={"mode":"offline_paper","paused":True,"halted":False,"live_trading":False}
            self.assertTrue(self.client.get("/api/engine/paper/control").json()["available"])

    def test_managed_launch_disabled_by_default(self):
        from unittest.mock import patch
        client=TestClient(app,base_url="http://127.0.0.1:8080")
        headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1"}
        with patch.dict("os.environ",{"OKX_PAPER_MANAGED":"0"}),patch("backend.subprocess.Popen") as popen:
            self.assertEqual(client.post("/api/engine/paper/control/launch",headers=headers).status_code,503)
            self.assertEqual(client.post("/api/engine/demo/control/launch",headers=headers).status_code,409)
            self.assertEqual(client.post("/api/engine/live/control/launch",headers=headers).status_code,409)
            self.assertEqual(client.post("/api/engine/paper/control/launch").status_code,403)
            popen.assert_not_called()

    def test_no_trade_route(self):
        self.assertEqual(self.client.post("/api/trade").status_code, 404)

if __name__ == "__main__":
    unittest.main()
