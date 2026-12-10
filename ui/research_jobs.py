"""Persistent single-worker queue for offline scenario walk-forward research."""
import hashlib
import json
import os
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path
from decimal import Decimal
from experiments import db as experiment_db
from strategy_catalog import catalog
from parameter_grid import expand

def db():
    c=experiment_db()
    c.execute("CREATE TABLE IF NOT EXISTS research_jobs (id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, message TEXT, summary TEXT)")
    return c

def inputs():
    return Path(os.getenv("OKX_RESEARCH_INPUTS","/research-inputs")).resolve()

def job_dir():
    return Path(os.getenv("OKX_RESEARCH_RESULTS","/ui-state/results"))

def manifest_for(plan, root=None):
    """Only operator-provisioned scenario input; never use unapproved cost defaults."""
    root=Path(root or inputs()).resolve()
    if plan["method"]!="walk_forward":
        raise ValueError("Only walk-forward is supported")
    if len(plan["risks_pct"])!=1:
        raise ValueError("Select exactly one risk per run")
    names=[a+"-USDT"+("-SWAP" if m=="SWAP" else "") for m in plan["markets"] for a in plan["assets"]]
    if len(names)>2:
        raise ValueError("First release supports at most two instruments per job")
    path=root/"scenario.json"
    if not path.is_file(): raise ValueError("Missing operator scenario.json")
    if path.stat().st_size>1000000: raise ValueError("Scenario configuration too large")
    config=json.loads(path.read_text())
    known={s["id"]:s for s in catalog()}
    combo=plan.get("combination_snapshot")
    ids=list(known) if plan["strategy"]=="all" else list({c["strategy"] for c in combo["components"]}) if combo else [plan["strategy"]]
    if combo:
        candidates=[{"components":[{"bar":c["timeframe"],"strategy":c["strategy"],"params":c["parameters"],"weight":c["weight"]} for c in combo["components"]],"mode":combo["mode"],"threshold":combo["threshold"],"conflict":combo["conflict"]}]
    else:
        candidates=expand(plan["strategy"],plan["timeframes"],plan.get("parameter_grid",{}))
    if plan["strategy_versions"]!={k:known[k]["version"] for k in ids}:
        raise ValueError("Strategy version mismatch; save a new experiment")
    from datetime import date
    start=date.fromisoformat(plan["start"]); validation=date.fromisoformat(plan["validation_start"])
    holdout=date.fromisoformat(plan["holdout_start"])
    # The first out-of-sample fold begins on the requested validation boundary.
    warmup=max(200*{"5m":1,"15m":3,"1H":12,"4H":48,"1Dutc":288}[f] for f in plan["timeframes"])
    if combo:
        warmup=max(warmup,max((max([200]+[v for k,v in c["parameters"].items() if k!="atr_mult"])+1)*{"5m":1,"15m":3,"1H":12,"4H":48,"1Dutc":288}[c["timeframe"]] for c in combo["components"]))
    if plan.get("parameter_grid"):
        warmup=max(warmup,max((max([200]+[v for k,v in c["params"].items() if k!="atr_mult"])+1)*{"5m":1,"15m":3,"1H":12,"4H":48,"1Dutc":288}[c["bar"]] for group in candidates for c in group))
    train=(validation-start).days*288-warmup
    test=min(30*288,(holdout-validation).days*288)
    if train<2 or test<2: raise ValueError("Insufficient warmup/training interval")
    instruments={}
    def safe_file(value):
        p=(root/value).resolve()
        if not p.is_relative_to(root) or not p.is_file(): raise ValueError("Missing or out-of-root scenario input")
        return str(p)
    for name in names:
        if name not in config.get("instruments",{}): raise ValueError("Missing scenario specification: "+name)
        entry=dict(config["instruments"][name])
        spec=entry["spec"]
        market="swap" if name.endswith("-SWAP") else "margin"
        if spec["market"]!=market: raise ValueError("Market specification mismatch")
        if not 1<=Decimal(str(spec["leverage"]))<=Decimal(str(plan["max_leverage"])): raise ValueError("Scenario leverage exceeds plan")
        item={"spec":spec,"candles":safe_file(entry["candles"])}
        if market=="swap":
            item.update(funding=safe_file(entry["funding"]),calendar=safe_file(entry["calendar"]))
        else:
            item["borrow_per_bar"]=entry["borrow_per_bar"]
        instruments[name]=item
    return {"mode":"scenario","start":plan["start"],"end":plan["holdout_start"],"holdout_start":plan["holdout_start"],
            "instruments":instruments,
            "candidates":candidates,
            "settings":{"train":train,"test":test,"warmup":warmup,"initial":str(plan["capital"])},
            "limits":{"risk":str(Decimal(str(plan["risks_pct"][0]))/100),"total_risk":"0.02","group_risk":"0.02","leverage":str(plan["max_leverage"]),"drawdown":str(Decimal(str(plan["max_drawdown_pct"]))/100)}}

