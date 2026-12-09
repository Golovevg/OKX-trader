"""Paper-only analytics, computed from complete simulated round trips."""
from decimal import Decimal as D
from collections import defaultdict
from position_ledger import Ledger
from statistics import stdev, mean
from math import sqrt

def metrics(values):
    wins=sum(v>0 for v in values); gains=sum((v for v in values if v>0),D(0)); losses=-sum((v for v in values if v<0),D(0))
    return dict(trades=len(values),net=sum(values,D(0)),win_rate=D(wins)/len(values) if values else None,profit_factor=gains/losses if losses else None)

def trade_stats(runtime):
    ledger=Ledger(runtime.ledger.capital); active={}; groups=defaultdict(list); all_values=[]
    for f in runtime.sim.fills:
        o=runtime.sim.orders[f.order_id]; i=o.instrument
        if i not in active:
            parts=o.id.rsplit(':',3); strategy=parts[-3] if len(parts)==4 and parts[-3] in ('donchian','ema_trend','pullback','momentum') else 'unknown'
            active[i]=(strategy,ledger.realized,ledger.fees,D(0))
        strategy,_,_,net=active[i]; before=ledger.realized; ledger.apply(o,f); net+=ledger.realized-before-f.fee
        active[i]=(strategy,D(0),D(0),net)
        if not ledger.positions[i].quantity:
            all_values.append(net); groups['instrument:'+i].append(net); groups['strategy:'+strategy].append(net); del active[i]
    return dict(total=metrics(all_values),groups={k:metrics(v) for k,v in sorted(groups.items())})

def daily_sharpe(samples):
    days={}
    for t,e in sorted(samples): days[t//86400000]=D(e)
    keys=sorted(days)
    # Exclude first and last potentially incomplete UTC days.
    keys=keys[1:-1]
    if len(keys)<31 or any(b-a!=1 for a,b in zip(keys,keys[1:])) or any(days[k]<=0 for k in keys): return None
    returns=[float(days[b]/days[a]-1) for a,b in zip(keys,keys[1:])]; sd=stdev(returns)
    return mean(returns)/sd*sqrt(365) if sd else None
