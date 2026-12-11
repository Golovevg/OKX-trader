"""Offline single-instrument simulator. No exchange execution. Linear USDT exposure."""
from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import mean, stdev
from okx_data import validate, BARS

@dataclass(frozen=True)
class Config:
    market: str
    fee: float
    slippage: float
    initial: float = 100.0
    risk: float = .005
    leverage: float = 3.0
    max_dd: float = .15
    conditional_costs: bool = False
    volume_participation: float = 1.0


def simulate(rows, signals, bar, cfg, carry):
    """carry: per-bar signed funding rate (swap) or nonnegative borrowing rate
    (margin), applied at close to surviving exposure. Explicit zero required.
    Rates are scenario inputs, not inferred exchange data. One position only.
    """
    rows=list(rows); signals=list(signals); carry=list(carry)
    if len(rows)<2 or len(rows)!=len(signals) or len(rows)!=len(carry): raise ValueError('unaligned inputs')
    if cfg.market not in ('swap','margin') or not all(isfinite(x) for x in (cfg.fee,cfg.slippage,cfg.initial,cfg.risk,cfg.leverage,cfg.max_dd)) or not (0<=cfg.fee<1 and 0<=cfg.slippage<1 and cfg.initial>0 and 0<cfg.risk<=.02 and 1<=cfg.leverage<=10 and 0<cfg.max_dd<=.15): raise ValueError('invalid configuration')
    if not isfinite(cfg.volume_participation) or not 0<cfg.volume_participation<=1: raise ValueError('invalid volume participation')
    step=BARS[bar]; start=int(rows[0][0]); end=int(rows[-1][0])+step
    if not validate(rows,bar,start,end)['complete']: raise ValueError('missing bars')
    for r,s,k in zip(rows,signals,carry):
        if type(s.ts) is not int or type(s.target) is not int or s.ts!=int(r[0]) or s.target not in (-1,0,1) or (s.target and (s.stop_distance is None or not isfinite(s.stop_distance) or s.stop_distance<=0)): raise ValueError('invalid signal')
        if not isfinite(k) or (cfg.market=='margin' and k<0): raise ValueError('invalid carry')
    cash=peak=cfg.initial; dd=0.; pos=None; halted=False; blocked=0; trades=[]; exit_fills=[]; curve=[]
    fees=slip=fin=0.
    liquidity=0.; exit_pending=None
    def equity(price): return cash+(pos['q']*pos['d']*(price-pos['entry']) if pos else 0)
    def close(price,ts,reason):
        nonlocal cash,pos,fees,slip,liquidity,exit_pending
        p=pos; q=min(p['q'],liquidity)
        exit_pending=exit_pending or reason
        if q<=0: return
        fraction=q/p['q']; entry_fee=p['fee']*fraction; carry_cost=p['carry']*fraction
        fill=price*(1-p['d']*cfg.slippage); fee=q*fill*cfg.fee
        pnl=q*p['d']*(fill-p['entry']); cash+=pnl-fee; fees+=fee; slip+=q*abs(fill-price)
        net=pnl-fee-entry_fee-carry_cost
        exit_fills.append(dict(direction=p['d'],entry_ts=p['ts'],exit_ts=ts,entry=p['entry'],exit=fill,quantity=q,net=net,reason=exit_pending))
        p['closed_qty']+=q; p['exit_value']+=q*fill; p['realized_net']+=net
        liquidity=max(0.,liquidity-q)
        if q==p['q']:
            trades.append(dict(direction=p['d'],entry_ts=p['ts'],exit_ts=ts,entry=p['entry'],exit=p['exit_value']/p['closed_qty'],quantity=p['closed_qty'],net=p['realized_net'],reason=exit_pending))
            pos=None; exit_pending=None
        else:
            p['q']-=q; p['fee']-=entry_fee; p['carry']-=carry_cost; p['borrow']*=1-fraction
    def mark(price):
        nonlocal peak,dd,halted
        e=equity(price); peak=max(peak,e); dd=max(dd,1-e/peak)
        if dd>=cfg.max_dd: halted=True
    for i,r in enumerate(rows):
        ts=int(r[0]); o,h,l,c=map(float,r[1:5]); s=signals[i-1] if i else None
        previous_volume=float(rows[i-1][6 if cfg.market=='swap' else 5]) if i else 0.
        if not isfinite(previous_volume) or previous_volume<0: raise ValueError('invalid volume')
        liquidity=previous_volume*cfg.volume_participation
        if pos and exit_pending: close(o,ts,exit_pending)
        if pos and not exit_pending and ((pos['d']==1 and o<=pos['stop']) or (pos['d']==-1 and o>=pos['stop'])):
            blocked=pos['d']; close(o,ts,'gap_stop')
        mark(o)
        if pos and not exit_pending and (halted or (s and s.target!=pos['d'])): close(o,ts,'drawdown' if halted else 'signal')
        if s and s.target!=blocked: blocked=0
        if not pos and not halted and s and s.target and s.target!=blocked and cash>0:
            d=s.target; fill=o*(1+d*cfg.slippage); dist=s.stop_distance; stop=fill-d*dist
            if stop>0:
                stopfill=stop*(1-d*cfg.slippage)
                unitrisk=dist+abs(stopfill-stop)+cfg.fee*(fill+stopfill)
                q=min(cash*cfg.risk/unitrisk,cash/(fill*(1/cfg.leverage+cfg.fee)))
                # Previous completed candle is the only volume known at entry.
                # For linear swaps volCcy is base currency; for margin vol is base.
                # This is an upper bound proxy, not a liquidity guarantee.
                q=min(q,liquidity)
                if q>0:
                    liquidity=max(0.,liquidity-q)
                    fee=q*fill*cfg.fee; cash-=fee; fees+=fee; slip+=q*abs(fill-o)
                    pos=dict(d=d,q=q,entry=fill,stop=stop,ts=ts,fee=fee,carry=0.,closed_qty=0.,exit_value=0.,realized_net=0.,borrow=max(0,q*fill-q*fill/cfg.leverage))
        if pos:
            d=pos['d']; stop=pos['stop']; adverse=l if d==1 else h
            if not exit_pending and ((d==1 and l<=stop) or (d==-1 and h>=stop)):
                blocked=d; close(stop,ts,'stop')
            if pos:
                mark(adverse)
                if halted and not exit_pending: close(adverse,ts,'drawdown_intrabar')
        if pos:
            cost=pos['q']*c*pos['d']*carry[i] if cfg.market=='swap' else (pos['borrow'] if pos['d']==1 else pos['q']*c)*carry[i]
            cash-=cost; fin+=cost; pos['carry']+=cost
        mark(c)
        if pos and (halted or i==len(rows)-1): close(c,ts,'drawdown' if halted else 'end')
        mark(c); curve.append((ts,equity(c)))
    wins=sum(t['net'] for t in trades if t['net']>0); losses=-sum(t['net'] for t in trades if t['net']<0)
    final=equity(float(rows[-1][4]))
    return dict(final=final,return_pct=100*(final/cfg.initial-1),max_dd=dd,halted=halted,fees=fees,slippage=slip,carry=fin,trades=trades,exit_fills=exit_fills,equity=curve,profit_factor=wins/losses if losses else None,win_rate=sum(t['net']>0 for t in trades)/len(trades) if trades else None,conditional_costs=cfg.conditional_costs,entry_volume_model='previous_closed_bar_base_volume_upper_bound',exit_liquidity_modeled=True,volume_participation=cfg.volume_participation,open_quantity=pos['q'] if pos else 0.,unclosed_position=pos is not None,liquidity_model='shared_previous_bar_volume_proxy_not_order_book')
