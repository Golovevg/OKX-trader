"""Read-only polling adapter for offline paper simulation. No order API."""
from decimal import Decimal as D
from copy import deepcopy
import hashlib
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import time, sleep
from threading import RLock, Lock
from okx_data import public_get, BARS, validate, epoch_ms
from strategy_router import Scanner
from recovery import atomic_write, canonical
from runtime_history import preview
from execution_sim import positive

class PaperCycle:
    def __init__(self, runtime, rules, specs, report, get=public_get, clock=lambda:int(time()*1000)):
        from pathlib import Path
        self.runtime=runtime; self.scanner=Scanner(runtime,rules,checkpoint=Path(report).with_name(Path(report).name+'.strategy-state.json')); self.specs=specs
        self.report=report; self.get=get; self.clock=clock
        self.rules=tuple(self.scanner.rules)
        self.lock=RLock(); self.poll_lock=Lock(); self.generation=0; self.retired=False
        self.book_timestamps={}; self.book_errors=set()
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
                t=epoch_ms(r[0])
                if r[8]=='1' and t+interval<=end:
                    if t in found and found[t]!=r: raise ValueError('conflicting candle')
                    found[t]=r
        add(rows)
        if not found: raise ValueError('empty history')
        # Fetch only as many older pages as the configured warmup requires.
        while len(found)<required:
            cursor=min(found)
            page=self.get('/api/v5/market/history-candles',dict(instId=instrument,bar=bar,after=str(cursor),limit='100'))
            if not page or min(epoch_ms(r[0]) for r in page)>=cursor: raise ValueError('insufficient strategy history')
            before=len(found)
            add(page)
            if len(found)==before: raise ValueError('history pagination stalled')
        ordered=[found[t] for t in sorted(found)]
        if not validate(ordered,bar,int(ordered[0][0]),end)['complete']:
            raise ValueError('invalid or stale history')
        return ordered

    def market_observation(self):
        with self.lock:
            now=self.clock(); limit=self.runtime.risk.limits.max_age_ms
            ages=[now-t for i,t in self.book_timestamps.items() if i in self.specs]
            fresh=sum(0<=age<=limit for age in ages)
            errors=len(self.book_errors.intersection(self.specs))
            expected=len(self.specs)
            state='book_poll_error' if errors else 'book_stale' if fresh<len(ages) else 'book_observed' if fresh==expected and expected else 'book_partial' if ages else 'unknown'
            return dict(state=state,expected=expected,observed=len(ages),fresh=fresh,errors=errors,oldest_age_ms=max(ages) if ages and min(ages)>=0 else None,max_age_ms=limit)
    def book_result(self,instrument,timestamp=None):
        with self.lock:
            if timestamp is None: self.book_errors.add(instrument)
            else:
                self.book_timestamps[instrument]=timestamp; self.book_errors.discard(instrument)
    def step(self):
        with self.poll_lock:
            return self._step()

    def _step(self):
        with self.lock:
            if self.retired: return None
            generation=self.generation
            specs=dict(self.specs)
        histories={}; quotes={}
        errors=[]
        def fail(exc):
            with self.lock:
                errors.append(type(exc).__name__+': '+str(exc))
                self.runtime.risk.halted=True
                for m in self.runtime.meta.values(): self.runtime.sim.cancel(m['entry'])
        # Fetch independently; process valid quotes without waiting for a slow peer.
        def fetch(i):
            rows=self.get('/api/v5/market/books',dict(instId=i,sz='20'))
            if len(rows)!=1: raise ValueError('book snapshot count')
            r=rows[0]; spec=specs[i]
            if 'instId' in r and r['instId']!=i: raise ValueError('book identity')
            def levels(raw,side):
                if not 1<=len(raw)<=20: raise ValueError('invalid book depth')
                out=[]
                for x in raw:
                    if len(x)!=4: raise ValueError('invalid book schema')
                    price,qty=D(x[0]),D(x[1])*spec.base_per_lot
                    if not positive(price) or not positive(qty): raise ValueError('invalid book level')
                    out.append((price,qty))
                if any(side*(b[0]-a[0])<=0 for a,b in zip(out,out[1:])):
                    raise ValueError('unordered book')
                return tuple(out)
            bids,asks=levels(r['bids'],-1),levels(r['asks'],1)
            q=replace(spec,timestamp=epoch_ms(r['ts']),bid=bids[0][0],ask=asks[0][0])
            if q.bid>=q.ask: raise ValueError('crossed or locked book')
            return q,(bids,asks)
        with ThreadPoolExecutor(max_workers=min(8,max(1,len(specs)))) as pool:
            futures={pool.submit(fetch,i):i for i in sorted(specs)}
            for future in as_completed(futures):
                i=futures[future]
                try:
                    q,book=future.result()
                    if not 0<=self.clock()-q.timestamp<=self.runtime.risk.limits.max_age_ms: raise ValueError('stale quote')
                    if q.timestamp<self.runtime.sim.last.get(i,-1): raise ValueError('regressed book timestamp')
                    quotes[i]=q
                    # Repeated ticker timestamps must not permit fresh entries indefinitely.
                    with self.lock:
                        self.book_result(i,q.timestamp)
                        if q.timestamp>self.runtime.sim.last.get(i,-1): self.runtime.tick(i,q.timestamp,q.bid,q.ask,D(0),book=book)
                except Exception as exc:
                    self.book_result(i); fail(exc)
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
                            i=pending[future]
                            try:
                                q,book=future.result()
                                if not 0<=self.clock()-q.timestamp<=self.runtime.risk.limits.max_age_ms: raise ValueError('stale refreshed quote')
                                if q.timestamp<self.runtime.sim.last.get(i,-1): raise ValueError('regressed book timestamp')
                                quotes[i]=q
                                with self.lock:
                                    self.book_result(i,q.timestamp)
                                    if q.timestamp>self.runtime.sim.last.get(i,-1): self.runtime.tick(i,q.timestamp,q.bid,q.ask,D(0),book=book)
                            except Exception:
                                self.book_result(i)
                                raise
                now=self.clock()
                if any(not 0<=now-q.timestamp<=self.runtime.risk.limits.max_age_ms for q in quotes.values()): raise ValueError('stale quote')
                # A bar boundary may have elapsed during collection; retry next cycle.
                if any(int(rows[-1][0])+interval!=(now//interval)*interval for (_,interval),rows in histories.items()):
                    return self.write_report(None)
                with self.lock:
                    if generation==self.generation and not self.runtime.risk.halted and not self.runtime.sim.halted:
                        self.scanner.scan(histories,quotes,now)
            except Exception as exc: fail(exc)
        with self.lock:
            return self.write_report('; '.join(errors) or None)
    def write_report(self,error,*,clean_shutdown=False):
        with self.lock:
            return self._write_report(error,clean_shutdown=clean_shutdown)
    def _write_report(self,error,*,clean_shutdown=False):
        paused=self.runtime.store.status()['paused']
        if type(paused) is not bool: raise ValueError('invalid pause state')
        # Persist the exact state underlying this observation before publishing it.
        checkpoint_digest=self.runtime.persist(clean_shutdown=clean_shutdown)
        report=dict(mode='offline_paper',timestamp=self.clock(),error=error,paused=paused,halted=self.runtime.risk.halted or self.runtime.sim.halted,account={k:str(v) for k,v in self.runtime.account().items()},audit=deepcopy(self.scanner.audit),positions={k:str(v.quantity) for k,v in self.runtime.ledger.positions.items()})
        # Publish a bounded coherent observation from the same locked state.
        report['snapshot_version']=1
        report['checkpoint_sha256']=checkpoint_digest
        report['peak']=str(self.runtime.peak)
        report['fills']=preview(self.runtime.sim)
        report['snapshot_sha256']=hashlib.sha256(canonical(report)).hexdigest()
        atomic_write(self.report,canonical(report)); return report
    def run(self, interval=5):
        if interval<1: raise ValueError('poll interval')
        while True:
            self.step(); sleep(interval)
