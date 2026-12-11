"""Bounded-page SQLite working cache. Not a recovery authority.

The durable checkpoint/history remain the sole source of recovery. The
private temporary database is recreated per runtime, never trusted on restart.
A cache write failure propagates through the existing fail-closed paths.
"""
import json
import sqlite3
from collections.abc import MutableMapping, MutableSet, Sequence
from contextlib import closing
from decimal import Decimal as D
from threading import RLock
from execution_sim import Order, Fill
from recovery import record_row

class WorkingCache:
    def __init__(self):
        # Empty filename requests a private temporary SQLite database.
        self.db=sqlite3.connect('',isolation_level=None,check_same_thread=False)
        self.lock=RLock()
        self.db.execute('PRAGMA temp_store=FILE')
        self.db.execute('PRAGMA cache_size=-2048')
        self.db.execute('PRAGMA mmap_size=0')
        self.db.execute('PRAGMA journal_mode=OFF')
        self.db.execute('PRAGMA synchronous=OFF')
    def execute(self,sql,args=()):
        with self.lock:
            with closing(self.db.execute(sql,args)): pass
    def one(self,sql,args=()):
        with self.lock:
            with closing(self.db.execute(sql,args)) as c: return c.fetchone()
    def rows(self,sql,args=()):
        with self.lock:
            with closing(self.db.execute(sql,args)) as c:
                yield from c
    def __del__(self):
        try: self.db.close()
        except (AttributeError,sqlite3.Error): pass

def order_from(data):
    return Order(**{**data,'quantity':D(data['quantity']),'filled':D(data['filled']),
                     'limit':None if data['limit'] is None else D(data['limit'])})

def fill_from(data):
    return Fill(**{**data,**{k:D(data[k]) for k in ('quantity','price','fee')}})

class DiskMap(MutableMapping):
    def __init__(self,cache,name,encode=lambda v:v,decode=lambda v:v):
        if not name.isidentifier(): raise ValueError('invalid cache namespace')
        self.cache=cache; self.name=name; self.encode=encode; self.decode=decode
        cache.execute(f'CREATE TABLE {name}(key TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        self.count=0
    @staticmethod
    def key(k): return json.dumps(k,separators=(',',':'),allow_nan=False)
    def __getitem__(self,k):
        row=self.cache.one(f'SELECT payload FROM {self.name} WHERE key=?',(self.key(k),))
        if row is None: raise KeyError(k)
        return self.decode(json.loads(row[0]))
    def __contains__(self,k):
        return self.cache.one(f'SELECT 1 FROM {self.name} WHERE key=?',(self.key(k),)) is not None
    def __setitem__(self,k,v):
        key=self.key(k); payload=json.dumps(self.encode(v),separators=(',',':'),allow_nan=False)
        with self.cache.lock:
            new=k not in self
            self.cache.execute(f'INSERT INTO {self.name} VALUES (?,?) ON CONFLICT(key) DO UPDATE SET payload=excluded.payload',(key,payload))
            if new: self.count+=1
    def __delitem__(self,k):
        with self.cache.lock:
            if k not in self: raise KeyError(k)
            self.cache.execute(f'DELETE FROM {self.name} WHERE key=?',(self.key(k),))
            self.count-=1
    def __iter__(self):
        for (key,) in self.cache.rows(f'SELECT key FROM {self.name} ORDER BY rowid'):
            k=json.loads(key); yield tuple(k) if isinstance(k,list) else k
    def __len__(self): return self.count
    def items(self):
        for key,payload in self.cache.rows(f'SELECT key,payload FROM {self.name} ORDER BY rowid'):
            k=json.loads(key); yield tuple(k) if isinstance(k,list) else k,self.decode(json.loads(payload))
    def values(self):
        for (payload,) in self.cache.rows(f'SELECT payload FROM {self.name} ORDER BY rowid'):
            yield self.decode(json.loads(payload))
    def __eq__(self,other):
        if not isinstance(other,MutableMapping) and not hasattr(other,'keys'): return NotImplemented
        return len(self)==len(other) and all(k in other and other[k]==v for k,v in self.items())

class DiskSet(MutableSet):
    def __init__(self,cache,name): self.map=DiskMap(cache,name)
    def __contains__(self,k): return k in self.map
    def __iter__(self): return iter(self.map)
    def __len__(self): return len(self.map)
    def add(self,k): self.map[k]=True
    def discard(self,k):
        if k in self.map: del self.map[k]

class DiskFills(Sequence):
    def __init__(self,cache):
        self.cache=cache; self.count=0
        cache.execute('CREATE TABLE fills(seq INTEGER PRIMARY KEY,payload TEXT NOT NULL)')
    def append(self,f):
        raw=json.dumps(record_row(f),separators=(',',':'),allow_nan=False)
        with self.cache.lock:
            self.cache.execute('INSERT INTO fills VALUES (?,?)',(self.count,raw))
            self.count+=1
    def __len__(self): return self.count
    def __getitem__(self,i):
        if isinstance(i,slice):
            start,stop,step=i.indices(self.count)
            if step==1:
                return [fill_from(json.loads(raw)) for (raw,) in self.cache.rows('SELECT payload FROM fills WHERE seq>=? AND seq<? ORDER BY seq',(start,stop))]
            return [self[j] for j in range(start,stop,step)]
        if i<0: i+=self.count
        if not 0<=i<self.count: raise IndexError(i)
        raw=self.cache.one('SELECT payload FROM fills WHERE seq=?',(i,))
        if raw is None: raise ValueError('working fill cache gap')
        return fill_from(json.loads(raw[0]))
    def __iter__(self):
        for (raw,) in self.cache.rows('SELECT payload FROM fills ORDER BY seq'):
            yield fill_from(json.loads(raw))
    def __eq__(self,other):
        if not isinstance(other,Sequence): return NotImplemented
        return len(self)==len(other) and all(a==b for a,b in zip(self,other))

def bind_ledger(ledger,cache,prefix='ledger'):
    seen=DiskSet(cache,prefix+'_seen')
    totals=DiskMap(cache,prefix+'_totals',str,D)
    for k in ledger.seen: seen.add(k)
    for k,v in ledger.filled_by_order.items(): totals[k]=v
    ledger.seen=seen; ledger.filled_by_order=totals

def bind_runtime(sim,ledger,risk):
    cache=WorkingCache()
    orders=DiskMap(cache,'orders',record_row,order_from)
    fills=DiskFills(cache)
    for k,v in sim.orders.items(): orders[k]=v
    for f in sim.fills: fills.append(f)
    seen=DiskSet(cache,'risk_seen')
    for k in risk.seen: seen.add(k)
    bind_ledger(ledger,cache)
    sim.orders=orders; sim.fills=fills; risk.seen=seen
    return cache
