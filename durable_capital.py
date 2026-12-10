"""Transactional offline capital reservations sharing the order ledger database.
One database per account; no exchange dispatch or approval of live trading.
"""
from contextlib import closing,contextmanager
from dataclasses import asdict
from decimal import Decimal as D
import hashlib
import json
import sqlite3
from market_coordinator import Coordinator,CapitalPolicy
from market_adapters import Market
from risk_engine import Limits,Exposure,Decision
from order_lifecycle import OrderLedger

def encode(o):
    return json.dumps(o,sort_keys=True,separators=(",",":"),default=str,allow_nan=False)

class DurableCapital:
    def __init__(self,path,limits):
        self.ledger=OrderLedger(path)
        # Explicit limits, never silently configure the capital policy.
        Coordinator(limits)
        self.limits=limits
        with self.transaction() as c:
            c.execute("CREATE TABLE IF NOT EXISTS capital_state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), policy TEXT, limits TEXT NOT NULL, halted INTEGER NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS capital_reservations (id TEXT PRIMARY KEY, market TEXT NOT NULL, exposure TEXT NOT NULL, lots TEXT NOT NULL, state TEXT NOT NULL)")
            c.execute("INSERT OR IGNORE INTO capital_state VALUES (1,NULL,?,1)",(encode(asdict(limits)),))
            if c.execute("SELECT limits FROM capital_state WHERE singleton=1").fetchone()[0]!=encode(asdict(limits)):raise ValueError("Persisted risk limits differ")
            # Restart always latches. Existing reservations remain held.
            c.execute("UPDATE capital_state SET halted=1 WHERE singleton=1")
    @contextmanager
    def transaction(self):
        with closing(self.ledger.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            yield c
    def configure(self,policy,*,approved=False):
        if approved is not True or not isinstance(policy,CapitalPolicy):raise ValueError("Explicit offline policy approval required")
        with self.transaction() as c:
            if c.execute("SELECT 1 FROM capital_reservations WHERE state='held'").fetchone():raise ValueError("Outstanding reservations")
            c.execute("UPDATE capital_state SET policy=?,halted=1 WHERE singleton=1",(encode({"weights":dict(policy.weights),"reserve":policy.reserve}),))
    def resume_offline(self,*,operator_confirmed=False):
        if operator_confirmed is not True:raise ValueError("Operator confirmation required")
        with self.transaction() as c:
            if c.execute("SELECT 1 FROM capital_reservations WHERE state='held'").fetchone():raise ValueError("Outstanding reservations require reconciliation")
            if c.execute("SELECT 1 FROM order_state WHERE state NOT IN ('canceled','mmp_canceled') OR CAST(filled AS REAL) != 0").fetchone():raise ValueError("Order history requires reconciliation")
            if c.execute("SELECT policy FROM capital_state").fetchone()[0] is None:raise ValueError("Allocation unconfigured")
            c.execute("UPDATE capital_state SET halted=0 WHERE singleton=1")
    def halt(self):
        with self.transaction() as c:c.execute("UPDATE capital_state SET halted=1 WHERE singleton=1")
    def reserve(self,intent,snapshot,now,*,expected_policy=None):
        with self.transaction() as c:
            policy,halted=c.execute("SELECT policy,halted FROM capital_state").fetchone()
            if halted or policy is None:return Decision(False,"persistent_halt_or_unconfigured")
            if expected_policy is not None and policy!=encode({"weights":dict(expected_policy.weights),"reserve":expected_policy.reserve}):return Decision(False,"policy_changed")
            co=Coordinator(self.limits)
            p=json.loads(policy);co.configure(CapitalPolicy({Market(k):D(v) for k,v in p["weights"].items()},D(p["reserve"])),approved=True)
            for ident,market,raw,lots,state in c.execute("SELECT id,market,exposure,lots,state FROM capital_reservations"):
                co.risk.seen.add(ident)
                if state=="held":
                    e=json.loads(raw)
                    co.risk.pending[ident]=Exposure(ident,e["instrument"],e["group"],D(e["risk"]),D(e["notional"]),D(e["margin"]))
                    co.markets[ident]=Market(market)
            if c.execute("SELECT 1 FROM intents WHERE id=?",(intent.id,)).fetchone():return Decision(False,"duplicate_intent")
            d=co.reserve(intent,snapshot,now)
            if co.risk.halted:c.execute("UPDATE capital_state SET halted=1 WHERE singleton=1")
            if not d.accepted:return d
            # Reserve and immutable offline intent in the same SQLite transaction.
            spec=intent.instrument
            payload={"instId":spec.symbol,"market":spec.market.value,"side":"buy" if intent.side==1 else "sell","sz":str(d.lots),"price":str(intent.price),"stop":str(intent.stop),"leverage":str(spec.leverage),"offline":True}
            client_id=hashlib.sha256(intent.id.encode()).hexdigest()[:32]
            import time
            c.execute("INSERT INTO intents VALUES (?,?,?,?,?)",(intent.id,client_id,encode(payload),"recorded_offline",time.time()))
            c.execute("INSERT INTO capital_reservations VALUES (?,?,?,?,?)",(intent.id,spec.market.value,encode(asdict(co.risk.pending[intent.id])),str(d.lots),"held"))
            return d
    def release_cancelled(self,ident):
        """Only observed zero-fill terminal cancellation releases capital.
        Partial/full fills require position and cash reconciliation, not implemented.
        """
        with self.transaction() as c:
            row=c.execute("SELECT state,filled FROM order_state WHERE id=?",(ident,)).fetchone()
            if not row or row[0] not in ("canceled","mmp_canceled") or D(row[1])!=0:raise ValueError("Cancellation not verified or partially filled")
            if c.execute("UPDATE capital_reservations SET state='released' WHERE id=? AND state='held'",(ident,)).rowcount!=1:raise ValueError("Reservation not held")
    def status(self):
        with self.transaction() as c:
            policy,halted=c.execute("SELECT policy,halted FROM capital_state").fetchone()
            rows=[dict(id=r[0],market=r[1],exposure=json.loads(r[2]),lots=r[3],state=r[4]) for r in c.execute("SELECT * FROM capital_reservations ORDER BY id")]
            return {"policy":json.loads(policy) if policy else None,"halted":bool(halted),"reservations":rows,"held_margin":str(sum((D(r["exposure"]["margin"]) for r in rows if r["state"]=="held"),D(0))),"trading_enabled":False}
