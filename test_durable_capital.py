import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from durable_capital import DurableCapital
from market_coordinator import CapitalPolicy
from market_adapters import Market,Instrument,Intent
from risk_engine import Limits,Snapshot

class DurableTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup)
        self.path=Path(t.name)/"capital.sqlite";self.limits=Limits()
        self.c=DurableCapital(self.path,self.limits)
        self.p=CapitalPolicy({m:D(".2") for m in Market},D(".2"))
        self.s=Snapshot(D(100),D(100),D(100),0,True,True,True)
    def start(self):
        self.c.configure(self.p,approved=True);self.c.resume_offline(operator_confirmed=True)
    def intent(self,id="a",base="BTC"):
        return Intent(id,Instrument(Market.SPOT,base+"-USDT",D(".001"),D(".001"),D(".01"),D(1),D(1)),1,D(100),D(99),D(".001"),D(0),0)
    def test_unconfigured(self):
        self.assertIsNone(self.c.status()["policy"]);self.assertFalse(self.c.reserve(self.intent(),self.s,0).accepted)
    def test_restart_holds(self):
        self.start();self.assertTrue(self.c.reserve(self.intent(),self.s,0).accepted)
        old=self.c.status()["held_margin"]
        c=DurableCapital(self.path,self.limits)
        self.assertEqual(c.status()["held_margin"],old);self.assertTrue(c.status()["halted"])
        with self.assertRaises(ValueError):c.resume_offline(operator_confirmed=True)
        self.assertFalse(c.reserve(self.intent("b","ETH"),self.s,0).accepted)
    def test_atomic_intent(self):
        self.start();self.assertTrue(self.c.reserve(self.intent(),self.s,0).accepted)
        self.assertEqual(self.c.ledger.entries()[0]["id"],"a")
        self.assertFalse(self.c.reserve(self.intent(),self.s,0).accepted)
    def cancel(self,filled):
        entry=self.c.ledger.entries()[0]
        self.c.ledger.prepare("a")
        self.c.ledger.observe("a",dict(instId="BTC-USDT",side="buy",sz=entry["payload"]["sz"],clOrdId=entry["client_id"],ordId="1",state="canceled",accFillSz=filled,uTime="1"))
    def test_zero_fill_release(self):
        self.start();self.assertTrue(self.c.reserve(self.intent(),self.s,0).accepted)
        with self.assertRaises(ValueError):self.c.release_cancelled("a")
        self.cancel("0");self.c.release_cancelled("a")
        self.assertEqual(D(self.c.status()["held_margin"]),D(0))
        self.assertFalse(self.c.reserve(self.intent(),self.s,0).accepted)
    def test_partial_retained(self):
        self.start();self.assertTrue(self.c.reserve(self.intent(),self.s,0).accepted)
        self.cancel(".001")
        with self.assertRaises(ValueError):self.c.release_cancelled("a")
        self.assertGreater(D(self.c.status()["held_margin"]),D(0))
    def test_drawdown_persists(self):
        self.start()
        self.c.reserve(self.intent(),Snapshot(D(80),D(100),D(80),0,True,True,True),0)
        self.assertTrue(self.c.status()["halted"])
    def test_changed_limits_rejected(self):
        with self.assertRaises(ValueError):DurableCapital(self.path,Limits(risk=D(".01")))

    def test_released_history_does_not_change_risk_or_load_payloads(self):
        self.start()
        expected=self.c.reserve(self.intent("baseline","BTC"),self.s,0)
        self.assertTrue(expected.accepted)
        with self.c.transaction() as conn:
            conn.execute("UPDATE capital_reservations SET state='released' WHERE id='baseline'")
            conn.executemany("INSERT INTO capital_reservations VALUES (?,?,?,?,?)",
                [(f"old-{i}","spot","not loaded","1","released") for i in range(10000)])
            plan=conn.execute("EXPLAIN QUERY PLAN SELECT id,market,exposure FROM capital_reservations WHERE state='held' ORDER BY id").fetchall()
            self.assertTrue(any("capital_held_idx" in row[3] for row in plan),plan)
        actual=self.c.reserve(self.intent("next","BTC"),self.s,0)
        self.assertEqual(actual,expected)
        self.assertEqual(self.c.reserve(self.intent("baseline"),self.s,0).reason,"duplicate_intent")
        self.assertFalse(self.c.reserve(self.intent("old-123","ETH"),self.s,0).accepted)

    def test_held_reservations_still_constrain_new_entry(self):
        self.start()
        self.assertTrue(self.c.reserve(self.intent("a"),self.s,0).accepted)
        with self.c.transaction() as conn:
            conn.executemany("INSERT INTO capital_reservations VALUES (?,?,?,?,?)",
                [(f"old-{i}","spot","{}","1","released") for i in range(1000)])
        self.assertEqual(self.c.reserve(self.intent("b"),self.s,0).reason,"instrument_already_exposed")
