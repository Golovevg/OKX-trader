"""Independent parity oracle: pre-incremental kernel retained for regression only."""
import unittest
from math import isfinite
from random import Random
from strategies import Signal,signals,StrategyState
from test_strategies import rows

def legacy_signals(rows, strategy, *, fast=50, slow=200, entry=20, exit=10, lookback=60, atr_n=14, atr_mult=2.0):
    if strategy not in ('donchian','ema_trend','pullback','momentum'):
        raise ValueError('unknown strategy')
    if not all(type(x) is int and x>0 for x in (fast,slow,entry,exit,lookback,atr_n)) or fast>=slow or exit>entry or not isfinite(atr_mult) or atr_mult<=0:
        raise ValueError('invalid parameters')
    highs=[]; lows=[]; closes=[]; tr=[]; out=[]
    ef=es=atr=None; pos=0; prev_ts=None; prev_ef=None
    for row in rows:
        if str(row[8])!='1': raise ValueError('unclosed bar')
        t=int(row[0]); o,h,l,c=map(float,row[1:5])
        if (prev_ts is not None and t<=prev_ts) or not all(isfinite(x) for x in (o,h,l,c)) or not 0<l<=min(o,c)<=max(o,c)<=h:
            raise ValueError('invalid or unordered bar')
        pc=closes[-1] if closes else c
        tr.append(max(h-l,abs(h-pc),abs(l-pc)))
        if len(tr)==atr_n: atr=sum(tr)/atr_n
        elif len(tr)>atr_n: atr=(atr*(atr_n-1)+tr[-1])/atr_n
        prev_ef=ef
        ef=c if ef is None else ef+2/(fast+1)*(c-ef)
        es=c if es is None else es+2/(slow+1)*(c-es)
        n=len(closes); distance=None
        if atr is not None and atr>0:
            distance=atr_mult*atr
            if strategy=='donchian' and n>=entry:
                if c>max(highs[-entry:]): pos=1
                elif c<min(lows[-entry:]): pos=-1
                elif pos==1 and c<min(lows[-exit:]): pos=0
                elif pos==-1 and c>max(highs[-exit:]): pos=0
            elif strategy=='ema_trend' and n>=slow-1:
                pos=(ef>es)-(ef<es)
            elif strategy=='momentum' and n>=lookback:
                pos=(c>closes[-lookback])-(c<closes[-lookback])
            elif strategy=='pullback' and n>=slow-1:
                if pos==1 and (ef<=es or c<ef): pos=0
                elif pos==-1 and (ef>=es or c>ef): pos=0
                if pos==0 and prev_ef is not None:
                    if ef>es and pc<=prev_ef and c>ef and c>pc: pos=1
                    elif ef<es and pc>=prev_ef and c<ef and c<pc: pos=-1
                if pos==1: distance=max(distance,c-min(lows[-exit:]+[l]))
                elif pos==-1: distance=max(distance,max(highs[-exit:]+[h])-c)
        else: pos=0
        out.append(Signal(t,pos,distance if pos else None))
        highs.append(h); lows.append(l); closes.append(c); prev_ts=t
    return out


class IncrementalParity(unittest.TestCase):
    def test_exact_legacy_parity(self):
        rng=Random(42)
        prices=[100]
        for i in range(1499):
            prices.append(max(10,prices[-1]+rng.uniform(-3,3)))
        histories=[rows(prices),rows([100]*400),rows([100+i*.2 for i in range(400)]),rows([200-i*.2 for i in range(400)])]
        for history in histories:
            for name in ('donchian','ema_trend','pullback','momentum'):
                for params in ({},dict(fast=3,slow=8,entry=4,exit=2,lookback=4,atr_n=3)):
                    with self.subTest(name=name,params=params,length=len(history)):
                        self.assertEqual(signals(history,name,**params),legacy_signals(history,name,**params))
    def test_bounded_state(self):
        state=StrategyState('momentum',lookback=4,atr_n=3)
        for row in rows([100+i*.1 for i in range(1000)]):state.push(row)
        self.assertEqual(state.count,1000)
        self.assertLessEqual(len(state.closes),4)
        self.assertLessEqual(len(state.highs),20)
        self.assertEqual(state.tr,[])
