"""Offline pre-trade risk gate; quantities in lots, linear base units per lot.
No exchange calls. Caller must serialize decisions and persist reservations/latch.
"""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_FLOOR
from threading import RLock

@dataclass(frozen=True)
class Limits:
    risk: D = D('.005')
    total_risk: D = D('.02')
    leverage: D = D('3')
    drawdown: D = D('.15')
    group_risk: D = D('.01')
    max_age_ms: int = 15000

@dataclass(frozen=True)
class Exposure:
    id: str
    instrument: str
    group: str
    risk: D
    notional: D
    margin: D

@dataclass(frozen=True)
class Snapshot:
    equity: D
    peak: D
    free_margin: D
    timestamp_ms: int
    connected: bool
    reconciled: bool
    stops_confirmed: bool
    exposures: tuple[Exposure, ...] = ()

@dataclass(frozen=True)
class Request:
    id: str
    instrument: str
    group: str
    side: int
    price: D
    stop: D
    lot_step: D
    min_lots: D
    base_per_lot: D
    leverage: D
    fee: D
    slippage: D
    quote_ms: int

@dataclass(frozen=True)
class Decision:
    accepted: bool
    reason: str
    lots: D = D(0)


def valid(*xs):
    return all(isinstance(x,D) and x.is_finite() for x in xs)

class RiskEngine:
    def __init__(self, limits=Limits()):
        l=limits
        if not valid(l.risk,l.total_risk,l.leverage,l.drawdown,l.group_risk) or not (0<l.risk<=D('.02') and l.risk<=l.total_risk<=1 and 0<l.group_risk<=l.total_risk and 1<=l.leverage<=10 and 0<l.drawdown<=D('.15') and type(l.max_age_ms) is int and l.max_age_ms>0):
            raise ValueError('invalid limits')
        self.limits=l; self.pending={}; self.seen=set(); self.halted=False; self.lock=RLock()

    def account_gate(self,s):
        if self.halted:return Decision(False,"halted")
        if not valid(s.equity,s.peak,s.free_margin) or not (s.peak>=s.equity>0 and s.free_margin>=0):
            self.halted=True;return Decision(False,"invalid_account")
        if s.equity<=s.peak*(1-self.limits.drawdown):
            self.halted=True;return Decision(False,"drawdown")
        return None

    def reserve(self,s,r,now_ms):
        with self.lock:
            return self._reserve(s,r,now_ms)

    def _reserve(self,s,r,now):
        l=self.limits
        def reject(reason): return Decision(False,reason)
        gate=self.account_gate(s)
        if gate is not None:return gate
        if not (s.connected is True and s.reconciled is True and s.stops_confirmed is True): return reject('unsafe_state')
        if not (all(type(v) is int for v in (now,s.timestamp_ms,r.quote_ms)) and 0<=now-s.timestamp_ms<=l.max_age_ms and 0<=now-r.quote_ms<=l.max_age_ms): return reject('stale')
        if not all(isinstance(v,str) and v for v in (r.id,r.instrument,r.group)) or r.id in self.seen: return reject('duplicate_or_invalid_id')
        if not valid(r.price,r.stop,r.lot_step,r.min_lots,r.base_per_lot,r.leverage,r.fee,r.slippage) or not (type(r.side) is int and r.side in (-1,1) and r.price>0 and r.stop>0 and r.side*(r.price-r.stop)>0 and min(r.lot_step,r.min_lots,r.base_per_lot)>0 and 1<=r.leverage<=l.leverage and 0<=r.fee<1 and 0<=r.slippage<1): return reject('invalid_order')
        existing=list(s.exposures)
        if any(not isinstance(e,Exposure) or not all(isinstance(v,str) and v for v in (e.id,e.instrument,e.group)) or not valid(e.risk,e.notional,e.margin) or min(e.risk,e.notional,e.margin)<0 for e in existing): return reject('invalid_exposure')
        ids={e.id for e in existing}
        if len(ids)!=len(existing): return reject('invalid_exposure')
        if r.id in ids: return reject('duplicate_or_invalid_id')
        # Never silently reconcile a pending order; explicit confirmation required.
        if ids.intersection(self.pending): return reject('reservation_reconciliation_required')
        existing+=list(self.pending.values())
        if any(e.instrument==r.instrument for e in existing): return reject('instrument_already_exposed')
        fill=r.price*(1+r.side*r.slippage); exit_fill=r.stop*(1-r.side*r.slippage)
        unit_risk=(r.side*(fill-exit_fill)+r.fee*(fill+exit_fill))*r.base_per_lot
        unit_notional=fill*r.base_per_lot
        unit_margin=unit_notional*(1/r.leverage+r.fee)
        budget=min(s.equity*l.risk,s.equity*l.total_risk-sum(e.risk for e in existing),s.equity*l.group_risk-sum(e.risk for e in existing if e.group==r.group))
        # free_margin already excludes exchange positions; subtract local pending only.
        free=s.free_margin-sum(e.margin for e in self.pending.values())
        gross=s.equity*l.leverage-sum(e.notional for e in existing)
        raw=min(budget/unit_risk,free/unit_margin,gross/unit_notional)
        lots=(raw/r.lot_step).to_integral_value(rounding=ROUND_FLOOR)*r.lot_step
        if lots<r.min_lots or lots<=0: return reject('insufficient_budget')
        self.pending[r.id]=Exposure(r.id,r.instrument,r.group,lots*unit_risk,lots*unit_notional,lots*unit_margin)
        self.seen.add(r.id)
        return Decision(True,'reserved',lots)

    def resolve(self,order_id,*,exchange_confirmed):
        """Only after verified cancellation or fill reflected in next snapshot.
        Caller must atomically update snapshot and persist state before next reserve.
        """
        with self.lock:
            if exchange_confirmed is not True: raise ValueError('unconfirmed resolution')
            return self.pending.pop(order_id)
