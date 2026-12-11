"""Read-only paper observations; never start, recover or mutate the engine."""
import os
import json
import hashlib
import time
import sqlite3
from contextlib import closing
from pathlib import Path
from decimal import Decimal
from math import isfinite

def read_json(path, limit=32*1024*1024):
    with path.open("rb") as f:
        raw=f.read(limit+1)
    if len(raw)>limit: raise ValueError("snapshot too large")
    return json.loads(raw, parse_constant=lambda x: (_ for _ in ()).throw(ValueError("nonfinite JSON")))

def verified(envelope,versions=(1,)):
    s=envelope["state"]
    raw=json.dumps(s,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if type(s["version"]) is not int or s["version"] not in versions or hashlib.sha256(raw).hexdigest()!=envelope["sha256"]:
        raise ValueError("invalid checksum")
    return s

def number(value):
    if isinstance(value,bool): raise ValueError("invalid number")
    d=Decimal(str(value))
    if not d.is_finite(): raise ValueError("invalid number")
    return str(d)

def fill_view(f, cutoff):
    if (type(f["timestamp_ms"]) is not int or not 0<=f["timestamp_ms"]<=cutoff
        or type(f["side"]) is not int or f["side"] not in (-1,1)
        or any(not isinstance(f[k],str) or not f[k] for k in ("order_id","instrument"))):
        raise ValueError("invalid fill")
    quantity,price,fee=(number(f[k]) for k in ("quantity","price","fee"))
    if Decimal(quantity)<=0 or Decimal(price)<=0 or Decimal(fee)<0:
        raise ValueError("invalid fill amounts")
    return {"order_id":f["order_id"],"instrument":f["instrument"],"side":f["side"],
            "quantity":quantity,"price":price,"fee":fee,"timestamp_ms":f["timestamp_ms"]}

def snapshot(directory=None, now_ms=None):
    root=Path(directory or os.environ.get("OKX_PAPER_READ_DIR","/paper-read"))
    now_ms=int(time.time()*1000) if now_ms is None else now_ms
    result={"mode":"offline_paper","state":"unknown","timestamp":None,"age_seconds":None,
            "account":None,"positions":None,"audit":None,"fills":None,"equity_history":None,
            "halted":None,"paused":None,"error_present":None,"order_commands":False,
            "checkpoint_state":"unknown","snapshot_consistency":"unverified","checkpoint_match":None}
    report_checkpoint=None
    try:
        r=read_json(root/"report.json")
        coherent=False
        if "snapshot_version" in r or "snapshot_sha256" in r:
            digest=r["snapshot_sha256"]
            raw=json.dumps({k:v for k,v in r.items() if k!="snapshot_sha256"},sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            if type(r["snapshot_version"]) is not int or r["snapshot_version"]!=1 or hashlib.sha256(raw).hexdigest()!=digest: raise ValueError("invalid observation checksum")
            coherent=True
            report_checkpoint=r.get('checkpoint_sha256')
            if report_checkpoint is not None and (not isinstance(report_checkpoint,str) or len(report_checkpoint)!=64 or any(ch not in '0123456789abcdef' for ch in report_checkpoint)):
                raise ValueError('invalid checkpoint reference')
        t=r["timestamp"]
        if r["mode"]!="offline_paper" or type(t) is not int or t<0 or t>now_ms:
            raise ValueError("invalid report identity or timestamp")
        account={k:number(v) for k,v in r["account"].items() if k in {"equity","free_margin","used_margin","realized","unrealized","fees","cash_adjustments","capital","margin"}}
        if "equity" not in account:raise ValueError("missing equity")
        positions=[{"instrument":k,"quantity":number(v)} for k,v in r["positions"].items() if Decimal(number(v))!=0]
        audit=[{"order_id":str(x[0]),"reason":str(x[1])} for x in r["audit"][-100:]]
        if type(r["halted"]) is not bool: raise ValueError("invalid halted")
        paused=r.get("paused")
        if paused is not None and type(paused) is not bool: raise ValueError("invalid paused")
        fills=None
        if coherent:
            if not isinstance(r["fills"],list) or len(r["fills"])>100:raise ValueError("invalid fill preview")
            fills=[fill_view(f,t) for f in r["fills"]]
            peak=Decimal(number(r["peak"]))
            if peak<=0 or peak<Decimal(account["equity"]):raise ValueError("invalid peak")
        age=(now_ms-t)/1000
        result.update(state="fresh" if age<=120 else "stale",timestamp=t,age_seconds=age,
                      account=account,positions=positions,audit=audit,halted=r["halted"],paused=paused,
                      error_present=r["error"] is not None,fills=fills,snapshot_consistency="verified" if coherent else "legacy_unverified")
    except FileNotFoundError: pass
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError):
        result["state"]="invalid"
    try:
        checkpoint=read_json(root/"state.json")
        s=verified(checkpoint,(1,2))
        fills=[]
        if s["version"]==2:
            head=s["history_head"]
            # Verify the referenced head cheaply. Full ancestry and replay are
            # validated by the engine at restore, never on every UI poll.
            if head is not None:
                db=root/"state.json.history.sqlite"
                with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=0.25)) as c:
                    row=c.execute("SELECT payload FROM segments WHERE digest=?",(head,)).fetchone()
                    if row is None or hashlib.sha256(row[0]).hexdigest()!=head: raise ValueError("invalid history head")
            recent=s["history_preview"]
            if not isinstance(recent,list) or len(recent)>100 or (head is None and recent): raise ValueError("invalid history preview")
        else:
            sim=verified(json.loads(s["sim"]))
            orders={x["id"]:x for x in sim["orders"]}
            recent=[dict(**f,instrument=orders[f["order_id"]]["instrument"],side=orders[f["order_id"]]["side"]) for f in sim["fills"][-100:]]
        fills=[fill_view(f,now_ms) for f in recent]
        result.update(checkpoint_state="checksum_ok",checkpoint_format=s["version"])
        if result["state"] in ("fresh","stale") and report_checkpoint is not None:
            result["checkpoint_match"]=report_checkpoint==checkpoint["sha256"]
            if not result["checkpoint_match"]: result["snapshot_consistency"]="checkpoint_mismatch"
        # Never combine a current report with independently changing fills.
        if result["state"]=="unknown": result["fills"]=fills
    except FileNotFoundError: pass
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError,sqlite3.Error):
        result["checkpoint_state"]="invalid"
    try:
        h=read_json(root/"equity_history.json")
        if not isinstance(h,list): raise ValueError("invalid equity history")
        samples=[]
        previous=-1
        for t,e,p in h:
            equity,peak=number(e),number(p)
            if type(t) is not int or t<=previous or Decimal(peak)<=0 or Decimal(peak)<Decimal(equity):
                raise ValueError("invalid equity history sample")
            previous=t
            if t<=now_ms and (result["timestamp"] is None or t<=result["timestamp"]):
                samples.append({"timestamp":t,"equity":equity,"peak":peak})
        result["equity_history"]=samples[-500:]
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError): pass
    return result
