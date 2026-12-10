"""Offline closed-bar scanner. Explicit quote events; no exchange access."""
from dataclasses import dataclass, field
from types import MappingProxyType
from decimal import Decimal as D
from strategies import StrategyState,required_bars
from risk_engine import Request
from execution_sim import positive

@dataclass(frozen=True)
class Rule:
    instrument: str
    strategy: str
    interval_ms: int
    priority: int = 0
    parameters: dict = field(default_factory=dict)
    reward: D = D(2)

    def __post_init__(self):
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))

@dataclass(frozen=True)
class Quote:
    timestamp: int
    bid: D
    ask: D
    group: str
    lot_step: D
    min_lots: D
    base_per_lot: D
    leverage: D

class Scanner:
    MAX_HISTORY_ROWS = 10000
    def __init__(self, runtime, rules):
        self.runtime = runtime
        self.rules = tuple(rules)
        self.seen = set()
        self.audit = []
        self.history_cache = {}
        self.states = {}
        keys = [(r.instrument,r.strategy,r.interval_ms) for r in self.rules]
        self.minimum={(r.instrument,r.strategy,r.interval_ms):required_bars(r.strategy,**r.parameters) for r in self.rules}
        if len(set(keys)) != len(keys) or any(type(r.interval_ms) is not int or r.interval_ms <= 0 or not positive(r.reward) for r in self.rules):
            raise ValueError('invalid rules')

    def scan(self, histories, quotes, now):
        # Old bar keys cannot become eligible again under the freshness gate.
        self.seen={k for k in self.seen if now-k[3]<2*k[2]}
        candidates = {}
        for r in self.rules:
            rows = histories.get((r.instrument,r.interval_ms), [])
            q = quotes.get(r.instrument)
            if not rows or q is None: continue
            if not 0 <= now-q.timestamp <= self.runtime.risk.limits.max_age_ms or not positive(q.bid) or not positive(q.ask) or q.bid > q.ask: continue
            # Bar timestamp is opening time; never inspect a future/unclosed bar.
            closed = [x for x in rows if int(x[0])+r.interval_ms <= now]
            if not closed: continue
            stream=(r.instrument,r.strategy,r.interval_ms)
            previous=self.history_cache.get(stream,[])
            incoming={int(x[0]):tuple(x) for x in closed}
            if len(incoming)!=len(closed) or any(str(x[8])!='1' for x in closed):
                raise ValueError('invalid closed history')
            ordered=[x for _,x in sorted(incoming.items())]
            if any(int(b[0])-int(a[0]) != r.interval_ms for a,b in zip(ordered,ordered[1:])):
                raise ValueError('history continuity lost')
            if len(ordered)>self.MAX_HISTORY_ROWS:
                raise ValueError('strategy history capacity exceeded; reconciliation required')
            state=self.states.get(stream)
            if state is None:
                state=StrategyState(r.strategy,**r.parameters)
            if previous:
                last=state.prev_ts
                if max(incoming)<last or min(incoming)>last+r.interval_ms:
                    raise ValueError('history continuity lost')
                for x in previous:
                    t=int(x[0])
                    if t in incoming and tuple(x)!=incoming[t]:
                        raise ValueError('closed candle revised')
                ordered_new=[x for x in ordered if int(x[0])>last]
            else:
                ordered_new=ordered
            for x in ordered_new:
                state.push(x)
            self.states[stream]=state
            self.history_cache[stream]=ordered
            if state.count<self.minimum[stream]:continue
            s=state.last
            end = s.ts+r.interval_ms
            if not end <= q.timestamp or now-end >= r.interval_ms: continue
            key = (r.instrument,r.strategy,r.interval_ms,s.ts)
            if s.target and s.stop_distance is None: continue
            candidates.setdefault(r.instrument,[]).append((r,s,q,key))
        selected = []
        for instrument, items in candidates.items():
            if len(items) != sum(r.instrument == instrument for r in self.rules): continue
            from portfolio import consensus
            side, distance = consensus([s for r,s,q,k in items])
            active = [x for x in items if x[1].target == side]
            if hasattr(self.runtime, 'apply_signal') and self.runtime.apply_signal(instrument, side, now):
                self.seen.update(k for r,s,q,k in items)
                continue
            if not side: continue
            r,s,q,key = min(active,key=lambda x:(-x[0].priority,x[0].strategy,x[0].interval_ms))
            if any(k in self.seen for _,_,_,k in items): continue
            from dataclasses import replace
            selected.append((r,replace(s,stop_distance=distance),q,key))
        for r,s,q,key in sorted(selected,key=lambda x:(-x[0].priority,x[0].instrument)):
            price = q.ask if s.target == 1 else q.bid
            distance = D(str(s.stop_distance))
            stop = price-s.target*distance
            target = price+s.target*distance*r.reward
            if not positive(stop) or not positive(target): continue
            order_id = ':'.join(map(str,key))
            # Observed spread is a conservative scenario allowance, not a
            # measured market-impact estimate. Do not silently budget zero.
            slippage = (q.ask-q.bid)/q.bid
            if slippage >= 1: continue
            request = Request(order_id,r.instrument,q.group,s.target,price,stop,q.lot_step,q.min_lots,q.base_per_lot,q.leverage,self.runtime.sim.fee,slippage,q.timestamp)
            decision = self.runtime.submit(request,target,now)
            self.audit.append((order_id,decision.reason))
            if len(self.audit)>1000:del self.audit[:-1000]
            if decision.accepted: self.seen.update(k for _,_,_,k in candidates[r.instrument])
        return list(self.audit)
