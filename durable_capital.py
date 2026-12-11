"""Transactional offline capital reservations sharing the order ledger database.
One database per account; no exchange dispatch or approval of live trading.
"""
from contextlib import closing,contextmanager
from dataclasses import asdict,replace
from decimal import Decimal as D
import hashlib
import json
import sqlite3
from market_coordinator import Coordinator,CapitalPolicy
from market_adapters import Market
from risk_engine import Limits,Exposure,Decision,valid
from order_lifecycle import OrderLedger
from offline_order_plan import OrderPlan,build

def encode(o):
    return json.dumps(o,sort_keys=True,separators=(",",":"),default=str,allow_nan=False)

class DurableCapital:
    def __init__(self,path,limits):
        self.ledger=OrderLedger(path)
        # Explicit limits, never silently configure the capital policy.
        Coordinator(limits)
        self.limits=limits
        self.storage_fault=False
        with self.transaction() as c:
            c.execute("CREATE TABLE IF NOT EXISTS capital_state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), policy TEXT, limits TEXT NOT NULL, halted INTEGER NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS capital_reservations (id TEXT PRIMARY KEY, market TEXT NOT NULL, exposure TEXT NOT NULL, lots TEXT NOT NULL, state TEXT NOT NULL)")
            c.execute("CREATE INDEX IF NOT EXISTS capital_held_idx ON capital_reservations(id) WHERE state='held'")
            c.execute("INSERT OR IGNORE INTO capital_state(singleton,policy,limits,halted) VALUES (1,NULL,?,1)",(encode(asdict(limits)),))
            if c.execute("SELECT limits FROM capital_state WHERE singleton=1").fetchone()[0]!=encode(asdict(limits)):raise ValueError("Persisted risk limits differ")
            columns={r[1] for r in c.execute("PRAGMA table_info(capital_state)")}
            if "peak" not in columns:c.execute("ALTER TABLE capital_state ADD COLUMN peak TEXT")
            if "plan_token" not in columns:c.execute("ALTER TABLE capital_state ADD COLUMN plan_token TEXT")
            # Restart always latches. Existing reservations remain held.
            c.execute("UPDATE capital_state SET halted=1 WHERE singleton=1")
    @contextmanager
    def transaction(self):
        try:
            with closing(self.ledger.connect()) as c,c:
                c.execute("BEGIN IMMEDIATE")
                yield c
        except sqlite3.Error:
            self.storage_fault=True
            raise
    def configure(self,policy,*,approved=False,plan_token=None):
        if approved is not True or not isinstance(policy,CapitalPolicy):raise ValueError("Explicit offline policy approval required")
        with self.transaction() as c:
            if c.execute("SELECT 1 FROM capital_reservations WHERE state='held'").fetchone():raise ValueError("Outstanding reservations")
            c.execute("UPDATE capital_state SET policy=?,plan_token=?,halted=1 WHERE singleton=1",(encode({"weights":dict(policy.weights),"reserve":policy.reserve}),plan_token))
    def resume_offline(self,*,operator_confirmed=False,expected_plan_token=None):
        if operator_confirmed is not True:raise ValueError("Operator confirmation required")
        with self.transaction() as c:
            if c.execute("SELECT 1 FROM capital_reservations WHERE state='held'").fetchone():raise ValueError("Outstanding reservations require reconciliation")
            if any(state not in ("canceled","mmp_canceled") or not D(filled).is_finite() or D(filled)!=0 for state,filled in c.execute("SELECT state,filled FROM order_state")):raise ValueError("Order history requires reconciliation")
            if self.storage_fault:raise ValueError("Storage fault requires process restart and audit")
            policy,token=c.execute("SELECT policy,plan_token FROM capital_state").fetchone()
            if policy is None:raise ValueError("Allocation unconfigured")
            if token!=expected_plan_token and expected_plan_token is not None:raise ValueError("Plan changed")
            c.execute("UPDATE capital_state SET halted=0 WHERE singleton=1")
    def halt(self):
        with self.transaction() as c:c.execute("UPDATE capital_state SET halted=1 WHERE singleton=1")
    def observe_account(self,snapshot,now,*,expected_plan_token=None):
        """Persist risk observations even when no entry signal is present."""
        if self.storage_fault:return Decision(False,"storage_fault_latched")
        with self.transaction() as c:
            peak,token,halted=c.execute("SELECT peak,plan_token,halted FROM capital_state").fetchone()
            if token!=expected_plan_token:return Decision(False,"plan_changed")
            if not valid(snapshot.equity,snapshot.peak,snapshot.free_margin) or not snapshot.peak>=snapshot.equity>0 or snapshot.free_margin<0:
                c.execute("UPDATE capital_state SET halted=1");return Decision(False,"invalid_account")
            if not (snapshot.connected is True and snapshot.reconciled is True and snapshot.stops_confirmed is True and type(now) is int and type(snapshot.timestamp_ms) is int and 0<=now-snapshot.timestamp_ms<=self.limits.max_age_ms):
                c.execute("UPDATE capital_state SET halted=1");return Decision(False,"unsafe_or_stale_snapshot")
            high=max(snapshot.peak,D(peak) if peak is not None else snapshot.peak)
            c.execute("UPDATE capital_state SET peak=?",(str(high),))
            if snapshot.equity<=high*(1-self.limits.drawdown):
                c.execute("UPDATE capital_state SET halted=1");return Decision(False,"drawdown")
            return Decision(False,"persistent_halt" if halted else "account_observed")
    def reserve(self,intent,snapshot,now,*,expected_policy=None,expected_plan_token=None):
        if self.storage_fault:return Decision(False,"storage_fault_latched")
        with self.transaction() as c:
            policy,halted,peak,token=c.execute("SELECT policy,halted,peak,plan_token FROM capital_state").fetchone()
            if halted or policy is None:return Decision(False,"persistent_halt_or_unconfigured")
            if token!=expected_plan_token:return Decision(False,"plan_changed")
            if not valid(snapshot.equity,snapshot.peak,snapshot.free_margin) or not snapshot.peak>=snapshot.equity>0 or snapshot.free_margin<0:
                c.execute("UPDATE capital_state SET halted=1");return Decision(False,"invalid_account")
            if not (snapshot.connected is True and snapshot.reconciled is True and snapshot.stops_confirmed is True and type(now) is int and type(snapshot.timestamp_ms) is int and 0<=now-snapshot.timestamp_ms<=self.limits.max_age_ms):
                c.execute("UPDATE capital_state SET halted=1");return Decision(False,"unsafe_or_stale_snapshot")
            high=max(snapshot.peak,D(peak) if peak is not None else snapshot.peak)
            c.execute("UPDATE capital_state SET peak=?",(str(high),))
            snapshot=replace(snapshot,peak=high)
            if snapshot.equity<=high*(1-self.limits.drawdown):
                c.execute("UPDATE capital_state SET halted=1");return Decision(False,"drawdown")
            if not isinstance(intent.id,str) or not intent.id or len(intent.id)>512:return Decision(False,"invalid_intent_id")
            if expected_policy is not None and policy!=encode({"weights":dict(expected_policy.weights),"reserve":expected_policy.reserve}):return Decision(False,"policy_changed")
            co=Coordinator(self.limits)
            p=json.loads(policy);co.configure(CapitalPolicy({Market(k):D(v) for k,v in p["weights"].items()},D(p["reserve"])),approved=True)
            if c.execute("SELECT 1 FROM intents WHERE id=?",(intent.id,)).fetchone():return Decision(False,"duplicate_intent")
            # Preserve the old seen-set behavior even for a historical reservation
            # without a corresponding intent. No historical payload needs loading.
            if c.execute("SELECT 1 FROM capital_reservations WHERE id=?",(intent.id,)).fetchone():
                co.risk.seen.add(intent.id)
            for ident,market,raw in c.execute("SELECT id,market,exposure FROM capital_reservations WHERE state='held' ORDER BY id"):
                co.risk.seen.add(ident)
                e=json.loads(raw)
                co.risk.pending[ident]=Exposure(ident,e["instrument"],e["group"],D(e["risk"]),D(e["notional"]),D(e["margin"]))
                co.markets[ident]=Market(market)
            d=co.reserve(intent,snapshot,now)
            if co.risk.halted:c.execute("UPDATE capital_state SET halted=1 WHERE singleton=1")
            if not d.accepted:return d
            # Reserve and immutable offline intent in the same SQLite transaction.
            spec=intent.instrument
            payload={"instId":spec.symbol,"market":spec.market.value,"side":"buy" if intent.side==1 else "sell","sz":str(d.lots),"price":str(intent.price),"stop":str(intent.stop),"leverage":str(spec.leverage),"offline":True,"quote_ms":intent.quote_ms,"expires_ms":spec.expires_ms}
            client_id=hashlib.sha256(intent.id.encode()).hexdigest()[:32]
            try:
                payload["order_plan"]=build(OrderPlan(spec,client_id,intent.side,d.lots,intent.price,"entry"),now)
            except (ValueError,TypeError,ArithmeticError):
                return Decision(False,"invalid_order_plan")
            import time
            c.execute("INSERT INTO intents VALUES (?,?,?,?,?)",(intent.id,client_id,encode(payload),"recorded_offline",time.time()))
            c.execute("INSERT INTO capital_reservations VALUES (?,?,?,?,?)",(intent.id,spec.market.value,encode(asdict(co.risk.pending[intent.id])),str(d.lots),"held"))
            return d
    def prepare_offline(self,ident,*,now,expected_plan_token=None):
        """Atomically consume a held, validated synthetic plan; never send it."""
        with self.transaction() as c:
            halted,token=c.execute("SELECT halted,plan_token FROM capital_state").fetchone()
            if self.storage_fault or halted:raise ValueError("Capital halted")
            if token!=expected_plan_token:raise ValueError("Plan changed")
            row=c.execute("SELECT i.payload,i.client_id,r.lots,r.state FROM intents i JOIN capital_reservations r ON i.id=r.id WHERE i.id=?",(ident,)).fetchone()
            if not row or row[3]!="held":raise ValueError("Held reservation required")
            payload=json.loads(row[0]);plan=payload.get("order_plan")
            if not plan or payload.get("offline") is not True or plan.get("exchange_submission_enabled") is not False or plan["client_id"]!=row[1] or D(plan["lots"])!=D(row[2]):raise ValueError("Unverified offline plan")
            if type(now) is not int or now<0:raise ValueError("Invalid clock")
            if now<payload["quote_ms"] or now-payload["quote_ms"]>self.limits.max_age_ms:raise ValueError("Stale offline plan")
            if payload["expires_ms"] is not None and now>=payload["expires_ms"]:raise ValueError("Expired instrument")
            if c.execute("SELECT 1 FROM order_state WHERE id=?",(ident,)).fetchone():raise ValueError("Intent already consumed")
            c.execute("INSERT INTO order_state VALUES (?,?,?,?,?)",(ident,"unknown",None,"0",0))
            self.ledger._event(c,ident,"unknown")
            return plan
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
            return {"policy":json.loads(policy) if policy else None,"halted":bool(halted) or self.storage_fault,"storage_fault":self.storage_fault,"reservations":rows,"held_margin":str(sum((D(r["exposure"]["margin"]) for r in rows if r["state"]=="held"),D(0))),"trading_enabled":False}
