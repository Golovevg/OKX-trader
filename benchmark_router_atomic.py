"""Offline M24 scan overhead: compare identical workload on two revisions."""
import argparse
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import os
from pathlib import Path
from time import perf_counter_ns,process_time_ns

def sample(root,streams,bars,polls):
    sys.path.insert(0,str(root))
    from strategy_router import Scanner,Rule,Quote
    from decimal import Decimal as D
    from types import SimpleNamespace
    from dataclasses import asdict
    from risk_engine import Decision
    calls=[]
    def submit(request,target,now):
        calls.append((asdict(request),str(target),now))
        return Decision(True,'reserved',D(1))
    runtime=SimpleNamespace(risk=SimpleNamespace(limits=SimpleNamespace(max_age_ms=15000)),sim=SimpleNamespace(fee=D('.0005')),submit=submit)
    names=[str(i) for i in range(streams)]
    rules=[Rule(n,s,1000,parameters=dict(fast=3,slow=8,entry=4,exit=2,lookback=4,atr_n=3)) for n in names for s in ('momentum','ema_trend','donchian','pullback')]
    scanner=Scanner(runtime,rules)
    rows=[[i*1000,100+i%7,102+i%7,99+i%7,100+i%7,1,1,1,'1'] for i in range(bars+polls)]
    def poll(i):
        now=(bars+i)*1000
        history=rows[i:i+bars]
        q=Quote(now,D(99),D(100),'crypto',D(1),D(1),D(1),D(1))
        scanner.scan({(n,1000):history for n in names},{n:q for n in names},now)
    poll(0)
    wall=[];cpu=[]
    for i in range(1,polls+1):
        a=perf_counter_ns();b=process_time_ns()
        poll(i)
        cpu.append((process_time_ns()-b)/1e6);wall.append((perf_counter_ns()-a)/1e6)
    payload=dict(states=[(k,vars(v)) for k,v in sorted(scanner.states.items())],calls=calls,seen=sorted(scanner.seen),history=sorted(scanner.history_cache.items()))
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,default=str).encode()).hexdigest()
    import resource
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)
    return dict(wall_ms=wall,cpu_ms=cpu,peak_rss_bytes=rss,digest=digest)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--baseline',type=Path)
    p.add_argument('--candidate',type=Path)
    p.add_argument('--sample',type=Path)
    p.add_argument('--streams',type=int,default=10)
    p.add_argument('--bars',type=int,default=200)
    p.add_argument('--polls',type=int,default=100)
    p.add_argument('--repeats',type=int,default=5)
    a=p.parse_args()
    if a.sample:
        print(json.dumps(sample(a.sample.resolve(),a.streams,a.bars,a.polls),allow_nan=False));return
    if not a.baseline or not a.candidate or min(a.streams,a.bars,a.polls)<1 or a.repeats<2:p.error('invalid comparison workload')
    roots={'baseline':a.baseline.resolve(),'candidate':a.candidate.resolve()}
    revisions={}
    for name,root in roots.items():
        revisions[name]=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
        if subprocess.check_output(['git','-C',str(root),'status','--porcelain'],text=True).strip():raise ValueError('dirty checkout')
    records=[]
    for i in range(a.repeats):
        for name in (('baseline','candidate') if i%2==0 else ('candidate','baseline')):
            command=[sys.executable,'-B',str(Path(__file__).resolve()),'--sample',str(roots[name]),'--streams',str(a.streams),'--bars',str(a.bars),'--polls',str(a.polls)]
            records.append(dict(mode=name,**json.loads(subprocess.check_output(command,text=True))))
    if len({r['digest'] for r in records})!=1:raise ValueError('scan outcome mismatch')
    def stats(x):
        return dict(median=statistics.median(x),minimum=min(x),maximum=max(x),stdev=statistics.stdev(x))
    result={}
    for name in roots:
        rows=[r for r in records if r['mode']==name]
        result[name]={k:stats([statistics.median(r[k]) for r in rows]) for k in ('wall_ms','cpu_ms')}
        result[name]['p95_wall_ms']=stats([sorted(r['wall_ms'])[(95*len(r['wall_ms'])+99)//100-1] for r in rows])
        result[name]['peak_rss_bytes']=stats([r['peak_rss_bytes'] for r in rows])
    print(json.dumps(dict(revisions=revisions,environment=dict(os=platform.platform(),python=platform.python_version(),arch=platform.machine(),cpu=os.cpu_count()),workload=dict(streams=a.streams,bars=a.bars,polls=a.polls,repeats=a.repeats),statistics=result,samples=records),indent=2,allow_nan=False))

if __name__=='__main__':main()
