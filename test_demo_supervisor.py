import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from order_lifecycle import OrderLedger
from demo_supervisor import Supervisor
from demo_recovery import recover
from okx_ws_protocol import Session

class SupervisorTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.ledger=OrderLedger(self.root/"orders.sqlite")
        self.sup=Supervisor(self.root/"supervisor.sqlite",self.ledger)
    def test_restart_latches(self):
        self.sup.latch("operator_stop")
        s=Supervisor(self.root/"supervisor.sqlite",self.ledger)
        self.assertEqual(s.history()[0]["reason"],"startup_reconciliation_required")
        self.assertEqual(s.history()[1]["reason"],"operator_stop")
    def test_no_enable(self):
        r=self.sup.inspect({"state":"observing_unreconciled","reconciled":True},{"reconciled":True},[],policy=object())
        self.assertFalse(r["demo_enabled"]);self.assertFalse(r["live_enabled"])
        self.assertIn("execution_transport_disabled",r["reasons"])
    def test_unknown_order_restart(self):
        self.ledger.record("x",{"instId":"BTC-USDT-SWAP","side":"buy","sz":"1"})
        self.ledger.prepare("x")
        s=Supervisor(self.root/"supervisor.sqlite",OrderLedger(self.root/"orders.sqlite"))
        r=s.inspect({}, {}, [])
        self.assertIn("unresolved_orders",r["reasons"])
    def test_missing_protection(self):
        r=self.sup.inspect({}, {}, [{"coverage_observed":False}])
        self.assertIn("unverified_protection",r["reasons"])
    def test_failed_connection(self):
        class Client:
            def request(self,*a):raise OSError("offline")
        r=recover(self.sup,Client(),Session("wspap.okx.com",self.ledger))
        self.assertFalse(r["demo_enabled"])
        self.assertIn("account_not_reconciled",r["reasons"])
