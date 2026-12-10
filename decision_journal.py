"""Durable local write-ahead decision journal. Single engine writer."""
import sqlite3
import uuid
from contextlib import closing,contextmanager
from pathlib import Path

class DecisionJournal:
    def __init__(self,path):
        self.path=Path(path)
        with self.transaction() as c:
            c.execute("CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY CHECK(id=1), session TEXT NOT NULL, ack INTEGER NOT NULL)")
            c.execute("INSERT OR IGNORE INTO metadata VALUES (1,?,0)",(uuid.uuid4().hex,))
            c.execute("CREATE TABLE IF NOT EXISTS decisions (seq INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL, reason TEXT)")
            c.execute("CREATE INDEX IF NOT EXISTS decisions_unconfirmed_idx ON decisions(seq) WHERE reason IS NULL")
            self.session=c.execute("SELECT session FROM metadata WHERE id=1").fetchone()[0]
            # An interrupted submission is evidence of an attempt, not a confirmed outcome.
            c.execute("UPDATE decisions SET reason='submission_unconfirmed' WHERE reason IS NULL")
    @contextmanager
    def transaction(self,*,write=True):
        with closing(sqlite3.connect(self.path,timeout=5)) as c,c:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield c
    def begin(self,order_id):
        with self.transaction() as c:
            return c.execute("INSERT INTO decisions(order_id) VALUES (?)",(order_id,)).lastrowid
    def finish(self,seq,reason):
        if not isinstance(reason,str) or not reason: raise ValueError('invalid decision reason')
        with self.transaction() as c:
            if c.execute("UPDATE decisions SET reason=? WHERE seq=? AND reason IS NULL",(reason,seq)).rowcount!=1:
                raise ValueError('unknown or finalized decision')
    def recent(self):
        with self.transaction(write=False) as c:
            rows=c.execute("SELECT seq,order_id,reason FROM decisions ORDER BY seq DESC LIMIT 1000").fetchall()
            return list(reversed(rows))
    def acknowledged(self):
        with self.transaction(write=False) as c:
            return c.execute("SELECT ack FROM metadata WHERE id=1").fetchone()[0]
    def after(self,seq,*,limit=1000):
        if type(limit) is not int or limit<1: raise ValueError('invalid archive batch size')
        with self.transaction(write=False) as c:
            rows=c.execute("SELECT seq,order_id,reason FROM decisions WHERE seq>? ORDER BY seq LIMIT ?",(seq,limit)).fetchall()
            if any(reason is None for _,_,reason in rows): raise ValueError('unconfirmed decision requires recovery')
            return rows
    def acknowledge(self,seq):
        with self.transaction() as c:
            old=c.execute("SELECT ack FROM metadata WHERE id=1").fetchone()[0]
            if type(seq) is int and seq==old: return
            last=c.execute("SELECT COALESCE(MAX(seq),0) FROM decisions").fetchone()[0]
            if type(seq) is not int or not old<=seq<=last or c.execute("SELECT 1 FROM decisions WHERE seq<=? AND reason IS NULL LIMIT 1",(seq,)).fetchone():
                raise ValueError('invalid decision archive cursor')
            c.execute("UPDATE metadata SET ack=? WHERE id=1",(seq,))
