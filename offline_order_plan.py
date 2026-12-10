"""Market-specific synthetic order plans. No exchange payload or network access."""
from dataclasses import dataclass
from decimal import Decimal as D
from market_adapters import Market, Instrument
import re

@dataclass(frozen=True)
class OrderPlan:
    instrument: Instrument
    client_id: str
    direction: int
    lots: D
    limit: D
    purpose: str
    position_lots: D = D(0)

def build(plan,now):
    if not isinstance(plan,OrderPlan):raise ValueError("Invalid plan")
    s=plan.instrument
    s.validate(now)
    if not re.fullmatch(r"[a-zA-Z0-9]{1,32}",plan.client_id):raise ValueError("Invalid client identity")
    if type(plan.direction) is not int or plan.direction not in (-1,1):raise ValueError("Invalid direction")
    if any(not isinstance(x,D) or not x.is_finite() for x in (plan.lots,plan.limit,plan.position_lots)):raise ValueError("Invalid amounts")
    if plan.lots<s.min_lots or plan.lots%s.lot_step or plan.limit<=0 or plan.limit%s.tick_size:raise ValueError("Invalid lot or tick")
    if plan.purpose=="entry":
        if plan.position_lots!=0 or s.market==Market.SPOT and plan.direction!=1:raise ValueError("Invalid entry")
    elif plan.purpose=="exit":
        if plan.position_lots*plan.direction>=0 or plan.lots>abs(plan.position_lots):raise ValueError("Exit may not increase or reverse exposure")
        if s.market==Market.SPOT and plan.position_lots<0:raise ValueError("Invalid cash position")
    else:raise ValueError("Unknown purpose")
    base=plan.lots*s.base_per_lot
    return {"market":s.market.value,"instrument":s.symbol,"client_id":plan.client_id,
            "direction":plan.direction,"lots":str(plan.lots),"base_quantity":str(base),
            "limit":str(plan.limit),"purpose":plan.purpose,
            "quantity_unit":"contracts" if s.market in (Market.SWAP,Market.FUTURES) else "base_currency",
            "margin_mode":"cash" if s.market==Market.SPOT else "isolated",
            "debt_reconciliation_required":s.market==Market.MARGIN,
            "exchange_submission_enabled":False}
