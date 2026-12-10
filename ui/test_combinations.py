import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import app

class CombinationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"OKX_UI_DB": self.temp.name+"/db.sqlite"})
        self.env.start()
        self.client = TestClient(app)
        self.body = {"name":"Test","mode":"AND","components":[{"strategy":"donchian","timeframe":"15m"},{"strategy":"ema_trend","timeframe":"1H"}]}
    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()
    def test_persistence_and_idempotence(self):
        a = self.client.post("/api/combinations",json=self.body)
        self.assertEqual(a.status_code,201,a.text)
        b = self.client.post("/api/combinations",json=self.body)
        self.assertEqual(a.json()["id"],b.json()["id"])
        self.assertEqual(len(self.client.get("/api/combinations").json()),1)
        self.assertFalse(a.json()["execution_supported"])
        self.assertEqual(a.json()["components"][0]["parameters"]["entry"],20)
    def test_unknown_strategy(self):
        self.body["components"][0]["strategy"]="unknown"
        self.assertEqual(self.client.post("/api/combinations",json=self.body).status_code,422)
    def test_duplicate(self):
        self.body["components"].append(self.body["components"][0])
        self.assertEqual(self.client.post("/api/combinations",json=self.body).status_code,422)
    def test_invalid_params(self):
        self.body["components"][1]["parameters"]={"fast":300,"slow":200}
        self.assertEqual(self.client.post("/api/combinations",json=self.body).status_code,422)
    def test_version_new_when_changed(self):
        a=self.client.post("/api/combinations",json=self.body).json()
        self.body["components"][0]["parameters"]={"entry":40}
        b=self.client.post("/api/combinations",json=self.body).json()
        self.assertNotEqual(a["id"],b["id"])
