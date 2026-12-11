"""Persistent single-worker queue for offline scenario walk-forward research."""
import hashlib
import json
import os
import sqlite3
import time
import uuid
import shutil
from contextlib import closing, contextmanager
from pathlib import Path
from decimal import Decimal
from experiments import db as experiment_db
from strategy_catalog import catalog
from parameter_grid import expand

def db():
    c=experiment_db()
    c.execute("CREATE TABLE IF NOT EXISTS research_jobs (id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, message TEXT, summary TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS job_events (seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL, ts REAL NOT NULL, status TEXT NOT NULL, detail TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS job_progress (job_id TEXT PRIMARY KEY, done INTEGER NOT NULL, total INTEGER NOT NULL, stage TEXT NOT NULL)")
    return c

def event(c, ident, status, detail=None):
    c.execute("INSERT INTO job_events(job_id,ts,status,detail) VALUES (?,?,?,?)",(ident,time.time(),status,detail))

def inputs():
    return Path(os.getenv("OKX_RESEARCH_INPUTS","/research-inputs")).resolve()

def job_dir():
    return Path(os.getenv("OKX_RESEARCH_RESULTS","/ui-state/results"))

def manifest_for(plan, root=None, *, joint=False):
    """Only operator-provisioned scenario input; never use unapproved cost defaults."""
    root=Path(root or inputs()).resolve()
    if plan["method"]!="walk_forward":
        raise ValueError("Only walk-forward is supported")
    if len(plan["risks_pct"])!=1:
        raise ValueError("Select exactly one risk per run")
    market_types={}
    for market in plan["markets"]:
        for asset in plan["assets"]:
            name=asset+"-USDT"+("-SWAP" if market=="SWAP" else "")
            if name in market_types:raise ValueError("Separate SPOT and MARGIN jobs required")
            market_types[name]=market.lower() if plan.get("market_semantics_version")==2 else ("swap" if market=="SWAP" else "margin")
    names=list(market_types)
    if len(names)>(14 if joint else 2):
        raise ValueError("Instrument count exceeds scenario capacity")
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
        market=market_types[name]
        # Optional market-qualified keys distinguish the same underlying.
        entry=dict(config["instruments"].get(market.upper()+":"+name,config["instruments"].get(name,{})))
        if not entry:raise ValueError("Missing market scenario")
        spec=entry["spec"]
        if spec["market"]!=market: raise ValueError("Market specification mismatch")
        if not 1<=Decimal(str(spec["leverage"]))<=Decimal(str(plan["max_leverage"])): raise ValueError("Scenario leverage exceeds plan")
        item={"spec":spec,"candles":safe_file(entry["candles"])}
        if market=="swap":
            item.update(funding=safe_file(entry["funding"]),calendar=safe_file(entry["calendar"]))
        elif market=="margin":
            item["borrow_per_bar"]=entry["borrow_per_bar"]
        elif "borrow_per_bar" in entry:raise ValueError("Cash SPOT scenario cannot borrow")
        instruments[name]=item
    return {"mode":"scenario","start":plan["start"],"end":plan["holdout_start"],"holdout_start":plan["holdout_start"],
            "instruments":instruments,
            "candidates":candidates,
            "settings":{"train":train,"test":test,"warmup":warmup,"initial":str(plan["capital"])},
            "limits":{"risk":str(Decimal(str(plan["risks_pct"][0]))/100),"total_risk":"0.02","group_risk":"0.02","leverage":str(plan["max_leverage"]),"drawdown":str(Decimal(str(plan["max_drawdown_pct"]))/100)}}

def freeze_inputs(manifest):
    hashes={}
    for item in manifest["instruments"].values():
        for key in ("candles","funding","calendar"):
            if key not in item:continue
            path=Path(item[key]).resolve()
            if str(path) not in hashes:
                with path.open("rb") as f:hashes[str(path)]=hashlib.file_digest(f,"sha256").hexdigest()
    manifest["queued_input_sha256"]=hashes
    return manifest

@contextmanager
def queue_transaction():
    # Keep the database as the authority. Rollback removes only directories
    # created by this transaction; a process crash can still leave orphans.
    created=[]
    try:
        with closing(db()) as c,c:
            yield c,created
    except BaseException:
        # A failed commit may have an uncertain outcome. Never delete a
        # directory referenced by a committed row; if DB is unavailable,
        # leave it for recover() under the same write lock.
        try:
            with closing(db()) as c,c:
                c.execute("BEGIN IMMEDIATE")
                for dest in reversed(created):
                    if not c.execute("SELECT 1 FROM research_jobs WHERE id=?",(dest.name,)).fetchone():
                        shutil.rmtree(dest,ignore_errors=True)
        except (OSError,sqlite3.Error):
            pass
        raise


def create_job_directory(ident,created):
    dest=job_dir()/ident
    dest.mkdir(parents=True,exist_ok=False)
    created.append(dest)
    return dest

