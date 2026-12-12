"""Paper-only analytics, computed from complete simulated round trips."""
from decimal import Decimal as D
from collections import defaultdict
from position_ledger import Ledger
from runtime_cache import WorkingCache, DiskFills, bind_ledger
from statistics import stdev, mean
from math import sqrt

def metrics(values):
    wins=sum(v>0 for v in values); gains=sum((v for v in values if v>0),D(0)); losses=-sum((v for v in values if v<0),D(0))
    return dict(trades=len(values),net=sum(values,D(0)),win_rate=D(wins)/len(values) if values else None,profit_factor=gains/losses if losses else None)

class Totals:
    def __init__(self):
        self.trades=self.wins=0
        self.net=self.gains=self.losses=D(0)
    def add(self,value):
        self.trades+=1; self.net+=value
        if value>0: self.wins+=1; self.gains+=value
        elif value<0: self.losses-=value
    def result(self):
        return dict(trades=self.trades,net=self.net,win_rate=D(self.wins)/self.trades if self.trades else None,profit_factor=self.gains/self.losses if self.losses else None)

class TradeStats:
    """Incremental analytics for the append-only, validated simulator fill stream."""
    def __init__(self):
        self.sim=None; self.ledger=None; self.offset=0; self.last=None
        self.active={}; self.total=Totals(); self.groups=defaultdict(Totals)
    def update(self,runtime):
        sim=runtime.sim
        # The production simulator appends immutable fills. Rebuild on engine
        # replacement, truncation or changed boundary rather than reuse stale totals.
        if self.sim is not sim or self.ledger.capital!=runtime.ledger.capital or len(sim.fills)<self.offset or (self.offset and sim.fills[self.offset-1]!=self.last):
            self.__init__(); self.sim=sim; self.ledger=Ledger(runtime.ledger.capital)
            if isinstance(sim.fills,DiskFills): bind_ledger(self.ledger,WorkingCache(sim.fills.cache.directory),'analytics')
        try:
            for index in range(self.offset,len(sim.fills)):
                f=sim.fills[index]; o=sim.orders[f.order_id]; i=o.instrument
                if i not in self.active:
                    parts=o.id.rsplit(':',3)
                    strategy=parts[-3] if len(parts)==4 and parts[-3] in ('donchian','ema_trend','pullback','momentum') else 'unknown'
                    self.active[i]=(strategy,D(0))
                strategy,net=self.active[i]; before=self.ledger.realized
                self.ledger.apply(o,f); net+=self.ledger.realized-before-f.fee
                self.active[i]=(strategy,net)
                if not self.ledger.positions[i].quantity:
                    self.total.add(net); self.groups['instrument:'+i].add(net); self.groups['strategy:'+strategy].add(net); del self.active[i]
                self.offset=index+1; self.last=f
        except Exception:
            self.__init__()
            raise
        return dict(total=self.total.result(),groups={k:v.result() for k,v in sorted(self.groups.items())})

def trade_stats(runtime):
    return TradeStats().update(runtime)

def daily_sharpe(samples):
    days={}
    for t,e in sorted(samples): days[t//86400000]=D(e)
    keys=sorted(days)
    # Exclude first and last potentially incomplete UTC days.
    keys=keys[1:-1]
    if len(keys)<31 or any(b-a!=1 for a,b in zip(keys,keys[1:])) or any(days[k]<=0 for k in keys): return None
    returns=[float(days[b]/days[a]-1) for a,b in zip(keys,keys[1:])]; sd=stdev(returns)
    return mean(returns)/sd*sqrt(365) if sd else None
