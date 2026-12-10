"""Offline shared capital and risk coordination. Never transmits an order."""
from dataclasses import dataclass,replace
from decimal import Decimal as D
from threading import RLock
from types import MappingProxyType
from market_adapters import Market,Intent,ADAPTERS
from risk_engine import RiskEngine,Limits,Request,Decision

@dataclass(frozen=True)
class CapitalPolicy:
    weights:dict
    reserve:D
    def __post_init__(self):
        w=dict(self.weights)
        if set(w)!=set(Market):raise ValueError("Specify all market weights")
        if any(not isinstance(x,D) or not x.is_finite() or x<0 for x in [*w.values(),self.reserve]):raise ValueError("Invalid allocation")
        if sum(w.values())+self.reserve!=D(1):raise ValueError("Weights and reserve must sum to one")
        object.__setattr__(self,"weights",MappingProxyType(w))

class Coordinator:
    """One shared reservation ledger; conservative same-underlying exclusion.
    No approval persistence or exchange snapshot integration yet.
    """
    def __init__(self,limits=Limits()):
        self.risk=RiskEngine(limits);self.policy=None;self.lock=RLock();self.markets={}
    def configure(self,policy,*,approved=False):
        with self.lock:
            if approved is not True or not isinstance(policy,CapitalPolicy) or self.risk.pending:raise ValueError("Explicit approval and empty reservations required")
            self.policy=policy
    def reserve(self,intent,snapshot,now):
        with self.lock:
            gate=self.risk.account_gate(snapshot)
            if gate is not None:return gate
            if self.policy is None:return Decision(False,"allocation_unconfigured")
            # External exposure attribution is not implemented; refuse rather than double count.
            if snapshot.exposures:return Decision(False,"external_exposure_unreconciled")
            try:
                spec=intent.instrument;spec.validate(now);ADAPTERS[spec.market].validate(intent)
                if self.policy.weights[spec.market]==0:return Decision(False,"market_disabled")
                used=sum(e.margin for k,e in self.risk.pending.items() if self.markets[k]==spec.market)
                total_pending=sum(e.margin for e in self.risk.pending.values())
                room=snapshot.equity*self.policy.weights[spec.market]-used
                shared=snapshot.free_margin-snapshot.equity*self.policy.reserve-total_pending
                free=min(room,shared)
                if free<=0:return Decision(False,"capital_budget")
                # RiskEngine subtracts pending itself; compensate only for that subtraction.
                constrained=replace(snapshot,free_margin=free+total_pending)
                underlying=spec.symbol.split("-")[0]+"-USDT"
                r=Request(intent.id,underlying,"crypto",intent.side,intent.price,intent.stop,spec.lot_step,spec.min_lots,spec.base_per_lot,spec.leverage,intent.fee,intent.slippage,intent.quote_ms)
                d=self.risk.reserve(constrained,r,now)
                if d.accepted:self.markets[intent.id]=spec.market
                return d
            except (ValueError,TypeError,ArithmeticError,KeyError):return Decision(False,"invalid_market_intent")
    def release(self,ident,*,confirmed_cancelled=False):
        with self.lock:
            if confirmed_cancelled is not True:raise ValueError("Unconfirmed cancellation")
            self.risk.resolve(ident,exchange_confirmed=True);del self.markets[ident]
