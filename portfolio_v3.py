"""Offline synchronized-bar portfolio research simulator. No exchange execution.
All instruments use one bar interval and exactly the same timestamp grid.
Contract units and carry are explicit scenario inputs, not exchange facts.
"""
from dataclasses import dataclass
from margin_accounting import open_position
from decimal import Decimal as D, ROUND_FLOOR
from math import isfinite
from collections import Counter
from okx_data import validate, BARS
from strategies import Signal
from risk_engine import RiskEngine, Limits, Snapshot, Exposure, Request


def dec(x):
    z = D(str(x))
    if not z.is_finite():
        raise ValueError('nonfinite number')
    return z


@dataclass(frozen=True)
class Instrument:
    market: str
    group: str
    lot_step: D
    min_lots: D
    base_per_lot: D
    fee: D
    slippage: D
    leverage: D
    maintenance_rate: D | None = None
    expires_ms: int | None = None


@dataclass(frozen=True)
class Series:
    spec: Instrument
    rows: list
    signals: dict  # strategy name -> sequence of Signal
    carry: list  # explicit signed swap or nonnegative margin rate per bar


def consensus(signals):
    """Disagreeing nonzero targets mean flat; otherwise widest active stop."""
    active = [s for s in signals if s.target]
    directions = {s.target for s in active}
    if len(directions) != 1:
        return 0, None
    return active[0].target, max(dec(s.stop_distance) for s in active)