def enqueue(experiment_id):
    with closing(db()) as c, c:
        row=c.execute("SELECT payload FROM experiments WHERE id=?",(experiment_id,)).fetchone()
        if row is None: raise ValueError("Experiment not found")
        plan=json.loads(row[0])
        manifests=[manifest_for({**plan,"risks_pct":[risk]}) for risk in plan["risks_pct"]]
        # Freeze the configuration at submission; input bytes are hashed by research_cli.
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COUNT(*) FROM research_jobs WHERE status IN ('queued','running')").fetchone()[0]+len(manifests)>32:
            raise ValueError("Queue capacity reached")
        queued=[]
        for manifest in manifests:
            ident=uuid.uuid4().hex
            dest=job_dir()/ident
            dest.mkdir(parents=True,exist_ok=False)
            (dest/"manifest.json").write_text(json.dumps(manifest,sort_keys=True,allow_nan=False))
            now=time.time()
            c.execute("INSERT INTO research_jobs VALUES (?,?,?,?,?,?,?)",(ident,experiment_id,"queued",now,now,None,None))
            queued.append(ident)
        return {"id":queued[0],"job_ids":queued,"status":"queued","experiment_id":experiment_id}

def jobs():
    with closing(db()) as c:
        rows=c.execute("SELECT id,experiment_id,status,created,updated,message,summary FROM research_jobs ORDER BY created DESC LIMIT 100").fetchall()
    return [dict(id=r[0],experiment_id=r[1],status=r[2],created=r[3],updated=r[4],message=r[5],summary=json.loads(r[6]) if r[6] else None) for r in rows]

def claim():
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM research_jobs WHERE status='running'").fetchone(): return None
        row=c.execute("SELECT id FROM research_jobs WHERE status='queued' ORDER BY created,id LIMIT 1").fetchone()
        if row:
            c.execute("UPDATE research_jobs SET status='running',updated=? WHERE id=?",(time.time(),row[0]))
            return row[0]

def finish(ident,status,message=None,summary=None):
    with closing(db()) as c,c:
        c.execute("UPDATE research_jobs SET status=?,updated=?,message=?,summary=? WHERE id=? AND status='running'",(status,time.time(),message,json.dumps(summary,allow_nan=False) if summary is not None else None,ident))

def run_one():
    ident=claim()
    if not ident:return False
    try:
        from research_cli import research
        dest=job_dir()/ident
        payload=research(dest/"manifest.json",dest/"result.json")
        r=payload["result"]
        curve=r["equity"]
        stride=max(1,(len(curve)+499)//500)
        sampled=curve[::stride]
        if curve and sampled[-1]!=curve[-1]:sampled.append(curve[-1])
        summary={"mode":"scenario_only","risk_pct":str(Decimal(payload["manifest"]["limits"]["risk"])*100),"initial":str(r["initial"]),"final":str(r["final"]),
                 "max_dd":str(r["max_dd"]),"sharpe":r["sharpe"],"halted":r["halted"],
                 "candidate_count":len(payload["manifest"]["candidates"]),"folds":len(r["folds"]),"selected_folds":sum(f["selected"] is not None for f in r["folds"]),
                 "equity":[[t,str(v)] for t,v in sampled],"warnings":payload["warnings"]}
        finish(ident,"completed",summary=summary)
    except Exception as exc:
        # No raw paths, credentials, or tracebacks in the HTTP response.
        finish(ident,"failed",type(exc).__name__+": input or computation rejected; inspect worker log")
        print(type(exc).__name__,str(exc),flush=True)
    return True

def worker():
    # A crashed job is never silently restarted. Single worker is enforced by file lock.
    import fcntl
    root=job_dir();root.mkdir(parents=True,exist_ok=True)
    with (root/".worker.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with closing(db()) as c,c:
            c.execute("UPDATE research_jobs SET status='interrupted',updated=?,message='Worker restarted' WHERE status='running'",(time.time(),))
        while True:
            if not run_one():time.sleep(2)

if __name__=="__main__":worker()
