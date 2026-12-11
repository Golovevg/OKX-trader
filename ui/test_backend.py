import unittest
from fastapi.testclient import TestClient
from backend import app

class ShellTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app,base_url="http://127.0.0.1:8080",client=("127.0.0.1",50000))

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
            for changes,expected in [({}, "unverified_report"),({"paused":True},"unverified_report"),({"paused":"true"},"invalid"),({"halted":True},"halted"),({"error":"failure"},"error_reported"),({"timestamp":0},"stale"),({"timestamp":int(time.time()*1000)+100000},"invalid")]:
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
        client=TestClient(app,base_url="http://127.0.0.1:8080",client=("127.0.0.1",50000))
        with patch("backend.paper_bridge",return_value={"mode":"offline_paper","paused":True,"halted":False,"live_trading":False}) as bridge:
            self.assertEqual(client.post("/api/paper/control/pause").status_code,403)
            headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1"}
            self.assertEqual(client.post("/api/paper/control/pause",headers=headers).status_code,200)
            bridge.assert_called_once_with("pause")
            self.assertEqual(client.post("/api/paper/control/live",headers=headers).status_code,422)

    def test_control_rejects_conflicting_fetch_site(self):
        from unittest.mock import patch
        headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1"}
        with patch("backend.paper_bridge") as bridge,patch("backend.launch_paper") as launch:
            for site in ("cross-site","same-site","none"):
                for action in ("start","pause","emergency","apply","shutdown","launch"):
                    with self.subTest(site=site,action=action):
                        r=self.client.post("/api/engine/paper/control/"+action,headers={**headers,"Sec-Fetch-Site":site})
                        self.assertEqual(r.status_code,403)
            bridge.assert_not_called()
            launch.assert_not_called()

    def test_control_rejects_invalid_saved_config_before_bridge(self):
        from unittest.mock import patch
        headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1","X-Config-Revision":"1","Sec-Fetch-Site":"same-origin"}
        with patch("backend.paper_bridge") as bridge:
            for error in (ValueError("revision mismatch"),TypeError("invalid payload"),KeyError("revision"),OSError("disk")):
                with self.subTest(error=type(error).__name__),patch("backend.load_trading_config",side_effect=error):
                    r=self.client.post("/api/engine/paper/control/apply",headers=headers)
                    self.assertEqual(r.status_code,409)
                    self.assertEqual(r.json()["detail"],"Saved configuration invalid")
            bridge.assert_not_called()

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
        client=TestClient(app,base_url="http://127.0.0.1:8080",client=("127.0.0.1",50000))
        headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1"}
        with patch.dict("os.environ",{"OKX_PAPER_MANAGED":"0"}),patch("backend.subprocess.Popen") as popen:
            self.assertEqual(client.post("/api/engine/paper/control/launch",headers=headers).status_code,503)
            self.assertEqual(client.post("/api/engine/demo/control/launch",headers=headers).status_code,409)
            self.assertEqual(client.post("/api/engine/live/control/launch",headers=headers).status_code,409)
            self.assertEqual(client.post("/api/engine/paper/control/launch").status_code,403)
            popen.assert_not_called()

    def test_real_loopback_bridge_roundtrip(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from threading import Thread
        from http.server import ThreadingHTTPServer
        from unittest.mock import patch
        from paper_console import Console,handler
        with TemporaryDirectory() as root:
            path=Path(root)
            config=json.loads((Path(__file__).resolve().parents[1]/"paper_config.example.json").read_text())
            config["specifications_verified"]=True
            (path/"config.json").write_text(json.dumps(config))
            console=Console(path/"config.json",path/"state")
            console.bridge_token="x"*40
            with ThreadingHTTPServer(("127.0.0.1",0),handler(console)) as server:
                thread=Thread(target=server.serve_forever,daemon=True);thread.start()
                client=TestClient(app,base_url="http://127.0.0.1:8080",client=("127.0.0.1",50000))
                headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1"}
                endpoint="/api/engine/paper/control"
                try:
                    with patch.dict("os.environ",{"OKX_PAPER_BRIDGE_TOKEN":"x"*40,"OKX_PAPER_BRIDGE_PORT":str(server.server_port),"OKX_PAPER_READ_DIR":str(path/"state")}):
                        self.assertTrue(client.get(endpoint).json()["paused"])
                        observation=client.get("/api/status").json()["engine"]
                        self.assertTrue(observation["liveness_verified"])
                        self.assertEqual(observation["process_state"],"worker_stopped")
                        self.assertFalse(client.post(endpoint+"/start",headers=headers).json()["paused"])
                        self.assertTrue(client.post(endpoint+"/pause",headers=headers).json()["paused"])
                        self.assertTrue(client.post(endpoint+"/emergency",headers=headers).json()["halted"])
                        self.assertEqual(client.post(endpoint+"/start",headers=headers).status_code,409)
                        self.assertTrue(console.runtime.risk.halted)
                        self.assertFalse(client.get("/api/engine/demo/control").json()["available"])
                    with patch.dict("os.environ",{"OKX_PAPER_BRIDGE_TOKEN":"y"*40,"OKX_PAPER_BRIDGE_PORT":str(server.server_port)}):
                        self.assertFalse(client.get(endpoint).json()["available"])
                finally:
                    server.shutdown();thread.join()
            with patch.dict("os.environ",{"OKX_PAPER_BRIDGE_TOKEN":"x"*40,"OKX_PAPER_BRIDGE_PORT":str(server.server_port)}):
                self.assertFalse(client.get(endpoint).json()["available"])
                self.assertEqual(client.post(endpoint+"/pause",headers=headers).status_code,503)

    def test_demo_observation_is_opt_in_and_local(self):
        from unittest.mock import patch
        client=TestClient(app,base_url="http://127.0.0.1:8080",client=("127.0.0.1",50000))
        endpoint="/api/engine/demo/account"
        headers={"X-Paper-Control":"1"}
        env={"OKX_DEMO_READ_ENABLED":"1","OKX_DEMO_API_KEY":"test","OKX_DEMO_API_SECRET":"test","OKX_DEMO_API_PASSPHRASE":"test"}
        with patch.dict("os.environ",env),patch("demo_adapter.read_demo_account",return_value={"mode":"demo","read_connected":True,"execution_available":False,"live_trading":False}) as read:
            self.assertEqual(client.get(endpoint).status_code,403)
            self.assertEqual(client.get(endpoint,headers={**headers,"Sec-Fetch-Site":"cross-site"}).status_code,403)
            r=client.get(endpoint,headers=headers)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.headers["cache-control"],"no-store")
            self.assertFalse(r.json()["execution_available"])
            read.assert_called_once()
        with patch.dict("os.environ",{"OKX_DEMO_READ_ENABLED":"0"}):
            self.assertEqual(client.get(endpoint,headers=headers).status_code,503)

    def test_stale_revision_rejected_before_bridge(self):
        from unittest.mock import patch
        client=TestClient(app,base_url="http://127.0.0.1:8080",client=("127.0.0.1",50000))
        headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1","X-Config-Revision":"1"}
        with patch("backend.load_trading_config",return_value={"allocation_complete":True,"draft":{"mode":"paper","revision":2}}),patch("backend.paper_bridge") as bridge:
            self.assertEqual(client.post("/api/engine/paper/control/apply",headers=headers).status_code,409)
            bridge.assert_not_called()

    def test_no_trade_route(self):
        self.assertEqual(self.client.post("/api/trade").status_code, 404)

    def test_remote_peer_cannot_spoof_local_headers(self):
        from unittest.mock import patch
        remote=TestClient(app,base_url="http://127.0.0.1:8080",client=("192.0.2.10",50000))
        headers={"Origin":"http://127.0.0.1:8080","X-Paper-Control":"1","X-Forwarded-For":"127.0.0.1"}
        with patch("backend.paper_bridge") as bridge,patch("backend.launch_paper") as launch,patch("demo_adapter.read_demo_account") as read:
            for action in ("start","pause","emergency","apply","shutdown","launch"):
                self.assertEqual(remote.post("/api/engine/paper/control/"+action,headers=headers).status_code,403)
            self.assertEqual(remote.get("/api/engine/paper/control",headers=headers).status_code,403)
            self.assertEqual(remote.get("/api/paper/control",headers=headers).status_code,403)
            self.assertEqual(remote.get("/api/engine/demo/account",headers=headers).status_code,403)
            bridge.assert_not_called(); launch.assert_not_called(); read.assert_not_called()

    def test_read_bridge_rejects_untrusted_host_and_cross_site(self):
        from unittest.mock import patch
        with patch.dict("os.environ",{"OKX_PAPER_BRIDGE_TOKEN":"x"*40}),patch("backend.paper_bridge") as bridge:
            for headers in ({"Host":"untrusted.example"},{"Sec-Fetch-Site":"cross-site"}):
                for endpoint in ("/api/paper/control","/api/engine/paper/control"):
                    self.assertEqual(self.client.get(endpoint,headers=headers).status_code,403)
                self.assertEqual(self.client.get("/api/status",headers=headers).json()["engine"]["process_state"],"local_only")
            bridge.assert_not_called()
    def test_monitor_bridge_local_read_only_and_invalid_response(self):
        from unittest.mock import patch
        from fastapi import HTTPException
        bridge=dict(mode='offline_paper',live_trading=False,paused=True,halted=False,worker_alive=True,shutdown_requested=False,error_present=False,cycle_in_progress=False,cycle_elapsed_ms=None,last_cycle_age_ms=100,last_cycle_duration_ms=20,interval_ms=5000)
        with patch.dict("os.environ",{"OKX_PAPER_BRIDGE_TOKEN":"x"*40}),patch("backend.paper_bridge",return_value=bridge) as call:
            for endpoint in ("/api/status","/api/monitor"):
                body=self.client.get(endpoint).json()
                o=body.get("engine_observation",body["engine"])
                self.assertEqual(o["process_state"],"responding")
                self.assertTrue(o["liveness_verified"])
            self.assertEqual(call.call_count,2)
            remote=TestClient(app,client=("192.0.2.10",50000))
            o=remote.get("/api/status",headers={"X-Forwarded-For":"127.0.0.1"}).json()["engine"]
            self.assertEqual(o["process_state"],"local_only")
            self.assertEqual(call.call_count,2)
            call.side_effect=HTTPException(503,"unavailable")
            o=self.client.get("/api/status").json()["engine"]
            self.assertEqual(o["process_state"],"bridge_unconfirmed")
            self.assertFalse(o["liveness_verified"])

    def test_control_origin_independent_of_other_valid_headers(self):
        from unittest.mock import patch
        headers={'X-Paper-Control':'1','Sec-Fetch-Site':'same-origin'}
        with patch('backend.paper_bridge') as bridge,patch('backend.launch_paper') as launch:
            bridge.return_value={'mode':'offline_paper','paused':True,'halted':False,'live_trading':False}
            launch.return_value={'mode':'offline_paper'}
            for origin in (None,'null','http://127.0.0.1:8081','https://127.0.0.1:8080','http://localhost:8080'):
                h=dict(headers)
                if origin is not None:h['Origin']=origin
                for action in ('start','pause','emergency','launch'):
                    with self.subTest(origin=origin,action=action):
                        self.assertEqual(self.client.post('/api/engine/paper/control/'+action,headers=h).status_code,403)
            bridge.assert_not_called()
            launch.assert_not_called()
            self.assertEqual(self.client.post('/api/engine/paper/control/pause',headers={**headers,'Origin':'http://127.0.0.1:8080'}).status_code,200)
            bridge.assert_called_once()


if __name__ == "__main__":
    unittest.main()
