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

def validate_new_order(order):
    if not order.id or not order.instrument or type(order.side) is not int or order.side not in (-1,1) or not positive(order.quantity) or (order.limit is not None and not positive(order.limit)) or type(order.submitted_ms) is not int or order.submitted_ms<0 or order.status!='open' or order.filled!=0:
        raise ValueError('invalid order')

def validate_book(bids,asks):
    bids=tuple(bids); asks=tuple(asks)
    for side,levels in ((-1,bids),(1,asks)):
        if not levels or any(not positive(p) or not positive(q) for p,q in levels):
            raise ValueError('invalid book level')
        if any(side*(b[0]-a[0])<=0 for a,b in zip(levels,levels[1:])):
            raise ValueError('unordered or duplicate book level')
    if bids[0][0]>=asks[0][0]: raise ValueError('crossed or locked book')
    return bids,asks

class ExecutionSimulator:
    def __init__(self, fee=D('.0005'), latency_ms=0):
        if not isinstance(fee,D) or not fee.is_finite() or not 0<=fee<1 or type(latency_ms) is not int or latency_ms<0:
            raise ValueError('invalid settings')
        self.fee=fee; self.latency=latency_ms; self.orders={}; self.active=set(); self.changed_orders=set(); self.fills=[]; self.last={}; self.halted=False

    def submit(self, order):
        if self.halted: raise RuntimeError('halted')
        validate_new_order(order)
        if order.id in self.orders: raise ValueError('invalid order')
        if order.submitted_ms < self.last.get(order.instrument,-1): raise ValueError('stale submission')
        self.orders[order.id]=order
        self.changed_orders.add(order.id)
        self.active.add(order.id)

    def cancel(self, order_id):
        o=self.orders[order_id]
        if o.status in ('open','partial'):
            self.orders[order_id]=replace(o,status='cancelled')
            self.changed_orders.add(order_id)
        self.active.discard(order_id)
        return self.orders[order_id]

    def halt(self):
        self.halted=True
        for key in list(self.active): self.cancel(key)

    def tick(self, instrument, timestamp_ms, bid, ask, available):
        # Legacy single-level scenario retains its shared conservative budget.
        return self._execute(instrument,timestamp_ms,bid,ask,available,None)

    def tick_book(self,instrument,timestamp_ms,bids,asks):
        """Consume visible levels once per snapshot; one aggregate fill per order/event."""
        bids,asks=validate_book(bids,asks)
        return self._execute(instrument,timestamp_ms,bids[0][0],asks[0][0],D(0),{-1:[list(x) for x in bids],1:[list(x) for x in asks]})

    def _execute(self,instrument,timestamp_ms,bid,ask,available,book):
        if type(timestamp_ms) is not int or timestamp_ms<=self.last.get(instrument,-1) or not positive(bid) or not positive(ask) or bid>ask or not isinstance(available,D) or not available.is_finite() or available<0:
            raise ValueError('invalid market event')
        self.last[instrument]=timestamp_ms
        if self.halted: return []
        result=[]
        for o in sorted((self.orders[k] for k in self.active),key=lambda o:(o.submitted_ms,o.id)):
            if o.instrument!=instrument or o.status not in ('open','partial') or timestamp_ms<=o.submitted_ms or timestamp_ms<o.submitted_ms+self.latency: continue
            price=ask if o.side==1 else bid
            if book is None:
                if o.limit is not None and o.side*(price-o.limit)>0: continue
                qty=min(available,o.quantity-o.filled)
                if qty<=0: continue
                available-=qty
            else:
                qty=cost=D(0)
                for level in book[o.side]:
                    p,remaining=level
                    if o.limit is not None and o.side*(p-o.limit)>0: break
                    take=min(remaining,o.quantity-o.filled-qty)
                    if take<=0: continue
                    qty+=take; cost+=take*p; level[1]-=take
                    if qty==o.quantity-o.filled: break
                if qty<=0: continue
                price=cost/qty
            fill=Fill(o.id,qty,price,qty*price*self.fee,timestamp_ms)
            result.append(fill); self.fills.append(fill)
            total=o.filled+qty
            self.orders[o.id]=replace(o,filled=total,status='filled' if total==o.quantity else 'partial')
            self.changed_orders.add(o.id)
            if total==o.quantity: self.active.discard(o.id)
        return result
