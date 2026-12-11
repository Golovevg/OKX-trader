import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from order_lifecycle import OrderLedger
from order_reconciliation import reconcile

class OrderTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.path=Path(t.name)/"orders.sqlite";self.l=OrderLedger(self.path)
        self.client=self.l.record("a",{"instId":"BTC-USDT-SWAP","side":"buy","sz":"2"})["client_id"]
        self.l.prepare("a")
    def row(self,state="live",filled="0",t="1"):
        return dict(state=state,ordId="123",clOrdId=self.client,instId="BTC-USDT-SWAP",side="buy",sz="2",accFillSz=filled,uTime=t)
    def test_no_retry_after_restart(self):
        with self.assertRaises(ValueError):OrderLedger(self.path).prepare("a")
    def test_ack_not_fill(self):
        self.l.acknowledge("a",dict(client_id=self.client,order_id="123",status="acknowledged_not_filled"))
        self.assertEqual(self.l.states()[0]["state"],"acknowledged")
        self.assertEqual(self.l.states()[0]["filled"],"0")
    def test_partial_cancel(self):
        self.l.observe("a",self.row("partially_filled","1"))
        self.l.observe("a",self.row("canceled","1","2"))
        self.assertEqual(self.l.states()[0]["filled"],"1")
        with self.assertRaises(ValueError):self.l.observe("a",self.row("filled","2","3"))
    def test_duplicate_and_old(self):
        self.l.observe("a",self.row("partially_filled","1","2"))
        self.assertFalse(self.l.observe("a",self.row("partially_filled","1","2")))
        try:
            stale=self.l.observe("a",self.row())
        except ValueError as exc:
            self.fail("Stale observation must be ignored: "+str(exc))
        self.assertIs(stale,False)
    def test_invalid_timestamp_does_not_consume_observation(self):
        for t in (True,1.5,False,'1.5','+1',' 1','١',2**63):
            with self.subTest(timestamp=t):
                with self.assertRaises(ValueError):self.l.observe("a",self.row(t=t))
                self.assertEqual(self.l.states()[0]["updated_ms"],0)
                self.assertEqual(self.l.states()[0]["state"],"unknown")
        self.assertTrue(self.l.observe("a",self.row(t="1")))
        self.assertFalse(self.l.observe("a",self.row(t=1)))
    def test_mismatch(self):
        r=self.row();r["instId"]="ETH-USDT-SWAP"
        with self.assertRaises(ValueError):self.l.observe("a",r)
    def test_no_inference_from_missing(self):
        class Client:
            def request(self,path,params=None):return []
        result=reconcile(self.l,Client())
        self.assertFalse(result["reconciled"]);self.assertEqual(result["unresolved"],["a"])
        self.assertEqual(self.l.states()[0]["state"],"unknown")

    def test_fill_regression_rejected_without_state_change(self):
        self.assertTrue(self.l.observe("a",self.row("partially_filled","1","2")))
        before=self.l.states()
        with self.assertRaisesRegex(ValueError,"Fill regression"):
            self.l.observe("a",self.row("partially_filled","0.5","3"))
        self.assertEqual(self.l.states(),before)
        self.assertTrue(self.l.observe("a",self.row("filled","2","3")))

    def test_exchange_order_id_cannot_change(self):
        self.assertTrue(self.l.observe("a",self.row("live","0","1")))
        before=self.l.states()
        changed=self.row("partially_filled","1","2")
        changed["ordId"]="456"
        with self.assertRaisesRegex(ValueError,"Exchange order changed"):
            self.l.observe("a",changed)
        self.assertEqual(self.l.states(),before)
        self.assertTrue(self.l.observe("a",self.row("partially_filled","1","2")))

    def test_stale_observation_does_not_raise_or_mutate(self):
        self.assertTrue(self.l.observe("a",self.row("partially_filled","1","2")))
        before=self.l.states()
        try:
            result=self.l.observe("a",self.row("live","0","1"))
        except ValueError as exc:
            self.fail("Stale observation must be ignored, not rejected: "+str(exc))
        self.assertIs(result,False)
        self.assertEqual(self.l.states(),before)
        self.assertTrue(self.l.observe("a",self.row("filled","2","3")))