def enqueue(experiment_id):
    with queue_transaction() as (c,created):
        row=c.execute("SELECT payload FROM experiments WHERE id=?",(experiment_id,)).fetchone()
        if row is None: raise ValueError("Experiment not found")
        plan=json.loads(row[0])
        if plan.get("joint_risk") is True:
            manifests=[manifest_for({**plan,"risks_pct":[risk]},joint=True) for risk in plan["risks_pct"]]
        else:
            manifests=[manifest_for({**plan,"assets":[asset],"markets":[market],"risks_pct":[risk]}) for asset in plan["assets"] for market in plan["markets"] for risk in plan["risks_pct"]]
        # Freeze input hashes as well as configuration; cache repeated batch inputs.
        cache={}
        for manifest in manifests:
            keys=tuple(sorted({str(Path(v[k]).resolve()) for v in manifest['instruments'].values() for k in ('candles','funding','calendar') if k in v}))
            if keys not in cache:cache[keys]=freeze_inputs(manifest)['queued_input_sha256']
            manifest['queued_input_sha256']=cache[keys]
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COUNT(*) FROM research_jobs WHERE status IN ('queued','running','cancelling')").fetchone()[0]+len(manifests)>140:
            raise ValueError("Queue capacity reached")
        queued=[]
        for manifest in manifests:
            ident=uuid.uuid4().hex
            dest=create_job_directory(ident,created)
            (dest/"manifest.json").write_text(json.dumps(manifest,sort_keys=True,allow_nan=False))
            now=time.time()
            c.execute("INSERT INTO research_jobs VALUES (?,?,?,?,?,?,?)",(ident,experiment_id,"queued",now,now,None,None))
            event(c,ident,"queued")
            queued.append(ident)
        return {"id":queued[0],"job_ids":queued,"status":"queued","experiment_id":experiment_id}

def jobs():
    with closing(db()) as c:
        rows=c.execute("SELECT id,experiment_id,status,created,updated,message,summary FROM research_jobs ORDER BY created DESC LIMIT 500").fetchall()
        progress={r[0]:dict(done=r[1],total=r[2],stage=r[3]) for r in c.execute("SELECT job_id,done,total,stage FROM job_progress")}
    out=[]
    for r in rows:
        try:
            m=json.loads((job_dir()/r[0]/"manifest.json").read_text())
            instruments=list(m["instruments"]); risk=str(Decimal(m["limits"]["risk"])*100)
            evaluation=m.get("evaluation",{}).get("kind")
        except (OSError,ValueError,KeyError,ArithmeticError):
            instruments=[];risk=None;evaluation=None
        out.append(dict(id=r[0],experiment_id=r[1],status=r[2],created=r[3],updated=r[4],message=r[5],summary=json.loads(r[6]) if r[6] else None,progress=progress.get(r[0]),instruments=instruments,risk_pct=risk,evaluation=evaluation))
    return out

def claim():
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM research_jobs WHERE status IN ('running','cancelling')").fetchone(): return None
        row=c.execute("SELECT id FROM research_jobs WHERE status='queued' ORDER BY created,id LIMIT 1").fetchone()
        if row:
            c.execute("UPDATE research_jobs SET status='running',updated=? WHERE id=?",(time.time(),row[0]))
            event(c,row[0],"running")
            return row[0]

def finish(ident,status,message=None,summary=None):
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT status FROM research_jobs WHERE id=?",(ident,)).fetchone()
        if row is None or row[0] not in ("running","cancelling"):return
        if row[0]=="cancelling":status,message,summary="cancelled","Cancelled by operator",None
        c.execute("UPDATE research_jobs SET status=?,updated=?,message=?,summary=? WHERE id=?",(status,time.time(),message,json.dumps(summary,allow_nan=False) if summary is not None else None,ident))
        event(c,ident,status,message)

class Cancelled(Exception):pass

def checkpoint(ident,done,total,stage):
    (job_dir()/".heartbeat").touch()
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT status FROM research_jobs WHERE id=?",(ident,)).fetchone()
        if row is None or row[0]!="running":raise Cancelled()
        c.execute("INSERT OR REPLACE INTO job_progress VALUES (?,?,?,?)",(ident,done,total,stage))
        c.execute("UPDATE research_jobs SET updated=? WHERE id=?",(time.time(),ident))

def cancel(ident):
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT status FROM research_jobs WHERE id=?",(ident,)).fetchone()
        if row is None or row[0] not in ("queued","running"):raise ValueError("Job cannot be cancelled")
        status="cancelled" if row[0]=="queued" else "cancelling"
        c.execute("UPDATE research_jobs SET status=?,updated=? WHERE id=?",(status,time.time(),ident))
        event(c,ident,status)
        return {"id":ident,"status":status}

