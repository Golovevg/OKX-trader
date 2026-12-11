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
    if not isinstance(p,Position) or not isinstance(p.instrument,str) or not p.instrument or p.margin_mode not in ("isolated","cross"):return result(False,"invalid_position")
    if not isinstance(p.market,Market) or p.market not in (Market.SWAP,Market.FUTURES):return result(False,"market_protection_not_verified")
    if not isinstance(orders,(list,tuple)) or any(not isinstance(r,dict) for r in orders):return result(False,"malformed_inventory")
    if any(not isinstance(x,D) or not x.is_finite() for x in (p.quantity,p.mark,p.stop)) or p.quantity==0 or min(p.mark,p.stop)<=0:return result(False,"invalid_position")
    if p.quantity*(p.mark-p.stop)<=0:return result(False,"stop_already_crossed")
    candidates=[r for r in orders if r.get("instId")==p.instrument and r.get("slTriggerPx") not in (None,"")]
    if len(candidates)!=1:return result(False,"missing_or_multiple_stops")
    r=candidates[0]
    try:
        if not isinstance(r.get("algoId"),str) or not r["algoId"] or r.get("state")!="live" or r.get("ordType")!="conditional" or r.get("side")!=("sell" if p.quantity>0 else "buy") or r.get("posSide")!="net" or r.get("tdMode")!=p.margin_mode or (r.get("reduceOnly") is not True and r.get("reduceOnly")!="true"):return result(False,"incompatible_stop")
        if any(not isinstance(r.get(k),str) or not r[k] for k in ("slTriggerPx","slOrdPx","sz")):return result(False,"malformed_stop")
        if r.get("slTriggerPxType")!="mark" or D(r["slTriggerPx"])!=p.stop or D(r["slOrdPx"])!=-1 or D(r["sz"])!=abs(p.quantity):return result(False,"stop_parameters_mismatch")
    except (ValueError,TypeError,KeyError,ArithmeticError):return result(False,"malformed_stop")
    return result(True,"exact_stop_observed")

def audit_inventory(positions,orders,*,snapshot_complete=False):
    """Check all supplied nonzero positions; missing inventory is not flat."""
    def result(ok,reasons,checks=()):
        return {"coverage_observed":ok,"reasons":reasons,"checks":list(checks),"trading_enabled":False}
    if snapshot_complete is not True or positions is None or orders is None:
        return result(False,["incomplete_inventory"])
    if not isinstance(positions,(list,tuple)) or not isinstance(orders,(list,tuple)):
        return result(False,["malformed_inventory"])
    try:
        positions=list(positions);orders=list(orders)
        ids=[p.instrument for p in positions]
        if len(set(ids))!=len(ids):return result(False,["ambiguous_position_identity"])
        algo_ids=[r["algoId"] for r in orders]
        if any(not isinstance(x,str) or not x for x in algo_ids) or len(set(algo_ids))!=len(algo_ids):
            return result(False,["ambiguous_algo_identity"])
        checks=[{"instrument":p.instrument,**audit(p,orders,snapshot_complete=True)} for p in positions]
        reasons=[x["reason"] for x in checks if not x["coverage_observed"]]
        if any(r.get("instId") not in ids for r in orders):reasons.append("unattributed_algo_order")
        return result(not reasons,reasons,checks)
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):
        return result(False,["malformed_inventory"])
