"""Read-only paper observations; never start, recover or mutate the engine."""
import os
import json
import hashlib
import time
from pathlib import Path
from decimal import Decimal
from math import isfinite

def read_json(path, limit=32*1024*1024):
    with path.open("rb") as f:
        raw=f.read(limit+1)
    if len(raw)>limit: raise ValueError("snapshot too large")
    return json.loads(raw, parse_constant=lambda x: (_ for _ in ()).throw(ValueError("nonfinite JSON")))

def verified(envelope):
    s=envelope["state"]
    raw=json.dumps(s,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if s["version"]!=1 or hashlib.sha256(raw).hexdigest()!=envelope["sha256"]:
        raise ValueError("invalid checksum")
    return s

def number(value):
    if isinstance(value,bool): raise ValueError("invalid number")
    d=Decimal(str(value))
    if not d.is_finite(): raise ValueError("invalid number")
    return str(d)

def snapshot(directory=None, now_ms=None):
    root=Path(directory or os.environ.get("OKX_PAPER_READ_DIR","/paper-read"))
    now_ms=int(time.time()*1000) if now_ms is None else now_ms
    result={"mode":"offline_paper","state":"unknown","timestamp":None,"age_seconds":None,
            "account":None,"positions":None,"audit":None,"fills":None,"equity_history":None,
            "halted":None,"paused":None,"error_present":None,"order_commands":False,
            "checkpoint_state":"unknown"}
    try:
        r=read_json(root/"report.json")
        t=r["timestamp"]
        if r["mode"]!="offline_paper" or type(t) is not int or t<0 or t>now_ms:
            raise ValueError("invalid report identity or timestamp")
        account={k:number(v) for k,v in r["account"].items() if k in {"equity","free_margin","used_margin","realized","unrealized","fees","cash_adjustments","capital","margin"}}
        positions=[{"instrument":k,"quantity":number(v)} for k,v in r["positions"].items() if Decimal(number(v))!=0]
        audit=[{"order_id":str(x[0]),"reason":str(x[1])} for x in r["audit"][-100:]]
        if type(r["halted"]) is not bool: raise ValueError("invalid halted")
        paused=r.get("paused")
        if paused is not None and type(paused) is not bool: raise ValueError("invalid paused")
        age=(now_ms-t)/1000
        result.update(state="fresh" if age<=120 else "stale",timestamp=t,age_seconds=age,
                      account=account,positions=positions,audit=audit,halted=r["halted"],paused=paused,
                      error_present=r["error"] is not None)
    except FileNotFoundError: pass
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError):
        result["state"]="invalid"
    try:
        s=verified(read_json(root/"state.json"))
        sim=verified(json.loads(s["sim"]))
        orders={x["id"]:x for x in sim["orders"]}
        fills=[]
        for f in sim["fills"][-100:]:
            o=orders[f["order_id"]]
            fills.append({"order_id":f["order_id"],"instrument":o["instrument"],
                          "side":o["side"],"quantity":number(f["quantity"]),
                          "price":number(f["price"]),"fee":number(f["fee"]),
                          "timestamp_ms":f["timestamp_ms"]})
        result.update(fills=fills,checkpoint_state="checksum_ok")
    except FileNotFoundError: pass
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError):
        result["checkpoint_state"]="invalid"
    try:
        h=read_json(root/"equity_history.json")
        result["equity_history"]=[{"timestamp":t,"equity":number(e),"peak":number(p)} for t,e,p in h[-500:]]
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError): pass
    return result
