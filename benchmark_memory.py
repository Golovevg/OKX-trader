"""Compare RAM growth for identical segmented workloads with and without disk cache."""
import argparse,json,resource,subprocess,sys,tempfile,time
from pathlib import Path
from decimal import Decimal as D
from multi_runtime import MultiRuntime
from execution_sim import Order
from paper_analytics import TradeStats

class Store:
    def status(self): return dict(mode='research',paused=False)

def rss():
    value=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value if sys.platform=='darwin' else value*1024

def worker(path,trades,disk,restore):
    started=time.perf_counter()
    r=MultiRuntime(Path(path),Store(),D(1000000),disk_cache=disk)
    stats=TradeStats()
    if not restore:
        for i in range(trades):
            t=i*4
            side=1 if i%2==0 else -1
            for key,direction,ts in [(f'BTC:momentum:1000:{i}',side,t),(f'exit:BTC:momentum:1000:{i}',-side,t+2)]:
                r.sim.submit(Order(key,'BTC',direction,D(1),ts))
                for f in r.sim.tick('BTC',ts+1,D(99),D(100),D(1)):
                    r.ledger.apply(r.sim.orders[f.order_id],f)
            if (i+1)%100==0: r.persist(); stats.update(r)
        r.persist()
    result=stats.update(r)
    assert len(r.sim.fills)==2*trades
    assert result['total']['trades']==trades
    return dict(trades=trades,mode='disk' if disk else 'memory',phase='restore' if restore else 'run',
                peak_rss_bytes=rss(),seconds=round(time.perf_counter()-started,3),
                account={k:str(v) for k,v in r.account().items()},statistics=json.loads(json.dumps(result,default=str)))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--small',type=int,default=1000)
    p.add_argument('--large',type=int,default=10000)
    p.add_argument('--worker',choices=('memory','disk'))
    p.add_argument('--path')
    p.add_argument('--trades',type=int)
    p.add_argument('--restore',action='store_true')
    a=p.parse_args()
    if a.worker:
        print(json.dumps(worker(a.path,a.trades,a.worker=='disk',a.restore))); return
    results=[]
    for n in (a.small,a.large):
        for mode in ('memory','disk'):
            with tempfile.TemporaryDirectory() as tmp:
                cmd=[sys.executable,__file__,'--worker',mode,'--path',str(Path(tmp)/'state.json'),'--trades',str(n)]
                for phase in ([],['--restore']):
                    result=json.loads(subprocess.check_output(cmd+phase,text=True))
                    results.append(result)
        subset=results[-4:]
        assert all(r['account']==subset[0]['account'] and r['statistics']==subset[0]['statistics'] for r in subset)
    print(json.dumps(dict(profile='offline synthetic memory scaling',results=results),indent=2,sort_keys=True))
if __name__=='__main__': main()
