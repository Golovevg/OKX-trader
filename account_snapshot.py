"""Read-only account evidence, not an atomic exchange snapshot."""
from decimal import Decimal as D
import time

def decimal(v):
    x=D(str(v))
    if not x.is_finite():raise ValueError("Nonfinite amount")
    return x

def object_rows(rows):
    if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
        raise ValueError("Invalid response rows")
    return rows

def pages(client,path,key,params=None,max_pages=20):
    out=[];seen=set();query=dict(params or {},limit="100")
    for _ in range(max_pages):
        rows=object_rows(client.request(path,query))
        if len(rows)>100:raise ValueError("Invalid page")
        for r in rows:
            ident=r[key]
            if not isinstance(ident,str) or not ident or ident in seen:raise ValueError("Duplicate or invalid cursor")
            seen.add(ident);out.append(r)
        if len(rows)<100:return out
        query["after"]=rows[-1][key]
    raise ValueError("Pagination incomplete")

def collect(client,*,monotonic=time.monotonic):
    start=monotonic();issues=[];data={}
    def read(name,fn):
        try:data[name]=object_rows(fn())
        except (ValueError,TypeError,KeyError,ArithmeticError,OSError,RuntimeError) as exc:
            data[name]=None;issues.append(name+":"+type(exc).__name__)
    read("config",lambda:client.request("/api/v5/account/config"))
    read("balances",lambda:client.request("/api/v5/account/balance"))
    read("positions",lambda:client.request("/api/v5/account/positions"))
    read("pending",lambda:pages(client,"/api/v5/trade/orders-pending","ordId"))
    read("fills",lambda:pages(client,"/api/v5/trade/fills","billId"))
    # Request every relevant algo class separately; failure is not an empty book.
    for kind in ("conditional","oco","trigger","move_order_stop"):
        read("algo_"+kind,lambda k=kind:pages(client,"/api/v5/trade/orders-algo-pending","algoId",{"ordType":k}))
    debts={}
    try:
        if len(data["config"])!=1 or len(data["balances"])!=1:raise ValueError("Ambiguous account")
        uid=data["config"][0].get("uid")
        if not isinstance(uid,str) or not uid:raise ValueError("Account identity missing")
        for r in object_rows(data["balances"][0]["details"]):
            c=r["ccy"]
            if not isinstance(c,str) or not c or c in debts:raise ValueError("Invalid or duplicate currency")
            # Empty/not applicable is unknown, not zero.
            raw=r.get("liab")
            debts[c]=None if raw in (None,"") else str(decimal(raw))
            if debts[c] is None:issues.append("liability_unknown:"+c)
        seen=set()
        for p in data["positions"]:
            decimal(p["pos"])
            if any(not isinstance(p.get(k),str) or not p[k] for k in ("posId","instId")) or p["posId"] in seen:raise ValueError("Position identity missing or duplicated")
            seen.add(p["posId"])
    except (ValueError,TypeError,KeyError,ArithmeticError):issues.append("account_fields_incomplete")
    duration=monotonic()-start
    if not 0<=duration<=30:issues.append("snapshot_collection_stale")
    return {"data":data,"debts":debts,"issues":issues,"duration_seconds":duration,"collection_complete":not issues,"atomic":False,"reconciled":False,"trading_enabled":False}
