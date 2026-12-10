"""Frozen-candidate validation stress and independent holdout; offline only."""
import hashlib
import json
from decimal import Decimal as D
from dataclasses import replace
from pathlib import Path
from portfolio import Series
from portfolio_v3 import simulate_portfolio
from multiframe import build_series
from portfolio_walkforward_v3 import daily_sharpe
from okx_data import BARS
from math import isfinite

SCENARIOS={"baseline":(1,1,1),"fee_2x":(2,1,1),"slippage_2x":(1,2,1),"slippage_3x":(1,3,1),"carry_2x":(1,1,2),"combined":(2,3,2)}

def canonical_hash(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def freeze(payload,*,holdout_end=None):
    """Choose the most frequently selected eligible validation candidate; ties by index."""
    if payload["mode"]!="scenario_only":raise ValueError("Expected validation result")
    m=payload["manifest"];r=payload["result"]
    if r["halted"] or r["final"] is None or D(str(r["final"]))<=D(str(r["initial"])):
        raise ValueError("Validation not positive or halted")
    counts={}
    for f in r["folds"]:
        i=f["selected"]
        if i is not None:
            if not any(s["index"]==i and s["eligible"] for s in f["scores"]):raise ValueError("Ineligible selected candidate")
            counts[i]=counts.get(i,0)+1
    if not counts:raise ValueError("No eligible validation selection")
    index=min(counts,key=lambda i:(-counts[i],i))
    frozen={"candidate":m["candidates"][index],"index":index,"selection_counts":counts,"limits":m["limits"],"initial":m["settings"]["initial"],"warmup":m["settings"]["warmup"],"holdout_start":m["holdout_start"],"validation_start_ms":r["folds"][0]["test_start"],"validation_end_ms":r["folds"][-1]["test_end_exclusive"],"instruments":{n:{"spec":v["spec"],"borrow_per_bar":v.get("borrow_per_bar")} for n,v in m["instruments"].items()},"validation_sha256":canonical_hash(payload),"code_sha256":payload["code_sha256"]}
    if holdout_end is not None:
        from okx_reference import timestamp
        if timestamp(holdout_end)<=timestamp(frozen["holdout_start"]):raise ValueError("Invalid holdout endpoint")
        frozen["holdout_end"]=holdout_end
    # String keys ensure the hash survives JSON serialization.
    frozen["selection_counts"]={str(k):v for k,v in counts.items()}
    return {"frozen":frozen,"sha256":canonical_hash(frozen)}

def qualify_fixed(result, initial, limits):
    """Evaluate the fixed candidate's own trades, never adaptive fold scores."""
    nets=[D(str(t["net"])) for t in result["trades"]]
    wins=sum((v for v in nets if v>0),D(0))
    losses=-sum((v for v in nets if v<0),D(0))
    pf=wins/losses if losses else None
    sharpe=result["sharpe"]
    qualified=bool(len(nets)>=200 and pf is not None and pf.is_finite()
                   and pf>=D("1.5") and sharpe is not None and isfinite(sharpe)
                   and sharpe>=1 and not result["halted"] and not result.get("unclosed_positions")
                   and D(str(result["max_dd"]))<=limits.drawdown
                   and D(str(result["final"]))>D(str(initial))
                   and sum(nets,D(0))>0)
    return {"fixed_candidate_qualified":qualified,"fixed_candidate_trade_count":len(nets),
            "fixed_candidate_profit_factor":pf}

def evaluate(histories,candidate,*,start,end,warmup,initial,limits,scenario="baseline"):
    if scenario not in SCENARIOS or not start<end or warmup<0:raise ValueError("Invalid evaluation")
    fee,slip,carry=SCENARIOS[scenario]; series={};step=BARS["5m"]
    for name,h in histories.items():
        ts=[int(r[0]) for r in h.rows]
        if len(ts)!=len(h.carry) or not ts:raise ValueError("Invalid history")
        a=ts.index(start)
        if a<warmup or ts[-1]+step!=end:raise ValueError("Insufficient warmup or wrong endpoint")
        off=a-warmup
        spec=replace(h.spec,fee=h.spec.fee*fee,slippage=h.spec.slippage*slip)
        # For swap funding, doubling signed rates can benefit one side. Use
        # absolute surcharge in the engine, not a directional rate multiplier.
        rates=[v*carry if spec.market=="margin" else v for v in h.carry[off:]]
        s=build_series(spec,h.rows[off:],rates,candidate)
        series[name]=Series(s.spec,s.rows[warmup:],{k:v[warmup:] for k,v in s.signals.items()},s.carry[warmup:])
    r=simulate_portfolio(series,"5m",initial=initial,limits=limits,funding_adverse_multiplier=D(carry))
    r["sharpe"]=daily_sharpe(r["equity"],initial)
    r.update(qualify_fixed(r,initial,limits))
    return r
