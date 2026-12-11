"""Offline rolling portfolio selection. Compounded out-of-sample folds, no final holdout access."""
from dataclasses import dataclass
from decimal import Decimal as D
from multiframe import build_series
from portfolio_v3 import simulate_portfolio
from statistics import stdev, mean
from math import sqrt

def daily_sharpe(curve, initial, step=300000):
    # Only complete UTC days; close-to-close returns, zero risk-free rate.
    days={}
    for t,e in curve:
        days.setdefault(t//86400000, []).append((t,e))
    returns=[]; previous=None; previous_day=None
    if curve and curve[0][0]%86400000==0:
        previous=D(str(initial));previous_day=curve[0][0]//86400000-1
    for day, rows in sorted(days.items()):
        if [t for t,e in rows]!=list(range(day*86400000,(day+1)*86400000,step)):
            previous=None; continue
        end=rows[-1][1]
        if previous is not None and previous_day==day-1 and previous>0:
            returns.append(float(end/previous-1))
        previous=end; previous_day=day
    if len(returns)<2 or stdev(returns)==0: return None
    return mean(returns)/stdev(returns)*sqrt(365)

from portfolio import Series, dec
from risk_engine import Limits
from okx_data import BARS, validate, epoch_ms

@dataclass(frozen=True)
class History:
    spec: object
    rows: list
    carry: list

def run(histories, candidates, *, train, test, warmup, holdout_start, min_trades=3, limits=Limits(), initial=D('100'), min_sharpe=1.0, progress=None):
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
    def evaluate(c,a,b,capital=initial,peak=None):
        start=max(0,a-warmup); series={}
        for name,h in usable.items():
            s=build_series(h.spec,h.rows[start:b],h.carry[start:b],c)
            offset=a-start
            series[name]=Series(s.spec,s.rows[offset:],{k:v[offset:] for k,v in s.signals.items()},s.carry[offset:])
        return simulate_portfolio(series,'5m',initial=capital,limits=limits,prior_peak=peak)
    folds=[]; capital=dec(initial); peak=capital; dd=D(0); halted=False; curve=[]
    windows=range(warmup+train,len(grid)-test+1,test)
    total=len(windows)*(len(candidates)+1);done=0
    for a in windows:
        scores=[]
        for i,c in enumerate(candidates):
            if progress:progress(done,total,'training')
            r=evaluate(c,a-train,a); pf=r['profit_factor']
            sharpe=daily_sharpe(r['equity'],initial)
            eligible=(min_sharpe is None or (sharpe is not None and sharpe>=min_sharpe)) and not r['halted'] and not r['unclosed_positions'] and r['max_dd']<=limits.drawdown and r['return_pct']>0 and len(r['trades'])>=min_trades and (pf is None or pf>=D('1.5'))
            scores.append(dict(sharpe=sharpe,index=i,eligible=eligible,return_pct=r['return_pct'],max_dd=r['max_dd'],profit_factor=pf,trade_count=len(r['trades'])))
            done+=1
        if progress:progress(done,total,'validation')
        best=max((s for s in scores if s['eligible']),key=lambda s:(s['return_pct'],-s['max_dd'],-s['index']),default=None)
        result=evaluate(candidates[best['index']],a,a+test,capital,peak) if best and not halted else None
        if result is not None:
            capital=result['final']; peak=result['peak']; dd=max(dd,result['max_dd']); halted=result['halted'] or bool(result['unclosed_positions']); curve.extend(result['equity'])
        else:
            curve.extend((t,capital) for t in grid[a:a+test])
        done+=1
        folds.append(dict(train_start=grid[a-train],test_start=grid[a],test_end_exclusive=grid[a+test-1]+step,scores=scores,selected=best['index'] if result is not None else None,out_of_sample=result))
    # A fold with residual exposure cannot be compounded as cash. Stop the
    # scenario at that boundary rather than inventing a liquidation.
    if halted and any(f['out_of_sample'] and f['out_of_sample']['unclosed_positions'] for f in folds):
        raise ValueError('unclosed portfolio at fold boundary; liquidity insufficient')
    if progress:progress(total,total,'saving')
    trades=[t for f in folds if f['out_of_sample'] is not None for t in f['out_of_sample']['trades']]
    wins=sum((t['net'] for t in trades if t['net']>0),D(0))
    loss=-sum((t['net'] for t in trades if t['net']<0),D(0))
    sharpe=daily_sharpe(curve,initial)
    qualification=bool(len(trades)>=200 and loss>0 and wins/loss>=D('1.5') and sharpe is not None and sharpe>=1 and capital>initial and not halted and dd<=limits.drawdown)
    return dict(validation_trade_count=len(trades),validation_sample_sufficient=len(trades)>=200,validation_qualified=qualification,validation_profit_factor=wins/loss if loss else None,mode='compounded_portfolio_folds',final=capital,peak=peak,max_dd=dd,halted=halted,equity=curve,sharpe=daily_sharpe(curve,initial),conditional_costs=True,holdout_start=holdout_start,initial=initial,folds=folds)
