import unittest
import tempfile
from pathlib import Path
from decimal import Decimal as D
from okx_credentials import Credentials
from okx_rest_core import signature,ReadClient
from okx_clock import Clock
from okx_instrument_read import parse
from market_adapters import Market
from intent_ledger import Ledger

class ReadTests(unittest.TestCase):
    def test_signature(self):
        self.assertEqual(signature("key","","","The quick brown fox jumps over the lazy dog"),"97yD9DBThCSxMpjmqm+xQ+9NWaFJRhdZl0edvC0aPNg=")
    def test_secret_repr(self):
        self.assertNotIn("private-secret",repr(Credentials("key","private-secret","pass")))
    def test_mutation_denied(self):
        c=ReadClient("openapi.okx.com")
        with self.assertRaises(ValueError):c.request("/api/v5/trade/cancel-order")
    def test_host_denied(self):
        with self.assertRaises(ValueError):ReadClient("evil.example")
    def test_clock(self):
        c=Clock(lambda:1000,lambda:10)
        with self.assertRaises(ValueError):c.timestamp()
        c.synchronize(lambda:[{"ts":"1000000"}])
        self.assertEqual(c.timestamp(),"1970-01-01T00:16:40.000Z")
    def test_clock_rejects_fractional_server_timestamp(self):
        c=Clock(lambda:1000,lambda:10)
        c.synchronize(lambda:[{"ts":"1000000"}])
        with self.assertRaises(ValueError):c.synchronize(lambda:[{"ts":1000000.5}])
        with self.assertRaises(ValueError):c.timestamp()
    def test_instrument(self):
        row={"instType":"SWAP","state":"live","ctType":"linear","settleCcy":"USDT","ctValCcy":"BTC","ctVal":"0.01","ctMult":"1","instId":"BTC-USDT-SWAP","lotSz":"1","minSz":"1","tickSz":"0.1"}
        self.assertEqual(parse(row,Market.SWAP,D(2),0).base_per_lot,D(".01"))
    def test_futures_expiry_must_be_exact_timestamp(self):
        row={"instType":"FUTURES","state":"live","ctType":"linear","settleCcy":"USDT","ctValCcy":"BTC","ctVal":"0.01","ctMult":"1","instId":"BTC-USDT-271231","lotSz":"1","minSz":"1","tickSz":"0.1","expTime":"1000000"}
        self.assertEqual(parse(row,Market.FUTURES,D(2),0).expires_ms,1000000)
        for value in (True,1000000.5,"1000000.5",-1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):parse({**row,"expTime":value},Market.FUTURES,D(2),0)
    def test_ledger(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"ledger.sqlite"
            a=Ledger(p).record("one",{"size":"1"})
            b=Ledger(p).record("one",{"size":"1"})
            self.assertTrue(a["created"]);self.assertFalse(b["created"])
            self.assertEqual(a["client_id"],b["client_id"])
            with self.assertRaises(ValueError):Ledger(p).record("one",{"size":"2"})
