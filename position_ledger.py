"""Deterministic offline linear-contract accounting, replayed from validated fills."""
from dataclasses import dataclass
from decimal import Decimal as D
from execution_sim import positive

@dataclass(frozen=True)
class Position:
    quantity: D = D(0)  # signed base units
    entry: D = D(0)

class Ledger:
    def __init__(self, capital):
        if not positive(capital): raise ValueError('invalid capital')
        self.capital=capital; self.positions={}; self.realized=D(0); self.fees=D(0); self.seen=set(); self.filled_by_order={}

    def apply(self, order, fill):
        if (not isinstance(order.id,str) or not order.id or not isinstance(order.instrument,str) or not order.instrument
                or type(order.side) is not int or order.side not in (-1,1)
                or type(order.submitted_ms) is not int or order.submitted_ms<0
                or type(fill.timestamp_ms) is not int or not isinstance(fill.order_id,str)):
            raise ValueError('invalid order or fill identity')
        key=(fill.order_id,fill.timestamp_ms)
        if key in self.seen or fill.order_id!=order.id or not positive(fill.quantity) or not positive(fill.price) or not isinstance(fill.fee,D) or not fill.fee.is_finite() or fill.fee<0:
            raise ValueError('invalid or duplicate fill')
        if not positive(order.quantity) or type(fill.timestamp_ms) is not int or fill.timestamp_ms<=order.submitted_ms:raise ValueError("Invalid fill bounds")
        prior=self.filled_by_order.get(order.id,D(0))
        if prior+fill.quantity>order.quantity:raise ValueError("Order overfill")
        p=self.positions.get(order.instrument,Position()); delta=order.side*fill.quantity
        q=p.quantity+delta
        if p.quantity*delta<0:
            if abs(delta)>abs(p.quantity): raise ValueError('reversal requires separate entry')
            self.realized+=min(abs(delta),abs(p.quantity))*(fill.price-p.entry)*(1 if p.quantity>0 else -1)
            entry=p.entry if q else D(0)
        else:
            entry=(abs(p.quantity)*p.entry+abs(delta)*fill.price)/abs(q)
        self.positions[order.instrument]=Position(q,entry)
        self.fees+=fill.fee; self.seen.add(key); self.filled_by_order[order.id]=prior+fill.quantity

    @classmethod
    def replay(cls, capital, sim):
        ledger=cls(capital)
        for fill in sim.fills: ledger.apply(sim.orders[fill.order_id],fill)
        return ledger

    def account(self, marks, leverages):
        unrealized=margin=D(0)
        for instrument,p in self.positions.items():
            if not p.quantity: continue
            mark=marks[instrument]; lev=leverages[instrument]
            if not positive(mark) or not positive(lev) or lev<1: raise ValueError('invalid valuation')
            unrealized+=p.quantity*(mark-p.entry)
            margin+=abs(p.quantity)*mark/lev
        equity=self.capital+self.realized-self.fees+unrealized
        return dict(equity=equity,realized=self.realized,fees=self.fees,unrealized=unrealized,margin=margin,free_margin=equity-margin)

    def exit_trigger(self,instrument,bid,ask,stop,target):
        p=self.positions.get(instrument,Position())
        if not p.quantity: return None
        if not all(map(positive,(bid,ask,stop,target))) or bid>ask or (p.quantity>0 and not stop<p.entry<target) or (p.quantity<0 and not target<p.entry<stop): raise ValueError('invalid bracket')
        if p.quantity>0: return 'stop' if bid<=stop else 'target' if bid>=target else None
        return 'stop' if ask>=stop else 'target' if ask<=target else None
