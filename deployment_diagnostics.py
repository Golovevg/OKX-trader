"""Offline, read-only deployment diagnostics. Never opens exchange connections."""
import argparse
import importlib.metadata
import json
import os
import platform
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

def inspect_db(path):
    if not path.is_file():return {"state":"missing"}
    try:
        # URI mode=ro prevents accidental DB creation; immutable is deliberately
        # not used because a running database may have WAL changes.
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as c:
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            result={"state":"ok" if c.execute("PRAGMA quick_check(1)").fetchone()[0]=="ok" else "integrity_error"}
            required={"capital_state","capital_reservations","intents","order_state","order_events"}
            missing=required-tables
            if missing:return {"state":"schema_incomplete","missing_tables":sorted(missing)}
            if "capital_state" in tables:
                r=c.execute("SELECT policy IS NOT NULL,halted FROM capital_state WHERE singleton=1").fetchone()
                if r is None:return {"state":"schema_incomplete","missing_state":True}
                if type(r[1]) is not int or r[1] not in (0,1):return {"state":"invalid_state"}
                result["policy_configured"]=bool(r[0])
                result["halted"]=bool(r[1])
            if "capital_reservations" in tables:
                result["held_reservations"]=c.execute("SELECT count(*) FROM capital_reservations WHERE state='held'").fetchone()[0]
            if "order_state" in tables:
                result["unresolved_orders"]=c.execute("SELECT count(*) FROM order_state WHERE state NOT IN ('filled','canceled','mmp_canceled')").fetchone()[0]
            return result
    except (sqlite3.Error,OSError,ValueError):return {"state":"unreadable"}

def report(workspace):
    root=Path(workspace)
    exists=root.is_dir()
    names=("data/history_2y","research_inputs","paper_state","config","demo_state")
    folders={name:(root/name).is_dir() for name in names}
    try:ws=importlib.metadata.version("websockets")
    except importlib.metadata.PackageNotFoundError:ws=None
    db=inspect_db(root/"demo_state"/"capital.sqlite")
    free=shutil.disk_usage(root).free if exists else None
    issues=[]
    if not exists:issues.append("workspace_missing")
    elif not os.access(root,os.W_OK):issues.append("workspace_not_writable")
    for name in names:
        if not folders[name]:issues.append("missing:"+name)
    if db["state"]!="ok":issues.append("capital_db:"+db["state"])
    if ws!="15.0.1":issues.append("optional_demo_websocket_dependency_missing_or_different")
    if free is not None and free<1024**3:issues.append("disk_free_below_1GiB")
    return {"python":platform.python_version(),"architecture":platform.machine(),
            "workspace_exists":exists,"workspace_writable":exists and os.access(root,os.W_OK),
            "free_bytes":free,"folders":folders,"capital":db,"websockets_version":ws,
            "issues":issues,"exchange_checked":False,"trading_enabled":False,
            "deployment_preflight_ok":not issues,"live_ready":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--workspace",default="/work");p.add_argument("--strict",action="store_true");a=p.parse_args()
    result=report(a.workspace)
    print(json.dumps(result,indent=2))
    return 2 if a.strict and not result["deployment_preflight_ok"] else 0
if __name__=="__main__":sys.exit(main())
