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
        from pathlib import Path
        self.runtime=runtime; self.scanner=Scanner(runtime,rules,checkpoint=Path(report).with_name(Path(report).name+'.strategy-state.json')); self.specs=specs
        self.report=report; self.get=get; self.clock=clock
        self.rules=tuple(self.scanner.rules)
        if any(r.interval_ms not in BARS.values() or r.instrument not in specs for r in self.rules):
            raise ValueError('missing specification or unsupported interval')
    def history(self, instrument, interval, required):
        bar=next(k for k,v in BARS.items() if v==interval)
        rows=self.get('/api/v5/market/candles',dict(instId=instrument,bar=bar,limit='300'))
        end=(self.clock()//interval)*interval
        found={}
        def add(page):
            for r in page:
                if len(r)!=9: raise ValueError('invalid candle schema')
                t=int(r[0])
                if r[8]=='1' and t+interval<=end:
                    if t in found and found[t]!=r: raise ValueError('conflicting candle')
                    found[t]=r
        add(rows)
        if not found: raise ValueError('empty history')
        # Fetch only as many older pages as the configured warmup requires.
        while len(found)<required:
            cursor=min(found)
            page=self.get('/api/v5/market/history-candles',dict(instId=instrument,bar=bar,after=str(cursor),limit='100'))
            if not page or min(int(r[0]) for r in page)>=cursor: raise ValueError('insufficient strategy history')
            before=len(found)
            add(page)
            if len(found)==before: raise ValueError('history pagination stalled')
        ordered=[found[t] for t in sorted(found)]
        if not validate(ordered,bar,int(ordered[0][0]),end)['complete']:
            raise ValueError('invalid or stale history')
        return ordered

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
                keys=sorted({(r.instrument,r.interval_ms) for r in self.rules})
                with ThreadPoolExecutor(max_workers=min(4,max(1,len(keys)))) as pool:
                    pending={}
                    for i,interval in keys:
                        required=max(self.scanner.minimum[(r.instrument,r.strategy,r.interval_ms)] for r in self.rules if r.instrument==i and r.interval_ms==interval)
                        pending[pool.submit(self.history,i,interval,required)]=(i,interval)
                    for future in as_completed(pending):
                        histories[pending[future]]=future.result()
                now=self.clock()
                # Slow history reads must not turn old prices into entry signals.
                stale=[i for i,q in quotes.items() if not 0<=now-q.timestamp<=self.runtime.risk.limits.max_age_ms
                       or any(q.timestamp<int(rows[-1][0])+interval for (name,interval),rows in histories.items() if name==i)]
                if stale:
                    with ThreadPoolExecutor(max_workers=min(8,len(stale))) as pool:
                        pending={pool.submit(fetch,i):i for i in stale}
                        for future in as_completed(pending):
                            i=pending[future]; q,size=future.result()
                            if not 0<=self.clock()-q.timestamp<=self.runtime.risk.limits.max_age_ms: raise ValueError('stale refreshed quote')
                            quotes[i]=q
                            if q.timestamp>self.runtime.sim.last.get(i,-1): self.runtime.tick(i,q.timestamp,q.bid,q.ask,size)
                now=self.clock()
                if any(not 0<=now-q.timestamp<=self.runtime.risk.limits.max_age_ms for q in quotes.values()): raise ValueError('stale quote')
                # A bar boundary may have elapsed during collection; retry next cycle.
                if any(int(rows[-1][0])+interval!=(now//interval)*interval for (_,interval),rows in histories.items()):
                    return self.write_report(None)
                if not self.runtime.risk.halted and not self.runtime.sim.halted:
                    self.scanner.scan(histories,quotes,now)
            except Exception as exc: fail(exc)
        if errors: self.runtime.persist()
        return self.write_report('; '.join(errors) or None)
    def write_report(self,error):
        paused=self.runtime.store.status()['paused']
        if type(paused) is not bool: raise ValueError('invalid pause state')
        report=dict(mode='offline_paper',timestamp=self.clock(),error=error,paused=paused,halted=self.runtime.risk.halted or self.runtime.sim.halted,account={k:str(v) for k,v in self.runtime.account().items()},audit=self.scanner.audit,positions={k:str(v.quantity) for k,v in self.runtime.ledger.positions.items()})
        atomic_write(self.report,canonical(report)); return report
    def run(self, interval=5):
        if interval<1: raise ValueError('poll interval')
        while True:
            self.step(); sleep(interval)
