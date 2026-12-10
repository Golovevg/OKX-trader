"""Durable offline intent identity and immutable payload. No sending or fill inference."""
import hashlib
import json
import sqlite3
import time
from contextlib import closing

class Ledger:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as c,c:
            c.execute("CREATE TABLE IF NOT EXISTS intents (id TEXT PRIMARY KEY, client_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL)")
    def connect(self):
        c=sqlite3.connect(self.path,timeout=5)
        c.execute("PRAGMA synchronous=FULL")
        return c
    def record(self,ident,payload):
        if not isinstance(ident,str) or not ident or len(ident)>512:raise ValueError("Invalid intent ID")
        encoded=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False)
        client_id=hashlib.sha256(ident.encode()).hexdigest()[:32]
        with closing(self.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT client_id,payload,status FROM intents WHERE id=?",(ident,)).fetchone()
            if row:
                if row[1]!=encoded:raise ValueError("Intent ID already used for different payload")
                return {"client_id":row[0],"status":row[2],"created":False}
            c.execute("INSERT INTO intents VALUES (?,?,?,?,?)",(ident,client_id,encoded,"recorded_offline",time.time()))
            return {"client_id":client_id,"status":"recorded_offline","created":True}
    def entries(self):
        with closing(self.connect()) as c:
            return [{"id":r[0],"client_id":r[1],"payload":json.loads(r[2]),"status":r[3]} for r in c.execute("SELECT id,client_id,payload,status FROM intents ORDER BY created,id")]
