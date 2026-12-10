import unittest
from unittest.mock import patch,Mock
from demo_transport import Credentials as Legacy,DemoReader,sign
from okx_credentials import Credentials
from okx_rest_core import signature,ReadClient
import os

class RestUnification(unittest.TestCase):
    def test_one_credentials_and_signature(self):
        self.assertIs(Legacy,Credentials);self.assertIs(sign,signature)
    def test_legacy_env(self):
        with patch.dict(os.environ,{"OKX_DEMO_KEY":"a","OKX_DEMO_SECRET":"b","OKX_DEMO_PASSPHRASE":"c"},clear=True):
            self.assertEqual(Credentials.from_env(),Credentials("a","b","c"))
    def test_conflict(self):
        with patch.dict(os.environ,{"OKX_DEMO_KEY":"a","OKX_DEMO_API_KEY":"different"},clear=True):
            with self.assertRaises(ValueError):Credentials.from_env()
    def test_legacy_allowlist(self):
        op=Mock();r=DemoReader("global",Credentials("a","b","c"),opener=op)
        self.assertIsInstance(r.core,ReadClient)
        with self.assertRaises(ValueError):r.get("/api/v5/trade/order")
        op.open.assert_not_called()
