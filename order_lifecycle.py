"""Durable demo order observations. Offline state machine; no submission transport."""
from contextlib import closing
from decimal import Decimal as D
import json
import time
from intent_ledger import Ledger

TERMINAL={"filled","canceled","mmp_canceled"}
ACTIVE={"live","partially_filled"}

def number(value):
    x=D(str(value))
    if not x.is_finite() or x<0:raise ValueError("Invalid quantity")
    return x

class OrderLedger(Ledger):
    def __init__(self,path):
        super().__init__(path)
        with closing(self.connect()) as c,c:
            c.execute("CREATE TABLE IF NOT EXISTS order_state (id TEXT PRIMARY KEY, state TEXT NOT NULL, ord_id TEXT UNIQUE, filled TEXT NOT NULL, updated_ms INTEGER NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS order_events (seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL, state TEXT NOT NULL, observed REAL NOT NULL)")
    def _row(self,c,ident):
        r=c.execute("SELECT client_id,payload FROM intents WHERE id=?",(ident,)).fetchone()
        if not r:raise ValueError("Unknown intent")
        return r[0],json.loads(r[1])
    def _event(self,c,ident,state):
        c.execute("INSERT INTO order_events(id,state,observed) VALUES (?,?,?)",(ident,state,time.time()))
    def prepare(self,ident):
        """Persist uncertainty BEFORE simulated transmission; never repeat."""
        with closing(self.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            self._row(c,ident)
            if c.execute("SELECT 1 FROM order_state WHERE id=?",(ident,)).fetchone():raise ValueError("Intent already consumed")
            c.execute("INSERT INTO order_state VALUES (?,?,?,?,?)",(ident,"unknown",None,"0",0))
            self._event(c,ident,"unknown")
    def acknowledge(self,ident,ack):
        with closing(self.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            client,p=self._row(c,ident)
            row=c.execute("SELECT state,ord_id FROM order_state WHERE id=?",(ident,)).fetchone()
            if not row or row[0]!="unknown" or ack.get("client_id")!=client or ack.get("status")!="acknowledged_not_filled" or not isinstance(ack.get("order_id"),str) or not ack["order_id"]:raise ValueError("Unconfirmed acknowledgement")
            c.execute("UPDATE order_state SET state='acknowledged',ord_id=? WHERE id=?",(ack["order_id"],ident))
            self._event(c,ident,"acknowledged")
    def observe(self,ident,record):
        """Merge verified order-detail observation; reject contradictory states."""
        with closing(self.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            client,p=self._row(c,ident)
            old=c.execute("SELECT state,ord_id,filled,updated_ms FROM order_state WHERE id=?",(ident,)).fetchone()
            if not old:raise ValueError("Intent not prepared")
            state=record["state"];oid=record["ordId"]
            if state not in ACTIVE|TERMINAL or not isinstance(oid,str) or not oid or record["clOrdId"]!=client or record["instId"]!=p["instId"] or record["side"]!=p["side"]:raise ValueError("Order identity mismatch")
            if old[1] and oid!=old[1]:raise ValueError("Exchange order changed")
            size=number(record["sz"]);expected=number(p["sz"]);filled=number(record["accFillSz"])
            raw_time=record["uTime"]
            if type(raw_time) is not int and not (isinstance(raw_time,str) and raw_time.isascii() and raw_time.isdecimal()):
                raise ValueError("Invalid order timestamp")
            t=int(raw_time)
            if not 0<t<=2**63-1:raise ValueError("Invalid order timestamp")
            if size!=expected or size<=0 or filled>size or t<=0:raise ValueError("Invalid order quantity or timestamp")
            if (state=="filled" and filled!=size) or (state=="live" and filled!=0) or (state=="partially_filled" and not 0<filled<size):raise ValueError("Inconsistent fill state")
            if t<old[3]:return False
            if old[0] in TERMINAL and (state!=old[0] or filled!=number(old[2])):raise ValueError("Terminal order conflict")
            if filled<number(old[2]):raise ValueError("Fill regression")
            if t==old[3]:
                if (state,oid,filled)==(old[0],old[1],number(old[2])):return False
                raise ValueError("Conflicting same-timestamp observation")
            c.execute("UPDATE order_state SET state=?,ord_id=?,filled=?,updated_ms=? WHERE id=?",(state,oid,str(filled),t,ident))
            self._event(c,ident,state)
            return True
    def states(self):
        with closing(self.connect()) as c:
            return [dict(id=r[0],state=r[1],ord_id=r[2],filled=r[3],updated_ms=r[4]) for r in c.execute("SELECT id,state,ord_id,filled,updated_ms FROM order_state ORDER BY id")]
