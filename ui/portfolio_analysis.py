"""Read full completed pre-holdout curves, require identical complete UTC days."""
import json
from decimal import Decimal
from research_jobs import jobs,verified_result
from portfolio_optimizer import optimize

def daily(payload):
    if payload["mode"]!="scenario_only":raise ValueError("Only validation results allowed")
    r=payload["result"];curve=r["equity"];days={}
    previous=-1
    for t,v in curve:
        equity=Decimal(str(v))
        if type(t) is not int or t<=previous or not equity.is_finite() or equity<=0:raise ValueError("Invalid equity observation")
        days.setdefault(t//86400000,[]).append((t,equity));previous=t
    prev=Decimal(str(r["initial"]));out={}
    if not prev.is_finite() or prev<=0:raise ValueError("Invalid initial equity")
    for day,rows in sorted(days.items()):
        if [t for t,v in rows]!=list(range(day*86400000,(day+1)*86400000,300000)):raise ValueError("Incomplete day")
        if prev<=0:raise ValueError("Nonpositive equity")
        close=rows[-1][1];out[day]=float(close/prev-1);prev=close
    if len(out)<30 or list(out)!=list(range(min(out),max(out)+1)):raise ValueError("Need contiguous daily history")
    return out

def analyze(ids,method,cap,reserve):
    if not 2<=len(ids)<=16 or len(set(ids))!=len(ids):raise ValueError("Select 2–16 distinct jobs")
    known={j["id"]:j for j in jobs() if j["status"]=="completed"}
    returns={};grid=None;period=None
    for ident in ids:
        if ident not in known:raise ValueError("Completed job required")
        p=verified_result(ident,known[ident]["summary"])
        d=daily(p);m=p["manifest"]
        key=(m["holdout_start"],tuple(d))
        if period is not None and key!=period:raise ValueError("Nonmatching validation dates")
        period=key;returns[ident]=list(d.values())
    result=optimize(returns,method,cap,reserve)
    result["validation_days"]=[min(period[1]),max(period[1])]
    return result
