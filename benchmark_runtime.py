"""Reproducible offline profile; no market requests or live credentials.

Compare the prior full-history checkpoint path with the segmented path under
identical append-only synthetic fills and quote updates. Each mode runs in a
fresh process, so peak RSS is independent. Results are hardware-dependent.
"""
import argparse
import hashlib
import json
import math
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from decimal import Decimal as D
from collections import defaultdict
from multi_runtime import MultiRuntime
from execution_sim import Order
from position_ledger import Ledger
from paper_analytics import TradeStats, metrics
from recovery import atomic_write, canonical, encode, checksummed

class Store:
    def status(self): return dict(mode='research',paused=False)

class FullRewrite(MultiRuntime):
    """Previous version-1 persistence algorithm, retained only for benchmarking."""
    def persist(self,*,clean_shutdown=False):
        state=dict(version=1,clean_shutdown=clean_shutdown,risk_limits=self.limit_identity(),
                   cash_events=self.cash_events,capital=str(self.ledger.capital),
                   sim=encode(self.sim).decode(),meta=self.meta,marks={k:str(v) for k,v in self.marks.items()},peak=str(self.peak))
        if self.path.exists():
            old=self.path.read_bytes()
            envelope=json.loads(old)
            if hashlib.sha256(canonical(envelope['state'])).hexdigest()!=envelope['sha256']:
                raise ValueError('checksum')
            backup=self.path.with_name(self.path.name+'.bak')
            if envelope['state']==state:
                if not backup.exists() or backup.read_bytes()!=old: atomic_write(backup,old)
                return envelope['sha256']
            atomic_write(backup,old)
        data,digest=checksummed(state)
        atomic_write(self.path,data)
        return digest

def full_stats(runtime):
    ledger=Ledger(runtime.ledger.capital); active={}; groups=defaultdict(list); values=[]
    for f in runtime.sim.fills:
        o=runtime.sim.orders[f.order_id]; i=o.instrument
        if i not in active:
            parts=o.id.rsplit(':',3)
            strategy=parts[-3] if len(parts)==4 and parts[-3] in ('donchian','ema_trend','pullback','momentum') else 'unknown'
            active[i]=(strategy,D(0))
        strategy,net=active[i]; before=ledger.realized
        ledger.apply(o,f); net+=ledger.realized-before-f.fee
        active[i]=(strategy,net)
        if not ledger.positions[i].quantity:
            values.append(net); groups['instrument:'+i].append(net); groups['strategy:'+strategy].append(net); del active[i]
    return dict(total=metrics(values),groups={k:metrics(v) for k,v in sorted(groups.items())})

def io_bytes():
    try:
        values=dict(line.split(':',1) for line in Path('/proc/self/io').read_text().splitlines())
        return int(values['write_bytes'])
    except (OSError,ValueError,KeyError): return None

def nearest_rank_p95(values):
    if not values: raise ValueError('empty latency sample')
    return sorted(values)[math.ceil(.95*len(values))-1]

def profile(mode,trades,quotes):
    cls=FullRewrite if mode=='full' else MultiRuntime
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'state.json'
        runtime=cls(path,Store(),D(100000),disk_cache=mode!='full')
        sim=runtime.sim; stats=TradeStats(); delays=[]; tick=0
        start=time.perf_counter(); cpu=time.process_time(); before=io_bytes()
        def checkpoint():
            a=time.perf_counter(); runtime.persist(); delays.append(time.perf_counter()-a)
        def market(t,bid,ask):
            for f in sim.tick('BTC',t,D(bid),D(ask),D(1)):
                runtime.ledger.apply(sim.orders[f.order_id],f)
        for i in range(trades):
            key=f'BTC:momentum:1000:{i}'
            sim.submit(Order(key,'BTC',1 if i%2==0 else -1,D(1),tick))
            tick+=1; market(tick,99,100); checkpoint()
            sim.submit(Order('exit:'+key,'BTC',-1 if i%2==0 else 1,D(1),tick))
            tick+=1; market(tick,101,102); checkpoint()
            for _ in range(quotes):
                tick+=1; market(tick,99,100); checkpoint()
            result=full_stats(runtime) if mode=='full' else stats.update(runtime)
        after=io_bytes(); elapsed=time.perf_counter()-start; cpu_seconds=time.process_time()-cpu
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform!='darwin': peak*=1024
        recovered=MultiRuntime(path,Store(),D(100000))
        assert recovered.sim.fills==sim.fills and recovered.account()==runtime.account()
        assert result==full_stats(runtime)
        delays.sort()
        return dict(mode=mode,trades=trades,fills=len(sim.fills),checkpoints=len(delays),
                    wall_seconds=round(elapsed,4),cpu_seconds=round(cpu_seconds,4),
                    peak_rss_bytes=peak,write_bytes=None if before is None or after is None else after-before,
                    checkpoint_bytes=path.stat().st_size,
                    persistent_bytes=sum(p.stat().st_size for p in Path(tmp).iterdir() if p.is_file()),
                    p95_checkpoint_ms=round(1000*nearest_rank_p95(delays),3),
                    result=json.loads(json.dumps(result,default=str)))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--trades',type=int,default=2000)
    p.add_argument('--quotes',type=int,default=3)
    p.add_argument('--mode',choices=('compare','full','segmented'),default='compare')
    args=p.parse_args()
    if args.trades<1 or args.quotes<0: p.error('invalid workload')
    if args.mode!='compare':
        print(json.dumps(profile(args.mode,args.trades,args.quotes),sort_keys=True)); return
    results=[json.loads(subprocess.check_output([sys.executable,__file__,'--mode',mode,'--trades',str(args.trades),'--quotes',str(args.quotes)],text=True))
             for mode in ('full','segmented')]
    assert results[0]['result']==results[1]['result'],'analytics mismatch'
    print(json.dumps(dict(profile='offline deterministic synthetic workload',results=results),indent=2,sort_keys=True))

if __name__=='__main__': main()
