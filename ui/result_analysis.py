"""Comparable walk-forward validation metrics; never rank unrelated periods/costs."""
import hashlib
import json
from decimal import Decimal as D, InvalidOperation
from math import isfinite
from research_jobs import jobs, verified_result

def metrics(payload):
    r=payload["result"];m=payload["manifest"]
    trades=[t for f in r["folds"] if f["out_of_sample"] is not None for t in f["out_of_sample"]["trades"]]
    nets=[D(str(t["net"])) for t in trades]
    wins=sum((v for v in nets if v>0),D(0));loss=-sum((v for v in nets if v<0),D(0))
    # Scope includes exact candle and cost file hashes but not the manifest hash.
    # Risk is deliberately a comparison dimension, not part of scope.
    hashes=payload["inputs_sha256"]
    sources=[]
    for name,item in sorted(m["instruments"].items()):
        paths={k:item[k] for k in ("candles","funding","calendar") if k in item}
        sources.append([name,item["spec"],item.get("borrow_per_bar"),{k:hashes.get(v) for k,v in paths.items()}])
    periods=[(f["test_start"],f["test_end_exclusive"]) for f in r["folds"]]
    if any(type(a) is not int or type(b) is not int or a<0 or a>=b for a,b in periods) or any(b>c for (_,b),(c,_) in zip(periods,periods[1:])):
        raise ValueError("Invalid validation periods")
    scope=["validation-periods-v2",sources,m["start"],m["end"],m.get("holdout_start"),periods,m["settings"],{k:v for k,v in m["limits"].items() if k!="risk"},payload["code_sha256"]]
    key=hashlib.sha256(json.dumps(scope,sort_keys=True,default=str).encode()).hexdigest()
    return dict(comparison_scope=key,validation_start=r["folds"][0]["test_start"] if r["folds"] else None,
                validation_end=r["folds"][-1]["test_end_exclusive"] if r["folds"] else None,
                return_pct=str(100*(D(str(r["final"]))/D(str(r["initial"]))-1)),
                trade_count=len(trades),sample_sufficient=len(trades)>=200,profit_factor=str(wins/loss) if loss else None,
                profit_factor_state="finite" if loss else "no_losses" if wins else "no_trades_or_flat",
                win_rate=str(D(sum(v>0 for v in nets))/len(nets)) if nets else None,
                fees=str(sum((D(str(f["out_of_sample"]["fees"])) for f in r["folds"] if f["out_of_sample"] is not None),D(0))),
                selection=[{"candidate":i,"folds":sum(f["selected"]==i for f in r["folds"]),"definition":c} for i,c in enumerate(m["candidates"])],
                drawdown_limit=str(m["limits"]["drawdown"]))

def comparison():
    out=[]
    for j in jobs():
        s=j["summary"]
        if j["status"]!="completed" or not s or not s.get("comparison_scope"):continue
        # Rank only sealed validation results; recompute metrics from the sealed bytes.
        try:
            p=verified_result(j["id"],s)
            if p["mode"]!="scenario_only":continue
            computed=metrics(p)
            r=p["result"]
            if any(s.get(k)!=v for k,v in computed.items()):continue
            if any(s.get(k)!=r[k] for k in ("sharpe","halted")) or D(str(s["max_dd"]))!=D(str(r["max_dd"])):continue
            instruments=list(p["manifest"]["instruments"])
            risk_pct=str(D(str(p["manifest"]["limits"]["risk"]))*100)
        except (OSError,ValueError,TypeError,KeyError,ArithmeticError):
            continue
        row={k:s.get(k) for k in ("comparison_scope","validation_start","validation_end","return_pct","max_dd","sharpe","trade_count","profit_factor","profit_factor_state","win_rate","fees","selection","halted","drawdown_limit")}
        row.update(id=j["id"],experiment_id=j["experiment_id"],instruments=instruments,risk_pct=risk_pct)
        # Persisted summaries are observations, not trusted qualification inputs.
        try:
            numeric=[D(str(row[k])) for k in ("return_pct","max_dd","drawdown_limit")]
            ret,dd,limit=numeric
            pf=None if row["profit_factor"] is None else D(str(row["profit_factor"]))
            sharpe=row["sharpe"]
            if (not all(v.is_finite() for v in numeric) or not 0<=dd or not 0<limit<=1
                or type(row["trade_count"]) is not int or row["trade_count"]<0
                or type(row["halted"]) is not bool
                or (sharpe is not None and (type(sharpe) not in (int,float) or not isfinite(sharpe)))
                or (pf is not None and (not pf.is_finite() or pf<0))):
                continue
        except (InvalidOperation,ValueError,TypeError,OverflowError):
            continue
        row["sample_sufficient"]=row["trade_count"]>=200
        row["eligible"]=row["sample_sufficient"] and not row["halted"] and D(row["max_dd"])<=D(row["drawdown_limit"]) and D(row["return_pct"])>0 and row["sharpe"] is not None and row["sharpe"]>=1 and row["profit_factor"] is not None and D(row["profit_factor"])>=D("1.5")
        out.append(row)
    groups={}
    for row in out:groups.setdefault(row["comparison_scope"],[]).append(row)
    for rows in groups.values():
        ranked=sorted((r for r in rows if r["eligible"]),key=lambda r:(-D(r["return_pct"]),D(r["max_dd"]),r["id"]))
        for i,r in enumerate(ranked,1):r["rank"]=i
    return {"mode":"scenario_validation_only","groups":[{"scope":k,"rows":v} for k,v in groups.items()]}
