"""Offline multi-market planning gateway. Never connects to an exchange."""
from dataclasses import dataclass
from decimal import Decimal as D
from types import MappingProxyType
from market_adapters import Market,Instrument,Intent,ADAPTERS
from market_coordinator import CapitalPolicy
from durable_capital import DurableCapital
from risk_engine import Decision

@dataclass(frozen=True)
class ApprovedPlan:
    policy:CapitalPolicy
    instruments:tuple[Instrument,...]
    def __post_init__(self):
        if not isinstance(self.policy,CapitalPolicy) or not isinstance(self.instruments,tuple) or not self.instruments:raise ValueError("Invalid plan")
        keys=set()
        for spec in self.instruments:
            spec.validate(0)
            k=(spec.market,spec.symbol)
            if k in keys or self.policy.weights[spec.market]<=0:raise ValueError("Duplicate or disabled instrument")
            keys.add(k)
        if {m for m,w in self.policy.weights.items() if w>0}!={s.market for s in self.instruments}:raise ValueError("Every enabled market requires instruments")

class Gateway:
    def __init__(self,capital):
        if not isinstance(capital,DurableCapital):raise ValueError("Durable capital required")
        self.capital=capital;self.plan=None;self.specs=MappingProxyType({})
    def configure(self,plan,*,approved=False):
        if approved is not True or not isinstance(plan,ApprovedPlan):raise ValueError("Explicit offline plan approval required")
        for spec in plan.instruments:
            if spec.leverage>self.capital.limits.leverage:raise ValueError("Instrument exceeds approved risk leverage")
        self.capital.configure(plan.policy,approved=True)
        self.plan=plan;self.specs=MappingProxyType({(s.market,s.symbol):s for s in plan.instruments})
    def start_offline(self,*,operator_confirmed=False):
        if self.plan is None:raise ValueError("Plan not approved in this process")
        self.capital.resume_offline(operator_confirmed=operator_confirmed)
    def plan_entry(self,ident,market,symbol,side,price,stop,fee,slippage,quote_ms,snapshot,now):
        if self.plan is None:return Decision(False,"plan_unconfigured")
        if not isinstance(market,Market) or type(side) is not int:return Decision(False,"invalid_market_or_side")
        spec=self.specs.get((market,symbol))
        if spec is None:return Decision(False,"instrument_not_approved")
        try:
            spec.validate(now)
            if any(not isinstance(x,D) or not x.is_finite() or x<=0 or x%spec.tick_size!=0 for x in (price,stop)):raise ValueError("Tick mismatch")
            i=Intent(ident,spec,side,price,stop,fee,slippage,quote_ms)
            ADAPTERS[market].validate(i)
        except (ValueError,TypeError,ArithmeticError):return Decision(False,"invalid_market_parameters")
        return self.capital.reserve(i,snapshot,now,expected_policy=self.plan.policy)
    def halt(self):self.capital.halt()
    def status(self):
        return {"plan_configured":self.plan is not None,"capital":self.capital.status(),"trading_enabled":False,"network_enabled":False}
