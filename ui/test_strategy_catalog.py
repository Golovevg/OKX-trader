import unittest
from fastapi.testclient import TestClient
from backend import app
from strategy_catalog import catalog
from strategies import signals
import inspect

class CatalogTests(unittest.TestCase):
    def test_exact_kernel_ids(self):
        self.assertEqual({s["id"] for s in catalog()}, {"donchian","ema_trend","pullback","momentum"})
    def test_defaults(self):
        for s in catalog():
            for p in s["parameters"]:
                self.assertEqual(p["default"], inspect.signature(signals).parameters[p["id"]].default)
            self.assertEqual(len(s["version"]), 64)
    def test_api(self):
        client = TestClient(app)
        r = client.get("/api/strategies")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), catalog())
        self.assertEqual(client.post("/api/strategies", json={}).status_code, 405)
