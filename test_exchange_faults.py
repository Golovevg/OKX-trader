"""Cross-module synthetic fault injection. No sockets or real exchange orders."""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from threading import Barrier,Thread,Event
from concurrent.futures import ThreadPoolExecutor
from market_gateway import Gateway,ApprovedPlan
from market_adapters import Market,Instrument
from market_coordinator import CapitalPolicy
from durable_capital import DurableCapital
from risk_engine import Limits,Snapshot
from order_lifecycle import OrderLedger
from order_reconciliation import reconcile
from demo_supervisor import Supervisor
from okx_ws_protocol import Session
from okx_credentials import Credentials
from fill_ledger import FillLedger
from account_reconciliation import reconcile_account

class FaultTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.path=self.root/"capital.db"
        self.limits=Limits()
        self.cap=DurableCapital(self.path,self.limits);self.g=Gateway(self.cap)
        self.spec=Instrument(Market.SPOT,"BTC-USDT",D(".001"),D(".001"),D(".01"),D(1),D(1))
        self.plan=ApprovedPlan(CapitalPolicy({m:D(".8") if m==Market.SPOT else D(0) for m in Market},D(".2")),(self.spec,))
        self.g.configure(self.plan,approved=True);self.g.start_offline(operator_confirmed=True)
        self.snapshot=Snapshot(D(100),D(100),D(100),1000,True,True,True)
    def enter(self,id="a",snapshot=None,now=1000):
        return self.g.plan_entry(id,Market.SPOT,self.spec.symbol,1,D(100),D(90),D(".001"),D(0),1000,snapshot or self.snapshot,now)
    def prepared(self):
        self.assertTrue(self.enter().accepted);self.cap.ledger.prepare("a")
        return self.cap.ledger.entries()[0]
    def observation(self,e,filled="0",state="live",t="1001"):
        return dict(clOrdId=e["client_id"],instId=self.spec.symbol,side="buy",sz=e["payload"]["sz"],ordId="42",state=state,accFillSz=filled,uTime=t)
    def test_timeout_after_prepare_restart(self):
        self.prepared();held=self.cap.status()["held_margin"]
        class Offline:
            def request(self,*a):raise TimeoutError()
        report=reconcile(self.cap.ledger,Offline())
        self.assertIn("a",report["unresolved"]);self.assertFalse(report["reconciled"])
        restored=DurableCapital(self.path,self.limits)
        self.assertEqual(restored.status()["held_margin"],held)
        self.assertTrue(restored.status()["halted"])
        with self.assertRaises(ValueError):restored.ledger.prepare("a")
        with self.assertRaises(ValueError):restored.resume_offline(operator_confirmed=True)
    def test_stale_snapshot_rejected(self):
        self.assertFalse(self.enter(now=1000+self.limits.max_age_ms+1).accepted)
        self.assertEqual(self.cap.ledger.entries(),[])
    def test_concurrent_same_instrument(self):
        barrier=Barrier(2)
        def run(id):
            barrier.wait(timeout=5);return self.enter(id)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(run,"a");b=pool.submit(run,"b")
            self.assertEqual(sum(r.accepted for r in (a.result(timeout=10),b.result(timeout=10))),1)
        self.assertEqual(len(self.cap.ledger.entries()),1)
    def test_partial_fill_then_cancel_and_disconnect(self):
        e=self.prepared();l=self.cap.ledger
        l.observe("a",self.observation(e,".001","partially_filled"))
        l.observe("a",self.observation(e,".001","canceled","1002"))
        sup=Supervisor(self.root/"sup.db",l)
        result=sup.inspect({"state":"disconnected"},{},[])
        self.assertFalse(result["demo_enabled"])
        with self.assertRaises(ValueError):self.cap.release_cancelled("a")
        self.assertGreater(D(self.cap.status()["held_margin"]),0)
    def test_conflicting_order_update(self):
        e=self.prepared();l=self.cap.ledger
        l.observe("a",self.observation(e,".001","partially_filled"))
        with self.assertRaises(ValueError):l.observe("a",self.observation(e,"0","live","1002"))
        self.assertEqual(l.states()[0]["filled"],"0.001")
    def test_sqlite_transaction_rollback(self):
        with self.cap.transaction() as c:
            c.execute("CREATE TRIGGER reject_reserve BEFORE INSERT ON capital_reservations BEGIN SELECT RAISE(ABORT,'fault injection'); END")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):self.enter()
        self.assertEqual(self.cap.ledger.entries(),[])
        self.assertEqual(self.cap.status()["reservations"],[])
    def test_stream_lost_with_unresolved_order(self):
        self.prepared();now=[0]
        s=Session("wspap.okx.com",self.cap.ledger,lambda:now[0])
        s.login(Credentials("key","secret","pass"),1);s.receive({"event":"login","code":"0"})
        for arg in s.subscriptions()["args"]:s.receive({"event":"subscribe","arg":arg})
        now[0]=21;self.assertEqual(s.heartbeat(),"ping")
        now[0]=32;s.heartbeat();self.assertEqual(s.state,"fault")
        r=Supervisor(self.root/"sup.db",self.cap.ledger).inspect(s.status(),{},[])
        self.assertIn("unresolved_orders",r["reasons"]);self.assertFalse(r["live_enabled"])
    def test_missing_account_fields_block(self):
        class Broken:
            def request(self,path,params=None):
                if path.endswith("/config"):return [{"uid":"test"}]
                if path.endswith("/balance"):raise TimeoutError()
                return []
        r=reconcile_account(Broken(),self.cap.ledger,FillLedger(self.root/"fills.db","test"))
        self.assertFalse(r["collection_complete"]);self.assertFalse(r["reconciled"]);self.assertFalse(r["trading_enabled"])