def retry(ident):
    with queue_transaction() as (c,created):
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT experiment_id,status FROM research_jobs WHERE id=?",(ident,)).fetchone()
        if row is None or row[1] not in ("failed","interrupted","cancelled"):raise ValueError("Job cannot be retried")
        if c.execute("SELECT COUNT(*) FROM research_jobs WHERE status IN ('queued','running','cancelling')").fetchone()[0]>=140:raise ValueError("Queue capacity reached")
        original=job_dir()/ident/"manifest.json"
        tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        sealed=any(c.execute("SELECT 1 FROM "+table+" WHERE job_id=?",(ident,)).fetchone() for table in ("evaluation_seals","holdout_windows") if table in tables)
        if sealed or json.loads(original.read_text()).get("evaluation",{}).get("kind")=="holdout":
            raise ValueError("Holdout cannot be retried")
        new=uuid.uuid4().hex;dest=create_job_directory(new,created)
        shutil.copyfile(original,dest/"manifest.json")
        now=time.time()
        c.execute("INSERT INTO research_jobs VALUES (?,?,?,?,?,?,?)",(new,row[0],"queued",now,now,None,None))
        event(c,new,"queued","Retry of "+ident)
        return {"id":new,"status":"queued"}

def events(ident):
    with closing(db()) as c:
        return [dict(ts=r[0],status=r[1],detail=r[2]) for r in c.execute("SELECT ts,status,detail FROM job_events WHERE job_id=? ORDER BY seq",(ident,))]

def recover():
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        # Enqueue/retry/evaluation hold the same write lock while creating files.
        # Remove only UUID-shaped orphan directories, never registered jobs.
        registered={r[0] for r in c.execute("SELECT id FROM research_jobs")}
        root=job_dir()
        if root.is_dir():
            for dest in root.iterdir():
                if (len(dest.name)==32 and all(ch in "0123456789abcdef" for ch in dest.name)
                        and dest.name not in registered and dest.is_dir() and not dest.is_symlink()):
                    # Preserve unexpected content for manual investigation.
                    if all(p.name=="manifest.json" and p.is_file() and not p.is_symlink() for p in dest.iterdir()):
                        shutil.rmtree(dest)
        for ident,status in c.execute("SELECT id,status FROM research_jobs WHERE status IN ('running','cancelling')").fetchall():
            state="cancelled" if status=="cancelling" else "interrupted"
            c.execute("UPDATE research_jobs SET status=?,updated=?,message='Worker restarted' WHERE id=?",(state,time.time(),ident))
            event(c,ident,state,"Worker restarted")

def verified_result(ident,summary):
    # The committed completion summary binds the exact result bytes.
    # Older, unsealed jobs are readable as historical observations only.
    expected=summary.get("result_sha256") if isinstance(summary,dict) else None
    if not isinstance(expected,str) or len(expected)!=64:
        raise ValueError("Completed result lacks integrity seal; rerun validation")
    raw=(job_dir()/ident/"result.json").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError("Completed result integrity mismatch")
    return json.loads(raw)

def run_one():
    ident=claim()
    if not ident:return False
    try:
        from research_cli import research
        dest=job_dir()/ident
        checkpoint(ident,0,0,"loading")
        payload=research(dest/"manifest.json",dest/"result.json",progress=lambda done,total,stage:checkpoint(ident,done,total,stage))
        with (dest/"result.json").open("rb") as result_file:
            result_sha256=hashlib.file_digest(result_file,"sha256").hexdigest()
        r=payload["result"]
        curve=r["equity"]
        stride=max(1,(len(curve)+499)//500)
        sampled=curve[::stride]
        if curve and sampled[-1]!=curve[-1]:sampled.append(curve[-1])
        if payload["mode"]!="scenario_only":
            initial=Decimal(payload["manifest"]["settings"]["initial"])
            summary={"mode":payload["mode"],"scenario":payload["manifest"]["evaluation"]["scenario"],"initial":str(initial),"final":str(r["final"]),"max_dd":str(r["max_dd"]),"sharpe":r["sharpe"],"halted":r["halted"],"profit_factor":str(r["profit_factor"]) if r["profit_factor"] is not None else None,"trade_count":len(r["trades"]),"folds":0,"selected_folds":0,"equity":[[t,str(v)] for t,v in sampled],"warnings":payload["warnings"]}
            summary["fixed_candidate_qualified"]=r["fixed_candidate_qualified"]
            summary["fixed_candidate_trade_count"]=r["fixed_candidate_trade_count"]
            summary["result_sha256"]=result_sha256
            finish(ident,"completed",summary=summary)
            return True
        summary={"mode":"scenario_only","risk_pct":str(Decimal(payload["manifest"]["limits"]["risk"])*100),"initial":str(r["initial"]),"final":str(r["final"]),
                 "max_dd":str(r["max_dd"]),"sharpe":r["sharpe"],"halted":r["halted"],
                 "candidate_count":len(payload["manifest"]["candidates"]),"folds":len(r["folds"]),"selected_folds":sum(f["selected"] is not None for f in r["folds"]),
                 "equity":[[t,str(v)] for t,v in sampled],"warnings":payload["warnings"]}
        from result_analysis import metrics
        summary.update(metrics(payload))
        summary["result_sha256"]=result_sha256
        finish(ident,"completed",summary=summary)
    except Cancelled:
        finish(ident,"cancelled","Cancelled by operator")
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
        recover()
        while True:
            (root/".heartbeat").touch()
            if not run_one():time.sleep(2)

if __name__=="__main__":worker()
