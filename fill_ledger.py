"""Durable idempotent REST fill observations, scoped to one explicitly bound account."""
from contextlib import closing
import sqlite3
import json
from account_snapshot import decimal

class FillLedger:
    def __init__(self,path,account):
        if not isinstance(account,str) or not account:raise ValueError("Account identity required")
        self.path=path;self.account=account
        with closing(self.connect()) as c,c:
            c.execute("CREATE TABLE IF NOT EXISTS fills (account TEXT NOT NULL, bill_id TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(account,bill_id))")
    def connect(self):
        c=sqlite3.connect(self.path,timeout=5);c.execute("PRAGMA synchronous=FULL");return c
    def merge(self,rows):
        inserted=0
        with closing(self.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            for r in rows:
                keys=("billId","tradeId","ordId","instId","side","fillSz","fillPx","fee","feeCcy","ts")
                p={k:r[k] for k in keys}
                if any(not isinstance(p[k],str) or not p[k] for k in keys):raise ValueError("Missing fill field")
                if p["side"] not in ("buy","sell") or decimal(p["fillSz"])<=0 or decimal(p["fillPx"])<=0 or int(p["ts"])<=0:raise ValueError("Invalid fill")
                decimal(p["fee"])
                encoded=json.dumps(p,sort_keys=True,separators=(",",":"))
                duplicate=c.execute("SELECT payload FROM fills WHERE account=? AND json_extract(payload,'$.instId')=? AND json_extract(payload,'$.tradeId')=? AND bill_id<>?",(self.account,p["instId"],p["tradeId"],p["billId"])).fetchone()
                if duplicate:raise ValueError("Duplicate trade identity")
                old=c.execute("SELECT payload FROM fills WHERE account=? AND bill_id=?",(self.account,p["billId"])).fetchone()
                if old:
                    if old[0]!=encoded:raise ValueError("Conflicting fill")
                    continue
                c.execute("INSERT INTO fills VALUES (?,?,?)",(self.account,p["billId"],encoded));inserted+=1
        return inserted
    def entries(self):
        with closing(self.connect()) as c:
            return [json.loads(r[0]) for r in c.execute("SELECT payload FROM fills WHERE account=?",(self.account,))]
