"""Durable daily equity closes and a bounded recent terminal view."""
import json
import sqlite3
from contextlib import closing,contextmanager
from decimal import Decimal as D
from math import sqrt
from statistics import mean,stdev
from pathlib import Path
from recovery import atomic_write,canonical

HISTORY_RECENT=500
DAY_MS=86400000

class EquityHistory:
    def __init__(self,legacy_path):
        self.legacy=Path(legacy_path)
        self.path=self.legacy.with_suffix('.sqlite')
        self.marker=self.path.with_suffix('.migrated')
        if self.marker.exists() and not self.path.is_file(): raise ValueError('missing equity history database')
        with self.transaction() as c:
            c.execute('CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS days (day INTEGER PRIMARY KEY, ts INTEGER NOT NULL, equity TEXT NOT NULL, peak TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS recent (ts INTEGER PRIMARY KEY,equity TEXT NOT NULL,peak TEXT NOT NULL)')
            version=c.execute('SELECT version FROM metadata WHERE id=1').fetchone()
            if version is None:
                if self.marker.exists(): raise ValueError('uninitialized equity history')
                if self.legacy.exists():
                    # Old JSON is a one-time migration input, never a lifetime working buffer.
                    for row in sorted(json.loads(self.legacy.read_bytes()),key=lambda row:row[0]):
                        self.insert(c,*row)
                c.execute('INSERT INTO metadata VALUES (1,1)')
            elif version!=(1,): raise ValueError('unsupported equity history version')
            self.trim(c)
        if not self.marker.exists(): atomic_write(self.marker,b'1')
        self.publish()
    @contextmanager
    def transaction(self,write=True):
        with closing(sqlite3.connect(self.path,timeout=5)) as c,c:
            c.execute('PRAGMA cache_size=-2048')
            c.execute('PRAGMA synchronous=FULL')
            c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield c
    @staticmethod
    def insert(c,t,e,peak):
        if type(t) is not int or t<0 or not D(e).is_finite() or not D(peak).is_finite() or D(peak)<=0 or D(peak)<D(e): raise ValueError('invalid equity sample')
        c.execute('INSERT INTO days VALUES (?,?,?,?) ON CONFLICT(day) DO UPDATE SET ts=excluded.ts,equity=excluded.equity,peak=excluded.peak WHERE excluded.ts>days.ts',(t//DAY_MS,t,str(e),str(peak)))
        c.execute('INSERT OR REPLACE INTO recent VALUES (?,?,?)',(t,str(e),str(peak)))
    @staticmethod
    def trim(c):
        c.execute('DELETE FROM recent WHERE ts NOT IN (SELECT ts FROM recent ORDER BY ts DESC LIMIT ?)',(HISTORY_RECENT,))
    def append(self,t,e,peak):
        if type(t) is not int or t<0 or not D(e).is_finite() or not D(peak).is_finite() or D(peak)<=0 or D(peak)<D(e): raise ValueError('invalid equity sample')
        with self.transaction() as c:
            last=c.execute('SELECT MAX(ts) FROM recent').fetchone()[0]
            if last is not None and t<=last: return False
            self.insert(c,t,e,peak)
            self.trim(c)
        self.publish()
        return True
    def recent(self):
        with self.transaction(False) as c:
            return [list(row) for row in c.execute('SELECT ts,equity,peak FROM recent ORDER BY ts')]
    def publish(self):
        data=canonical(self.recent())
        if not self.legacy.exists() or self.legacy.read_bytes()!=data: atomic_write(self.legacy,data)
    def sharpe(self):
        with self.transaction(False) as c:
            lo,hi=c.execute('SELECT MIN(day),MAX(day) FROM days').fetchone()
            if lo is None or hi-lo<32: return None
            query='SELECT day,equity FROM days WHERE day>? AND day<? ORDER BY day'
            inner_lo,inner_hi,count=c.execute('SELECT MIN(day),MAX(day),COUNT(*) FROM days WHERE day>? AND day<?',(lo,hi)).fetchone()
            if count<31 or inner_hi-inner_lo+1!=count: return None
            if any(D(e)<=0 for (e,) in c.execute('SELECT equity FROM days WHERE day>? AND day<?',(lo,hi))): return None
            def returns():
                previous=None
                with closing(c.execute(query,(lo,hi))) as cursor:
                    for _,e in cursor:
                        value=D(e)
                        if previous is not None: yield float(value/previous-1)
                        previous=value
            sd=stdev(returns())
            return mean(returns())/sd*sqrt(365) if sd else None
