"""Immutable simulator history segments; snapshots reference a committed prefix.

Only new/changed orders and appended fills are written. A segment committed
before a failed snapshot is harmless: recovery follows the referenced chain.
No history is pruned, including history referenced by the previous snapshot.
"""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from decimal import Decimal as D
from recovery import canonical, checksummed

def history_path(path):
    path=Path(path)
    name=path.name.removesuffix('.bak')
    return path.with_name(name+'.history.sqlite')

def row(obj):
    return {k:str(v) if isinstance(v,D) else v for k,v in vars(obj).items()}

def preview(sim):
    return [dict(**row(f),instrument=sim.orders[f.order_id].instrument,side=sim.orders[f.order_id].side) for f in sim.fills[-100:]]

class History:
    def __init__(self,path):
        self.path=history_path(path)
    @staticmethod
    def segment(c,digest):
        item=c.execute('SELECT payload FROM segments WHERE digest=?',(digest,)).fetchone()
        if item is None or hashlib.sha256(item[0]).hexdigest()!=digest: raise ValueError('invalid history segment')
        return item[0]
    def append(self,parent,orders,fills):
        if not orders and not fills and parent is None: return None
        if parent is not None and not self.path.is_file(): raise ValueError('missing history database')
        if not orders and not fills:
            with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
                self.segment(c,parent)
            return parent
        data=canonical(dict(parent=parent,orders=orders,fills=fills))
        digest=hashlib.sha256(data).hexdigest()
        with closing(sqlite3.connect(self.path,timeout=5)) as c,c:
            c.execute('PRAGMA synchronous=FULL')
            c.execute('CREATE TABLE IF NOT EXISTS segments (digest TEXT PRIMARY KEY, payload BLOB NOT NULL)')
            if parent is not None: self.segment(c,parent)
            c.execute('INSERT OR IGNORE INTO segments VALUES (?,?)',(digest,data))
            if self.segment(c,digest)!=data: raise ValueError('history segment conflict')
        return digest
    def load(self,head,settings):
        orders={}; fills=[]
        if head is not None:
            chain=[]; seen=set()
            with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
                c.execute('BEGIN')
                while head is not None:
                    if not isinstance(head,str) or len(head)!=64 or head in seen:
                        raise ValueError('invalid history chain')
                    seen.add(head)
                    data=json.loads(self.segment(c,head))
                    if set(data)!={'parent','orders','fills'} or not isinstance(data['orders'],list) or not isinstance(data['fills'],list): raise ValueError('invalid history payload')
                    chain.append(data); head=data['parent']
            for data in reversed(chain):
                for o in data['orders']:
                    orders[o['id']]=o
                fills.extend(data['fills'])
        return checksummed(dict(version=1,**settings,orders=list(orders.values()),fills=fills))[0].decode()
