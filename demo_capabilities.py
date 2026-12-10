"""Conservative account capability discovery; never changes account settings."""
from decimal import Decimal as D

def number(value):
    v=D(str(value))
    if not v.is_finite() or v<=0:raise ValueError("Invalid instrument numeric field")
    return v

def account_capabilities(row):
    level=row["acctLv"];mode=row["posMode"]
    if level not in ("1","2","3","4") or mode not in ("net_mode","long_short_mode"):raise ValueError("Unknown account mode")
    permissions=set(row.get("perm","").split(","))
    return {"account_level":level,"position_mode":mode,"trade_permission":"trade" in permissions,"withdraw_permission":"withdraw" in permissions,
            "auto_borrow":row.get("autoLoan"),"spot_borrow_enabled":row.get("enableSpotBorrow"),
            "spot_cash_candidate":True,"margin_isolated_candidate":level=="2","margin_cross_candidate":level in ("2","3","4") or level=="1" and row.get("enableSpotBorrow") is True,
            "swap_net_candidate":level in ("2","3","4") and mode=="net_mode","execution_enabled":False}

def instrument(row,kind):
    if kind not in ("SPOT","MARGIN","SWAP") or row["instType"]!=kind or row["state"]!="live":raise ValueError("Unavailable instrument")
    ident=row["instId"];parts=ident.split("-")
    if len(parts)!=(3 if kind=="SWAP" else 2) or parts[1]!="USDT" or (kind=="SWAP" and parts[2]!="SWAP"):raise ValueError("Unsupported instrument")
    out={"id":ident,"kind":kind,"lot":str(number(row["lotSz"])),"minimum":str(number(row["minSz"])),"tick":str(number(row["tickSz"])),"size_unit":"contracts" if kind=="SWAP" else "base_currency","execution_enabled":False}
    if kind=="SWAP":
        if row["ctType"]!="linear" or row["settleCcy"]!="USDT" or row["ctValCcy"]!=parts[0]:raise ValueError("Unsupported contract conversion")
        out["base_per_contract"]=str(number(row["ctVal"]))
    else:
        if row["baseCcy"]!=parts[0] or row["quoteCcy"]!="USDT":raise ValueError("Currency mismatch")
    return out
