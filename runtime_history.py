"""Immutable simulator history segments; snapshots reference a committed prefix.

Only new/changed orders and appended fills are written. A segment committed
before a failed snapshot is harmless: recovery follows the referenced chain.
No history is pruned, including history referenced by the previous snapshot.
"""
import hashlib
import json
import sqlite3
from contextlib import closing,contextmanager
from decimal import Decimal as D
from pathlib import Path
from recovery import canonical, checksummed, record_row, decode_order, decode_fill, restore_last

def history_path(path):
    path=Path(path)
    name=path.name.removesuffix('.bak')
    return path.with_name(name+'.history.sqlite')

def fill_record(sim,f):
    return dict(**record_row(f),instrument=sim.orders[f.order_id].instrument,side=sim.orders[f.order_id].side)

def preview(sim):
    # The latest 100 fills already form a bounded window. Fetch their orders
    # once instead of a separate SQLite lookup for each order field.
    from runtime_cache import DiskMap
    if isinstance(sim.orders,DiskMap):
        with sim.orders.cache.lock:
            fills=sim.fills[-100:]
            orders=sim.orders.get_many(f.order_id for f in fills)
            return [dict(**record_row(f),instrument=orders[f.order_id].instrument,
                         side=orders[f.order_id].side) for f in fills]
    return [fill_record(sim,f) for f in sim.fills[-100:]]

class History:
    def __init__(self,path):
        self.path=history_path(path)
    @staticmethod
    def segment(c,digest):
        item=c.execute('SELECT payload FROM segments WHERE digest=?',(digest,)).fetchone()
        if item is None or hashlib.sha256(item[0]).hexdigest()!=digest: raise ValueError('invalid history segment')
        return item[0]
    def append(self,parent,orders,fills,cash=()):
        if not orders and not fills and not cash and parent is None: return None
        if parent is not None and not self.path.is_file(): raise ValueError('missing history database')
        if not orders and not fills and not cash:
            with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
                self.segment(c,parent)
            return parent
        payload=dict(parent=parent,orders=orders,fills=fills)
        if cash: payload['cash']=list(cash)
        data=canonical(payload)
        digest=hashlib.sha256(data).hexdigest()
        with closing(sqlite3.connect(self.path,timeout=5)) as c,c:
            c.execute('PRAGMA synchronous=FULL')
            c.execute('CREATE TABLE IF NOT EXISTS segments (digest TEXT PRIMARY KEY, payload BLOB NOT NULL)')
            if parent is not None: self.segment(c,parent)
            c.execute('INSERT OR IGNORE INTO segments VALUES (?,?)',(digest,data))
            if self.segment(c,digest)!=data: raise ValueError('history segment conflict')
        return digest
    @contextmanager
    def segments(self,head):
        """Keep ancestry and its cycle-detection index on disk, not in Python."""
        if head is None:
            yield lambda:iter(())
            return
        with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
            c.execute('PRAGMA temp_store=FILE')
            c.execute('PRAGMA cache_size=-2048')
            c.execute('PRAGMA temp.cache_size=-2048')
            c.execute('BEGIN')
            c.execute('CREATE TEMP TABLE ancestry (seq INTEGER PRIMARY KEY, digest TEXT UNIQUE NOT NULL)')
            while head is not None:
                if not isinstance(head,str) or len(head)!=64: raise ValueError('invalid history chain')
                try: c.execute('INSERT INTO ancestry(digest) VALUES (?)',(head,))
                except sqlite3.IntegrityError as exc: raise ValueError('invalid history chain') from exc
                data=json.loads(self.segment(c,head))
                if set(data) not in ({'parent','orders','fills'},{'parent','orders','fills','cash'}) or not isinstance(data['orders'],list) or not isinstance(data['fills'],list) or not isinstance(data.get('cash',[]),list): raise ValueError('invalid history payload')
                head=data['parent']
            def rows():
                with closing(c.execute('SELECT digest FROM ancestry ORDER BY seq DESC')) as cursor:
                    for (digest,) in cursor:
                        yield json.loads(self.segment(c,digest))
            yield rows
    @staticmethod
    def restore_cash(data,cash_events):
        total=D(0)
        for key,value in data.get('cash',[]):
            if not isinstance(key,str) or not key or key in cash_events or not isinstance(value,dict) or not D(value['amount']).is_finite(): raise ValueError('invalid cash history')
            cash_events[key]=value
            total+=D(value['amount'])
        return total
    def restore(self,head,settings,sim,ledger,cash_events):
        """Rebuild the working index in two streaming passes; verify every fill."""
        restore_last(sim,settings['last'])
        with self.segments(head) as rows:
            for data in rows():
                self.restore_cash(data,cash_events)
                for raw in data['orders']:
                    o=decode_order(raw)
                    prior=sim.orders.get(o.id)
                    if prior is not None:
                        identity=('instrument','side','quantity','submitted_ms','limit')
                        if any(getattr(prior,k)!=getattr(o,k) for k in identity) or o.filled<prior.filled or (prior.status in ('filled','cancelled') and o!=prior):
                            raise ValueError('inconsistent order history')
                    sim.orders[o.id]=o
                    if o.status in ('open','partial'): sim.active.add(o.id)
                    else: sim.active.discard(o.id)
            for data in rows():
                for raw in data['fills']:
                    f,o=decode_fill(raw,sim)
                    ledger.apply(o,f)
                    sim.fills.append(f)
        if any(ledger.filled_by_order.get(k,D(0))!=o.filled for k,o in sim.orders.items()):
            raise ValueError('fill totals mismatch')
        sim.halt()
    def load_cash(self,head):
        cash={}
        with self.segments(head) as rows:
            for data in rows(): self.restore_cash(data,cash)
        return cash
    def load(self,head,settings):
        """Explicit full export for compatibility; not used during normal startup."""
        orders={}; fills=[]
        with self.segments(head) as rows:
            for data in rows():
                for o in data['orders']: orders[o['id']]=o
                fills.extend(data['fills'])
        return checksummed(dict(version=1,**settings,orders=list(orders.values()),fills=fills))[0].decode()
