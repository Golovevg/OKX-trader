import unittest
from unittest.mock import Mock
from demo_transport import Credentials,DemoReader,sign
from demo_capabilities import account_capabilities,instrument
class DemoFoundationTests(unittest.TestCase):
    def test_signature(self):
        import hashlib,hmac,base64
        msg=b"2026-01-01T00:00:00.000ZGET/api/v5/account/config"
        expected=base64.b64encode(hmac.new(b"secret",msg,hashlib.sha256).digest()).decode()
        self.assertEqual(sign("secret","2026-01-01T00:00:00.000Z","GET","/api/v5/account/config"),expected)
    def test_no_mutations(self):
        op=Mock()
        r=DemoReader("global",Credentials("key","secret","pass"),opener=op)
        for path in ("/api/v5/trade/order","/api/v5/asset/withdrawal","https://evil.test","/api/v5/account/config"):
            with self.assertRaises(ValueError):r.get(path)
        op.open.assert_not_called()
    def test_secret_repr(self):
        self.assertNotIn("sensitive-secret",repr(Credentials("key","sensitive-secret","pass")))
    def test_modes(self):
        for level in ("1","2","3","4"):
            r=account_capabilities(dict(acctLv=level,posMode="net_mode",perm="read,trade"))
            self.assertFalse(r["execution_enabled"])
            self.assertEqual(r["margin_isolated_candidate"],level=="2")
    def test_spot_margin(self):
        for kind in ("SPOT","MARGIN"):
            r=instrument(dict(instType=kind,instId="BTC-USDT",state="live",lotSz=".001",minSz=".001",tickSz=".1",baseCcy="BTC",quoteCcy="USDT"),kind)
            self.assertEqual(r["size_unit"],"base_currency")
    def test_swap(self):
        r=instrument(dict(instType="SWAP",instId="BTC-USDT-SWAP",state="live",lotSz="1",minSz="1",tickSz=".1",ctType="linear",settleCcy="USDT",ctValCcy="BTC",ctVal=".01"),"SWAP")
        self.assertEqual(r["base_per_contract"],"0.01")