def simulate_portfolio(series, bar, *, initial=D('100'), limits=Limits(), prior_peak=None, funding_adverse_multiplier=D(1), volume_participation=D(1)):
    """Deterministic, sorted-instrument order; exits precede new entries.
    Drawdown stress uses simultaneous adverse extremes of surviving positions.
    Swap funding at bar open uses candle open as an explicit mark-price proxy. Margin interest accrues in debt currency for a full exposed bar; open-time exits incur no new bar charge. Interest is valued at the current mark and converted at unwind. Optional explicit isolated maintenance stress model; no exchange liquidation price or settlement guarantee.
    Returns Decimal monetary values. Only synthetic tests establish correctness.
    """
    volume_participation=dec(volume_participation)
    if not 0<volume_participation<=1: raise ValueError('invalid volume participation')
    funding_adverse_multiplier=dec(funding_adverse_multiplier)
    if funding_adverse_multiplier<1:raise ValueError('Invalid adverse funding multiplier')
    initial = dec(initial)
    if not series or initial <= 0 or bar not in BARS:
        raise ValueError('invalid portfolio')
    names = sorted(series)
    grid = None
    targets = {}
    prices = {}
    carries = {}
    volumes = {}
    for name in names:
        item = series[name]
        spec = item.spec
        if not name or not spec.group or spec.market not in ('swap', 'margin', 'spot', 'futures'):
            raise ValueError('invalid instrument')
        numbers = (spec.lot_step,spec.min_lots,spec.base_per_lot,spec.fee,spec.slippage,spec.leverage)
        if any(not isinstance(x,D) or not x.is_finite() for x in numbers) or min(numbers[:3]) <= 0 or not (0 <= spec.fee < 1 and 0 <= spec.slippage < 1 and 1 <= spec.leverage <= limits.leverage):
            raise ValueError('invalid instrument specification')
        maintenance=getattr(spec,'maintenance_rate',None)
        expiry=getattr(spec,'expires_ms',None)
        if maintenance is not None and (not isinstance(maintenance,D) or not maintenance.is_finite() or not 0<=maintenance<1/spec.leverage or spec.market=='spot'):
            raise ValueError('Invalid maintenance scenario')
        if spec.market=='futures':
            if type(expiry) is not int or expiry<=0:raise ValueError('Explicit futures expiry required')
        elif expiry is not None:raise ValueError('Unexpected expiry')
        if spec.market=='spot' and (spec.leverage!=1 or spec.base_per_lot!=1):raise ValueError("Cash SPOT requires base units and leverage one")
        if len(item.rows) < 2 or not item.signals or len(item.carry) != len(item.rows):
            raise ValueError('missing inputs')
        ts = [int(r[0]) for r in item.rows]
        if not validate(item.rows, bar, ts[0], ts[-1]+BARS[bar])['complete']:
            raise ValueError('missing bars')
        if spec.market=='futures' and ts[-1]+BARS[bar]>=expiry:raise ValueError('Futures research must end before expiry; settlement not modeled')
        if grid is None:
            grid = ts
        elif grid != ts:
            raise ValueError('unaligned time grids')
        for seq in item.signals.values():
            if len(seq) != len(ts):
                raise ValueError('unaligned signals')
            for t,s in zip(ts,seq):
                if type(s.ts) is not int or type(s.target) is not int or s.ts != t or s.target not in (-1,0,1) or (s.target and (s.stop_distance is None or dec(s.stop_distance)<=0)):
                    raise ValueError('invalid signal')
        targets[name] = [consensus([seq[i] for seq in item.signals.values()]) for i in range(len(ts))]
        prices[name] = [tuple(dec(x) for x in r[1:5]) for r in item.rows]
        carries[name] = [dec(x) for x in item.carry]
        volumes[name]=[dec(r[6 if spec.market in ('swap','futures') else 5]) for r in item.rows]
        if min(volumes[name])<0: raise ValueError('negative volume')
        if spec.market in ('spot','futures') and any(carries[name]):raise ValueError('Unexpected carry for cash or dated futures')
        if spec.market=='spot':
            targets[name]=[(max(0,side),dist if side==1 else None) for side,dist in targets[name]]
        if spec.market == 'margin' and min(carries[name]) < 0:
            raise ValueError('negative borrowing rate')
    engine = RiskEngine(limits)
    cash = initial
    peak = initial if prior_peak is None else dec(prior_peak)
    if peak < initial: raise ValueError('prior peak below equity')
    max_dd = 1-initial/peak
    fees = slip = carry_total = D(0)
    positions = {}; blocked = {}; trades = []; exit_fills=[]; curve = []; rejected = Counter()
    liquidity={}; pending_exits={}
    def equity(marks):
        return cash + sum((p['margin_model'].mark(marks[k],D(0),D(0))['equity']-p['margin_model'].collateral+p['fee']) if 'margin_model' in p else p['q']*p['side']*(marks[k]-p['entry']) for k,p in positions.items())
    def mark(marks):
        nonlocal peak,max_dd
        e = equity(marks)
        peak = max(peak,e)
        max_dd = max(max_dd,1-e/peak)
        if max_dd >= limits.drawdown:
            engine.halted = True
        return e
    def close(k,price,ts,reason):
        nonlocal cash,fees,slip,carry_total
        p=positions[k]; sp=series[k].spec
        pending_exits.setdefault(k,reason)
        # Borrowed base interest also consumes buy-side liquidity on a short.
        model=p.get('margin_model')
        needed=p['q'] if model is None or p['side']==1 else model.base_debt+model.base_interest
        step=sp.lot_step*sp.base_per_lot
        q=p['q'] if liquidity[k]>=needed else min(p['q'],(liquidity[k]*p['q']/needed/step).to_integral_value(rounding=ROUND_FLOOR)*step)
        if q<=0: return
        fraction=q/p['q']; entry_fee=p['fee']*fraction; carry_cost=p['carry']*fraction
        fill=price*(1-p['side']*sp.slippage)
        fee=q*fill*sp.fee; pnl=q*p['side']*(fill-p['entry'])
        if model is not None:
            from dataclasses import replace
            fields=('qty','collateral','base_debt','quote_debt','base_interest','quote_interest','base_assets','quote_assets','entry_fee')
            part=replace(model,**{k:getattr(model,k)*fraction for k in fields})
            settled=part.settle(fill,sp.fee)
            fee=part.mark(fill,sp.fee,D(0))['exit_fee']
            carry_cost=part.base_interest*fill+part.quote_interest
            cash+=settled['pnl']+entry_fee
            carry_total+=carry_cost
            if q<p['q']:
                p['margin_model']=replace(model,**{k:getattr(model,k)-getattr(part,k) for k in fields})
        else: cash+=pnl-fee
        fees+=fee; slip+=q*abs(fill-price)
        net=pnl-fee-entry_fee-carry_cost
        exit_fills.append(dict(instrument=k,side=p['side'],entry_ts=p['ts'],exit_ts=ts,entry=p['entry'],exit=fill,quantity=q,net=net,reason=pending_exits[k]))
        p['closed_qty']+=q; p['exit_value']+=q*fill; p['realized_net']+=net
        liquidity[k]=max(D(0),liquidity[k]-needed*fraction)
        if q==p['q']:
            trades.append(dict(instrument=k,side=p['side'],entry_ts=p['ts'],exit_ts=ts,entry=p['entry'],exit=p['exit_value']/p['closed_qty'],quantity=p['closed_qty'],net=p['realized_net'],reason=pending_exits[k]))
            del positions[k]; del pending_exits[k]
        else:
            p['q']-=q; p['fee']-=entry_fee
            if model is None: p['carry']-=carry_cost
            p['borrow']*=1-fraction
    def breached(k,price):
        p=positions[k];sp=series[k].spec
        rate=getattr(sp,'maintenance_rate',None)
        if rate is None:return False
        exit_price=price*(1-p['side']*sp.slippage)
        if 'margin_model' in p:
            model=p['margin_model']
            return model.mark(exit_price,sp.fee,rate)['maintenance_breach']
        collateral=p['q']*p['entry']/sp.leverage
        equity=collateral+p['q']*p['side']*(exit_price-p['entry'])-p['carry']
        return equity<=p['q']*exit_price*(rate+sp.fee)
    def flatten(marks,ts,reason):
        for k in sorted(positions):
            close(k,marks[k],ts,reason)
        mark(marks)
    def exposures(marks):
        out=[]
        for k,p in positions.items():
            sp=series[k].spec; m=marks[k]
            stopfill=p['stop']*(1-p['side']*sp.slippage)
            # Residual loss measured from marked equity, not original entry.
            risk=max(D(0),p['q']*(p['side']*(m-stopfill)+stopfill*sp.fee))
            out.append(Exposure(p['id'],k,sp.group,risk,p['q']*m,p['q']*m/sp.leverage))
        return tuple(out)
    for i,ts in enumerate(grid):
        op={k:prices[k][i][0] for k in names}
        cl={k:prices[k][i][3] for k in names}
        liquidity={k:volumes[k][i-1]*volume_participation if i else D(0) for k in names}
        # Funding event precedes simulated executions at the same timestamp.
        for k,p in positions.items():
            if series[k].spec.market == 'swap':
                cost=p['q']*op[k]*p['side']*carries[k][i]
                if cost>0:cost*=funding_adverse_multiplier
                cash-=cost; carry_total+=cost; p['carry']+=cost
        # Observe gaps before exits, including equity loss before stop execution.
        mark(op)
        for k in sorted(positions):
            p=positions[k]
            if breached(k,op[k]):
                close(k,op[k],ts,'maintenance_gap');engine.halted=True
            elif k in pending_exits:
                close(k,op[k],ts,pending_exits[k])
            elif p['side']*(op[k]-p['stop']) <= 0:
                blocked[k]=p['side']; close(k,op[k],ts,'gap_stop')
        mark(op)
        if engine.halted:
            flatten(op,ts,'drawdown')
        if i and not engine.halted:
            for k in sorted(positions):
                if k not in pending_exits and targets[k][i-1][0]!=positions[k]['side']:
                    close(k,op[k],ts,'signal')
            mark(op)
            for k in names:
                if engine.halted: break
                side,dist=targets[k][i-1]
                if side!=blocked.get(k): blocked.pop(k,None)
                if not side or k in positions or side==blocked.get(k): continue
                sp=series[k].spec; price=op[k]; stop=price-side*dist
                if stop<=0:
                    rejected['invalid_stop']+=1; continue
                exp=exposures(op); e=mark(op)
                if engine.halted: break
                snapshot=Snapshot(e,peak,max(D(0),e-sum(x.margin for x in exp)),ts,True,True,True,exp)
                oid=f'{k}:{ts}'
                req=Request(oid,k,sp.group,side,price,stop,sp.lot_step,sp.min_lots,sp.base_per_lot,sp.leverage,sp.fee,sp.slippage,ts)
                decision=engine.reserve(snapshot,req,ts)
                if not decision.accepted:
                    rejected[decision.reason]+=1; continue
                lots=min(decision.lots,(liquidity[k]/sp.base_per_lot/sp.lot_step).to_integral_value(rounding=ROUND_FLOOR)*sp.lot_step)
                if lots<sp.min_lots:
                    engine.resolve(oid,exchange_confirmed=True); rejected['insufficient_liquidity']+=1; continue
                q=lots*sp.base_per_lot; fill=price*(1+side*sp.slippage); fee=q*fill*sp.fee
                rate=getattr(sp,'maintenance_rate',None)
                if rate is not None and (D(1)/sp.leverage<=rate+sp.fee):
                    engine.resolve(oid,exchange_confirmed=True);rejected['maintenance_entry']+=1;continue
                liquidity[k]-=q
                cash-=fee; fees+=fee; slip+=q*abs(fill-price)
                positions[k]=dict(id=oid,side=side,q=q,entry=fill,stop=stop,ts=ts,fee=fee,carry=D(0),closed_qty=D(0),exit_value=D(0),realized_net=D(0),borrow=q*fill*(1-1/sp.leverage))
                if sp.market=='margin':
                    positions[k]['margin_model']=open_position(side,q,fill,sp.leverage,sp.fee)
                engine.resolve(oid,exchange_confirmed=True) # synthetic synchronous fill only
                mark(op)
            if engine.halted: flatten(op,ts,'drawdown')
        # Conservative scenario: charge a full bar of borrowing to any
        # margin position exposed during this bar, before intrabar stops.
        for k,p in positions.items():
            sp=series[k].spec
            if sp.market=='margin':
                rate=carries[k][i]
                p['margin_model']=p['margin_model'].accrue(rate,rate)
        for k in sorted(positions):
            p=positions[k]; _,h,l,_=prices[k][i]
            adverse_price=l if p['side']==1 else h
            if breached(k,adverse_price):
                close(k,adverse_price,ts,'maintenance_stress');engine.halted=True
            elif k not in pending_exits and ((p['side']==1 and l<=p['stop']) or (p['side']==-1 and h>=p['stop'])):
                blocked[k]=p['side']; close(k,p['stop'],ts,'stop')
        adverse={k:(prices[k][i][2] if positions[k]['side']==1 else prices[k][i][1]) if k in positions else cl[k] for k in names}
        mark(adverse)
        if engine.halted: flatten(adverse,ts,'drawdown_stress')
        mark(cl)
        if engine.halted or i==len(grid)-1:
            flatten(cl,ts,'drawdown' if engine.halted else 'end')
        curve.append((ts,mark(cl)))
    wins=sum((t['net'] for t in trades if t['net']>0),D(0))
    losses=-sum((t['net'] for t in trades if t['net']<0),D(0))
    final=equity(cl)
    return dict(peak=peak,final=final,return_pct=100*(final/initial-1),unclosed_positions={k:p['q']*p['side'] for k,p in positions.items()},volume_participation=volume_participation,liquidity_model='shared_previous_bar_volume_proxy_not_order_book',max_dd=max_dd,halted=engine.halted,fees=fees,slippage=slip,carry=carry_total,trades=trades,exit_fills=exit_fills,equity=curve,rejected=dict(rejected),profit_factor=wins/losses if losses else None,win_rate=D(sum(t['net']>0 for t in trades))/len(trades) if trades else None,conditional_costs=True,maintenance_mode='explicit_scenario' if all(getattr(s.spec,'maintenance_rate',None) is not None or s.spec.market=='spot' for s in series.values()) else 'incomplete',funding_price_proxy='bar_open',funding_order='before_execution')
