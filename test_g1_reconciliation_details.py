import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from fill_ledger import FillLedger
from order_lifecycle import OrderLedger
from account_reconciliation import reconcile_account
from test_account_snapshot import Client

class ReconciliationDetails(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.f=FillLedger(self.root/"f.db","demo1")
        self.o=OrderLedger(self.root/"o.db")
        self.row=dict(billId="1",tradeId="2",ordId="3",instId="BTC-USDT",side="buy",fillSz="1",fillPx="100",fee="-.1",feeCcy="USDT",ts="1000")
    def test_duplicate_trade_identity_rollback(self):
        with self.assertRaises(ValueError):self.f.merge([self.row,{**self.row,"billId":"4"}])
        self.assertEqual(self.f.entries(),[])
    def test_observed_deltas_not_balances(self):
        self.f.merge([self.row])
        r=reconcile_account(Client(),self.o,self.f)
        self.assertEqual(r["observed_fill_deltas"],{"BTC-USDT":"1"})
        self.assertEqual(r["observed_fees_by_currency"],{"USDT":"-0.1"})
        self.assertFalse(r["reconciled"])
    def test_pending_detail_mismatch(self):
        cl=self.o.record("a",{"instId":"BTC-USDT","side":"buy","sz":"2"})["client_id"]
        self.o.prepare("a")
        row=dict(ordId="3",clOrdId=cl,instId="BTC-USDT",side="buy",sz="2",accFillSz="0",state="live",uTime="1")
        self.o.observe("a",row)
        class C(Client):
            def request(self,path,params=None):
                if path.endswith("/orders-pending"):return [{**row,"sz":"3"}]
                return super().request(path,params)
        self.assertIn("pending_order_detail_mismatch",reconcile_account(C(),self.o,self.f)["issues"])
