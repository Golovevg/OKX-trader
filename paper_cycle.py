"""Read-only polling adapter for offline paper simulation. No order API."""
from decimal import Decimal as D
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import time, sleep
from okx_data import public_get, BARS, validate
from strategy_router import Scanner
from recovery import atomic_write, canonical
from execution_sim import positive

class PaperCycle:
    def __init__(self, runtime, rules, specs, report, get=public_get, clock=lambda:int(time()*1000)):
        self.runtime=runtime; self.scanner=Scanner(runtime,rules); self.specs=specs
        self.report=report; self.get=get; self.clock=clock
        self.rules=tuple(self.scanner.rules)
        if any(r.interval_ms not in BARS.values() or r.instrument not in specs for r in self.rules):
            raise ValueError('missing specification or unsupported interval')
    def step(self):
        histories={}; quotes={}; sizes={}; error=None
        errors=[]
        def fail(exc):
            errors.append(type(exc).__name__+': '+str(exc))
            self.runtime.risk.halted=True
            for m in self.runtime.meta.values(): self.runtime.sim.cancel(m['entry'])
        # Fetch independently; process valid quotes without waiting for a slow peer.
        def fetch(i):
            rows=self.get('/api/v5/market/ticker',dict(instId=i))
            if len(rows)!=1 or rows[0]['instId']!=i: raise ValueError('ticker identity')
            r=rows[0]; q=replace(self.specs[i],timestamp=int(r['ts']),bid=D(r['bidPx']),ask=D(r['askPx']))
            size=min(D(r['bidSz']),D(r['askSz']))*q.base_per_lot
            if not positive(q.bid) or not positive(q.ask) or q.bid>q.ask or not size.is_finite() or size<0: raise ValueError('invalid quote')
            return q,size
        with ThreadPoolExecutor(max_workers=min(8,max(1,len(self.specs)))) as pool:
            futures={pool.submit(fetch,i):i for i in sorted(self.specs)}
            for future in as_completed(futures):
                i=futures[future]
                try:
                    q,size=future.result()
                    if not 0<=self.clock()-q.timestamp<=self.runtime.risk.limits.max_age_ms: raise ValueError('stale quote')
                    quotes[i]=q
                    # Repeated ticker timestamps must not permit fresh entries indefinitely.
                    if q.timestamp>self.runtime.sim.last.get(i,-1): self.runtime.tick(i,q.timestamp,q.bid,q.ask,size)
                except Exception as exc: fail(exc)
        if not self.runtime.risk.halted and not self.runtime.sim.halted:
            try:
                for i,interval in sorted({(r.instrument,r.interval_ms) for r in self.rules}):
                    bar=next(k for k,v in BARS.items() if v==interval)
                    rows=self.get('/api/v5/market/candles',dict(instId=i,bar=bar,limit='300'))
                    rows=sorted((r for r in rows if r[8]=='1'),key=lambda r:int(r[0]))
                    if not rows: raise ValueError('empty history')
                    start=int(rows[0][0]); end=int(rows[-1][0])+interval
                    if end>self.clock() or not validate(rows,bar,start,end)['complete']: raise ValueError('invalid history')
                    required=max(self.scanner.minimum[(r.instrument,r.strategy,r.interval_ms)] for r in self.rules if r.instrument==i and r.interval_ms==interval)
                    if len(rows)<required: raise ValueError('insufficient strategy history')
                    histories[i,interval]=rows
                now=self.clock()
                if any(not 0<=now-q.timestamp<=self.runtime.risk.limits.max_age_ms for q in quotes.values()): raise ValueError('stale quote')
                self.scanner.scan(histories,quotes,now)
            except Exception as exc: fail(exc)
        if errors: self.runtime.persist()
        error='; '.join(errors) or None
        report=dict(mode='offline_paper',timestamp=self.clock(),error=error,halted=self.runtime.risk.halted or self.runtime.sim.halted,account={k:str(v) for k,v in self.runtime.account().items()},audit=self.scanner.audit,positions={k:str(v.quantity) for k,v in self.runtime.ledger.positions.items()})
        atomic_write(self.report,canonical(report)); return report
    def run(self, interval=5):
        if interval<1: raise ValueError('poll interval')
        while True:
            self.step(); sleep(interval)
