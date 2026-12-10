"""Persistent fail-closed demo supervisor. Offline diagnostics only."""
import sqlite3
import time
from contextlib import closing
from threading import RLock
from order_lifecycle import TERMINAL

class Supervisor:
    def __init__(self,path,ledger):
        self.path=path;self.ledger=ledger;self.lock=RLock()
        with closing(self.connect()) as c,c:
            c.execute("CREATE TABLE IF NOT EXISTS supervisor_events (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL)")
        self.latch("startup_reconciliation_required")
    def connect(self):
        c=sqlite3.connect(self.path,timeout=5);c.execute("PRAGMA synchronous=FULL");return c
    def latch(self,reason):
        with self.lock,closing(self.connect()) as c,c:
            c.execute("INSERT INTO supervisor_events(ts,state,reason) VALUES (?,'blocked',?)",(time.time(),reason))
    def inspect(self,stream,report,protections,policy=None):
        with self.lock:
            reasons=[]
            if policy is None:reasons.append("allocation_unconfigured")
            if stream.get("state")!="observing_unreconciled":reasons.append("private_stream_not_observing")
            if stream.get("reconciled") is not True:reasons.append("stream_not_reconciled")
            if report.get("reconciled") is not True:reasons.append("account_not_reconciled")
            if report.get("issues"):reasons.append("reconciliation_issues")
            if any(s["state"] not in TERMINAL for s in self.ledger.states()):reasons.append("unresolved_orders")
            if not protections or any(p.get("coverage_observed") is not True for p in protections):reasons.append("unverified_protection")
            account=report.get("account",{})
            count=account.get("position_count")
            if count is None:reasons.append("position_inventory_unconfirmed")
            elif count>0 and len(protections)!=count:reasons.append("protection_inventory_mismatch")
            # No socket/dispatch or complete account reconciliation exists yet.
            reasons.append("execution_transport_disabled")
            self.latch(";".join(reasons))
            return {"state":"blocked","reasons":reasons,"demo_enabled":False,"live_enabled":False}
    def history(self,limit=100):
        with closing(self.connect()) as c:
            return [dict(ts=r[0],state=r[1],reason=r[2]) for r in c.execute("SELECT ts,state,reason FROM supervisor_events ORDER BY seq DESC LIMIT ?",(min(100,max(1,int(limit))),))]
