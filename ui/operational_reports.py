"""Offline research status and export."""
import csv
import io
import time
import sqlite3
from contextlib import closing
from decimal import Decimal
from research_jobs import db,job_dir
from result_analysis import comparison

def queue_report():
    try:
        with closing(db()) as c:
            c.execute("BEGIN")
            counts=dict(c.execute("SELECT status,COUNT(*) FROM research_jobs GROUP BY status"))
            failures=[dict(id=r[0],message=r[1],updated=r[2]) for r in c.execute("SELECT id,message,updated FROM research_jobs WHERE status IN ('failed','interrupted') ORDER BY updated DESC LIMIT 20")]
    except (OSError,sqlite3.Error):
        return dict(state="unavailable",heartbeat_age_seconds=None,counts={},failures=[])
    try:
        age=time.time()-(job_dir()/".heartbeat").stat().st_mtime
        state="invalid" if age<0 else "recent_heartbeat" if age<=15 else "stale"
        if age<0: age=None
    except OSError:age=None;state="unknown"
    return dict(state=state,heartbeat_age_seconds=age,counts=counts,failures=failures)

def export_csv():
    buf=io.StringIO();w=csv.writer(buf)
    fields=["scope","rank","id","instruments","risk_pct","return_pct","max_dd","sharpe","trade_count","profit_factor","profit_factor_state","halted"]
    w.writerow(fields)
    for group in comparison()["groups"]:
        for r in group["rows"]:
            w.writerow([group["scope"],r.get("rank"),r["id"],";".join(r["instruments"]),*[r.get(k) for k in fields[4:]]])
    return buf.getvalue()

def shortlist():
    out=[]
    for group in comparison()["groups"]:
        for r in group["rows"]:
            pf=r.get("profit_factor")
            if r["eligible"] and r["trade_count"]>=3 and r.get("sharpe") is not None and r["sharpe"]>=1 and (pf is not None and Decimal(pf)>=Decimal("1.5") or r["profit_factor_state"]=="no_losses"):
                out.append({"id":r["id"],"scope":group["scope"],"status":"validation_candidate","paper_authorized":False,"required":["stress_review","holdout_review","joint_risk_review","operator_approval"]})
    return out
