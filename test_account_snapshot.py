import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from account_snapshot import collect,pages
from account_reconciliation import reconcile_account
from fill_ledger import FillLedger
from order_lifecycle import OrderLedger

class Client:
    def request(self,path,params=None):
        if path.endswith("/config"):return [{"uid":"demo1"}]
        if path.endswith("/balance"):return [{"details":[{"ccy":"USDT","liab":"0"}]}]
        return []

class AccountTests(unittest.TestCase):
    def test_collection(self):
        s=collect(Client());self.assertTrue(s["collection_complete"]);self.assertFalse(s["atomic"]);self.assertFalse(s["reconciled"])
    def test_missing_debt(self):
        class C(Client):
            def request(self,p,params=None):
                if p.endswith("/balance"):return [{"details":[{"ccy":"USDT"}]}]
                return super().request(p,params)
        s=collect(C());self.assertIsNone(s["debts"]["USDT"]);self.assertFalse(s["collection_complete"])
    def test_malformed_snapshot_shapes_fail_closed(self):
        for endpoint,bad in (("/positions",{}),("/positions",""),("/positions",[None]),
                             ("/config",[None]),("/config",[{}]),("/balance",[{"details":{}}]),
                             ("/balance",[{"details":[{"ccy":True,"liab":"0"}]}]),
                             ("/orders-pending",[None])):
            with self.subTest(endpoint=endpoint,bad=bad):
                class C(Client):
                    def request(self,p,params=None):
                        if p.endswith(endpoint):return bad
                        return super().request(p,params)
                s=collect(C())
                self.assertFalse(s["collection_complete"])
                self.assertFalse(s["trading_enabled"])
                with TemporaryDirectory() as t:
                    r=reconcile_account(C(),OrderLedger(Path(t)/"o.db"),FillLedger(Path(t)/"f.db","demo1"))
                    self.assertFalse(r["collection_complete"])
                    self.assertFalse(r["trading_enabled"])
        self.assertTrue(collect(Client())["collection_complete"])
    def test_pagination(self):
        class C:
            def request(self,p,q):
                return [{"billId":str(i)} for i in range(100)] if "after" not in q else [{"billId":"100"}]
        self.assertEqual(len(pages(C(),"x","billId")),101)
    def test_duplicate_cursor(self):
        class C:
            def request(self,p,q):return [{"billId":str(i)} for i in range(100)]
        with self.assertRaises(ValueError):pages(C(),"x","billId")
    def test_fill_idempotence(self):
        with TemporaryDirectory() as t:
            l=FillLedger(Path(t)/"f.db","demo1")
            r=dict(billId="1",tradeId="2",ordId="3",instId="BTC-USDT",side="buy",fillSz="1",fillPx="100",fee="-.1",feeCcy="USDT",ts="1000")
            self.assertEqual(l.merge([r]),1);self.assertEqual(l.merge([r]),0)
            with self.assertRaises(ValueError):l.merge([{**r,"fillSz":"2"}])
            self.assertEqual(len(l.entries()),1)
    def test_no_authorization(self):
        with TemporaryDirectory() as t:
            r=reconcile_account(Client(),OrderLedger(Path(t)/"o.db"),FillLedger(Path(t)/"f.db","demo1"))
            self.assertFalse(r["reconciled"]);self.assertFalse(r["trading_enabled"])
            self.assertIn("historical_coverage_unverified",r["issues"])
