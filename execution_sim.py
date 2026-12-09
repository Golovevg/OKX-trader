"""Deterministic local order lifecycle simulator; no network or exchange access."""
from dataclasses import dataclass, replace
from decimal import Decimal as D


def positive(x):
    return isinstance(x,D) and x.is_finite() and x>0

@dataclass(frozen=True)
class Order:
    id: str
    instrument: str
    side: int
    quantity: D
    submitted_ms: int
    limit: D | None = None
    filled: D = D(0)
    status: str = 'open'

@dataclass(frozen=True)
class Fill:
    order_id: str
    quantity: D
    price: D
    fee: D
    timestamp_ms: int

class ExecutionSimulator:
    def __init__(self, fee=D('.0005'), latency_ms=0):
        if not isinstance(fee,D) or not fee.is_finite() or not 0<=fee<1 or type(latency_ms) is not int or latency_ms<0:
            raise ValueError('invalid settings')
        self.fee=fee; self.latency=latency_ms; self.orders={}; self.fills=[]; self.last={}; self.halted=False

    def submit(self, order):
        if self.halted: raise RuntimeError('halted')
        if not order.id or order.id in self.orders or not order.instrument or order.side not in (-1,1) or not positive(order.quantity) or (order.limit is not None and not positive(order.limit)) or type(order.submitted_ms) is not int or order.submitted_ms<0 or order.status!='open' or order.filled!=0:
            raise ValueError('invalid order')
        if order.submitted_ms < self.last.get(order.instrument,-1): raise ValueError('stale submission')
        self.orders[order.id]=order

    def cancel(self, order_id):
        o=self.orders[order_id]
        if o.status in ('open','partial'):
            self.orders[order_id]=replace(o,status='cancelled')
        return self.orders[order_id]

    def halt(self):
        self.halted=True
        for key in list(self.orders): self.cancel(key)

    def tick(self, instrument, timestamp_ms, bid, ask, available):
        if type(timestamp_ms) is not int or timestamp_ms<=self.last.get(instrument,-1) or not positive(bid) or not positive(ask) or bid>ask or not isinstance(available,D) or not available.is_finite() or available<0:
            raise ValueError('invalid market event')
        self.last[instrument]=timestamp_ms
        if self.halted: return []
        result=[]
        for o in sorted(self.orders.values(),key=lambda o:(o.submitted_ms,o.id)):
            if o.instrument!=instrument or o.status not in ('open','partial') or timestamp_ms<=o.submitted_ms or timestamp_ms<o.submitted_ms+self.latency: continue
            price=ask if o.side==1 else bid
            if o.limit is not None and o.side*(price-o.limit)>0: continue
            qty=min(available,o.quantity-o.filled)
            if qty<=0: continue
            fill=Fill(o.id,qty,price,qty*price*self.fee,timestamp_ms)
            result.append(fill); self.fills.append(fill); available-=qty
            total=o.filled+qty
            self.orders[o.id]=replace(o,filled=total,status='filled' if total==o.quantity else 'partial')
        return result
