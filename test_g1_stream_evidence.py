import unittest
from okx_ws_protocol import Session
from okx_credentials import Credentials
from account_snapshot import collect
from test_account_snapshot import Client

class Ledger:
    def entries(self):return []

class Evidence(unittest.TestCase):
    def session(self):
        s=Session("wspap.okx.com",Ledger())
        s.login(Credentials("a","b","c"),1)
        s.receive({"event":"login","code":"0"})
        for arg in s.subscriptions()["args"]:s.receive({"event":"subscribe","arg":arg})
        return s
    def test_account_position_evidence(self):
        s=self.session();cur=s.cursor()
        for channel,row in (("account",{"uTime":"1","details":[]}),("positions",{"posId":"1","pos":"2"})):
            s.receive({"arg":{"channel":channel},"data":[row]})
        e=s.evidence_since(cur)
        self.assertEqual([x[1] for x in e],["account","positions"])
        e[0][2]["uTime"]="changed"
        self.assertEqual(s.evidence_since(cur)[0][2]["uTime"],"1")
    def test_disconnect_invalidates_cursor(self):
        s=self.session();cur=s.cursor();s.disconnect()
        with self.assertRaises(ValueError):s.evidence_since(cur)
    def test_overflow(self):
        s=self.session();cur=s.cursor()
        for i in range(4097):s.receive({"arg":{"channel":"account"},"data":[{"uTime":str(i)}]})
        with self.assertRaises(ValueError):s.evidence_since(cur)
    def test_transport_failure_not_empty_snapshot(self):
        class Broken(Client):
            def request(self,path,params=None):
                if path.endswith("/positions"):raise RuntimeError("failed")
                return super().request(path,params)
        r=collect(Broken())
        self.assertFalse(r["collection_complete"]);self.assertIsNone(r["data"]["positions"])
