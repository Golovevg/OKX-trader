"""Offline rolling portfolio selection. Flat-start independent folds, no final holdout access."""
from dataclasses import dataclass
from decimal import Decimal as D
from multiframe import build_series, simulate_multiframe
from portfolio import Series, dec
from risk_engine import Limits
from okx_data import BARS, validate, epoch_ms

@dataclass(frozen=True)
class History:
    spec: object
    rows: list
    carry: list

def run(histories, candidates, *, train, test, warmup, holdout_start, min_trades=3, limits=Limits(), initial=D('100')):
    if not histories or not candidates or min(train,test)<2 or warmup<0 or min_trades<1:
        raise ValueError('invalid research settings')
    step=BARS['5m']; grid=None; usable={}
    for name,h in histories.items():
        if len(h.rows)!=len(h.carry): raise ValueError('unaligned carry')
        # Only timestamp metadata is inspected outside the research prefix.
        timestamps=[epoch_ms(r[0]) for r in h.rows]
        cutoff=epoch_ms(holdout_start)
        if any(b<=a for a,b in zip(timestamps,timestamps[1:])):
            raise ValueError('unordered or duplicate history timestamps')
        n=sum(t+step<=cutoff for t in timestamps)
        rr=h.rows[:n]; cc=h.carry[:n]
        if len(rr)<warmup+train+test: raise ValueError('insufficient pre-holdout history')
        ts=[int(r[0]) for r in rr]
        if not validate(rr,'5m',ts[0],ts[-1]+step)['complete'] or (grid is not None and ts!=grid): raise ValueError('unaligned history')
        grid=ts; usable[name]=History(h.spec,rr,cc)
    def evaluate(c,a,b):
        start=max(0,a-warmup); series={}
        for name,h in usable.items():
            s=build_series(h.spec,h.rows[start:b],h.carry[start:b],c)
            offset=a-start
            series[name]=Series(s.spec,s.rows[offset:],{k:v[offset:] for k,v in s.signals.items()},s.carry[offset:])
        return simulate_multiframe(series,initial=initial,limits=limits)
    folds=[]
    for a in range(warmup+train,len(grid)-test+1,test):
        scores=[]
        for i,c in enumerate(candidates):
            r=evaluate(c,a-train,a); pf=r['profit_factor']
            eligible=not r['halted'] and r['max_dd']<=limits.drawdown and r['return_pct']>0 and len(r['trades'])>=min_trades and (pf is None or pf>=D('1.5'))
            scores.append(dict(index=i,eligible=eligible,return_pct=r['return_pct'],max_dd=r['max_dd'],profit_factor=pf,trade_count=len(r['trades'])))
        best=max((s for s in scores if s['eligible']),key=lambda s:(s['return_pct'],-s['max_dd'],-s['index']),default=None)
        folds.append(dict(train_start=grid[a-train],test_start=grid[a],test_end_exclusive=grid[a+test-1]+step,scores=scores,selected=best['index'] if best else None,out_of_sample=evaluate(candidates[best['index']],a,a+test) if best else None))
    return dict(mode='independent_portfolio_folds',conditional_costs=True,holdout_start=holdout_start,initial=initial,folds=folds)
