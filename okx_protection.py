"""Conservative offline protection audit. No order placement."""
from dataclasses import dataclass
from decimal import Decimal as D
from market_adapters import Market

@dataclass(frozen=True)
class Position:
    instrument:str
    market:Market
    quantity:D
    mark:D
    stop:D
    margin_mode:str="isolated"

def audit(position,orders,*,snapshot_complete=False):
    """Check a single exact reduce-only stop for a net linear derivative.
    An observed stop does not guarantee execution or acceptable realized loss.
    Other markets remain unverified until their distinct semantics are tested.
    """
    p=position
    def result(ok,reason):return {"coverage_observed":ok,"reason":reason,"trading_enabled":False}
    if snapshot_complete is not True:return result(False,"incomplete_snapshot")
    if p.market not in (Market.SWAP,Market.FUTURES):return result(False,"market_protection_not_verified")
    if any(not isinstance(x,D) or not x.is_finite() for x in (p.quantity,p.mark,p.stop)) or p.quantity==0 or min(p.mark,p.stop)<=0:return result(False,"invalid_position")
    if p.quantity*(p.mark-p.stop)<=0:return result(False,"stop_already_crossed")
    candidates=[r for r in orders if r.get("instId")==p.instrument and r.get("slTriggerPx") not in (None,"")]
    if len(candidates)!=1:return result(False,"missing_or_multiple_stops")
    r=candidates[0]
    try:
        if not r.get("algoId") or r.get("state")!="live" or r.get("ordType")!="conditional" or r.get("side")!=("sell" if p.quantity>0 else "buy") or r.get("posSide")!="net" or r.get("tdMode")!=p.margin_mode or r.get("reduceOnly") not in (True,"true"):return result(False,"incompatible_stop")
        if r.get("slTriggerPxType")!="mark" or D(r["slTriggerPx"])!=p.stop or D(r["slOrdPx"])!=-1 or D(r["sz"])!=abs(p.quantity):return result(False,"stop_parameters_mismatch")
    except (ValueError,TypeError,KeyError,ArithmeticError):return result(False,"malformed_stop")
    return result(True,"exact_stop_observed")
