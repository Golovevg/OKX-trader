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
        r = self.client.get("/api/status")
        self.assertEqual(r.status_code, 200)
        for key in ("engine", "exchange", "data"):
            self.assertEqual(r.json()[key]["state"], "unknown")

    def test_no_trade_route(self):
        self.assertEqual(self.client.post("/api/trade").status_code, 404)

if __name__ == "__main__":
    unittest.main()
