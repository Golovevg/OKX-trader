"""Offline multi-timeframe targets on a common 5m execution grid."""
from decimal import Decimal as D
from okx_data import BARS, validate
from strategies import Signal, signals
from portfolio import Series, simulate_portfolio


def aggregate(rows, bar):
    if bar not in BARS or not rows:
        raise ValueError('invalid bars')
    base=BARS['5m']; step=BARS[bar]
    start=int(rows[0][0]); end=int(rows[-1][0])+base
    if not validate(rows,'5m',start,end)['complete']:
        raise ValueError('incomplete base grid')
    buckets={}
    for r in rows:
        t=int(r[0]); buckets.setdefault(t//step*step,[]).append(r)
    out=[]
    for t, rr in buckets.items():
        if len(rr)!=step//base or int(rr[0][0])!=t:
            continue # partial boundary buckets never produce a signal
        out.append([str(t),str(rr[0][1]),str(max(D(r[2]) for r in rr)),str(min(D(r[3]) for r in rr)),str(rr[-1][4]),*[str(sum(D(r[j]) for r in rr)) for j in (5,6,7)],'1'])
    return out


def align(rows, higher, bar):
    """Publish target at base candle close >= higher candle close, never earlier."""
    step=BARS[bar]; base=BARS['5m']; j=0; active=None; out=[]
    for r in rows:
        t=int(r[0]); close=t+base
        while j<len(higher) and higher[j].ts+step<=close:
            active=higher[j]; j+=1
        out.append(Signal(t,active.target if active else 0,active.stop_distance if active else None))
    return out


def build_series(spec, rows, carry, configs):
    """configs maps (bar, strategy) to strategy keyword parameters."""
    if not configs: raise ValueError('missing configs')
    rule=None
    if isinstance(configs,dict) and 'components' in configs:
        rule=configs
        configs={(c['bar'],c['strategy']):c['params'] for c in rule['components']}
    out={}; cache={}
    for (bar,strategy), params in configs.items():
        if bar not in cache: cache[bar]=aggregate(rows,bar)
        out[f'{bar}:{strategy}']=align(rows,signals(cache[bar],strategy,**params),bar)
    if rule is not None:
        from combination_math import combine
        out={'combination':combine(list(out.values()),[c['weight'] for c in rule['components']],rule['mode'],rule['threshold'],rule['conflict'])}
    return Series(spec,rows,out,carry)


def simulate_multiframe(series, **kwargs):
    return simulate_portfolio(series,'5m',**kwargs)
