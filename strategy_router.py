"""Offline closed-bar scanner. Explicit quote events; no exchange access."""
from dataclasses import dataclass, field
from decimal import Decimal as D
from strategies import signals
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
    def __init__(self, runtime, rules):
        self.runtime = runtime
        self.rules = tuple(rules)
        self.seen = set()
        self.audit = []
        keys = [(r.instrument,r.strategy,r.interval_ms) for r in self.rules]
        if len(set(keys)) != len(keys) or any(type(r.interval_ms) is not int or r.interval_ms <= 0 or not positive(r.reward) for r in self.rules):
            raise ValueError('invalid rules')

    def scan(self, histories, quotes, now):
        candidates = {}
        for r in self.rules:
            rows = histories.get((r.instrument,r.interval_ms), [])
            q = quotes.get(r.instrument)
            if not rows or q is None: continue
            if not 0 <= now-q.timestamp <= self.runtime.risk.limits.max_age_ms or not positive(q.bid) or not positive(q.ask) or q.bid > q.ask: continue
            # Bar timestamp is opening time; never inspect a future/unclosed bar.
            closed = [x for x in rows if int(x[0])+r.interval_ms <= now]
            if not closed: continue
            s = signals(closed,r.strategy,**r.parameters)[-1]
            end = s.ts+r.interval_ms
            if not end <= q.timestamp or now-end >= r.interval_ms: continue
            if any(int(b[0])-int(a[0]) != r.interval_ms for a,b in zip(closed,closed[1:])): continue
            key = (r.instrument,r.strategy,r.interval_ms,s.ts)
            if key in self.seen or not s.target or s.stop_distance is None: continue
            candidates.setdefault(r.instrument,[]).append((r,s,q,key))
        selected = []
        for instrument, items in candidates.items():
            if len({s.target for r,s,q,k in items}) != 1:
                self.audit.append((instrument,'conflict')); continue
            selected.append(min(items,key=lambda x:(-x[0].priority,x[0].strategy,x[0].interval_ms)))
        for r,s,q,key in sorted(selected,key=lambda x:(-x[0].priority,x[0].instrument)):
            price = q.ask if s.target == 1 else q.bid
            distance = D(str(s.stop_distance))
            stop = price-s.target*distance
            target = price+s.target*distance*r.reward
            if not positive(stop) or not positive(target): continue
            order_id = ':'.join(map(str,key))
            request = Request(order_id,r.instrument,q.group,s.target,price,stop,q.lot_step,q.min_lots,q.base_per_lot,q.leverage,self.runtime.sim.fee,D(0),q.timestamp)
            decision = self.runtime.submit(request,target,now)
            self.audit.append((order_id,decision.reason))
            if decision.accepted: self.seen.add(key)
        return list(self.audit)
