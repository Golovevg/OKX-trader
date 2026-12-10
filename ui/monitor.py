"""Read-only inventory of fixed research history and persisted observations."""
import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from terminal import snapshot, read_json
from combinations import connect
from operational_reports import queue_report

ASSETS=("BTC","ETH","SOL","BNB","XRP","DOT","LINK")
START=int(datetime(2024,12,9,tzinfo=timezone.utc).timestamp()*1000)
END=int(datetime(2026,12,9,tzinfo=timezone.utc).timestamp()*1000)
STEP=300000
EXPECTED=(END-START)//STEP

def history(root=None):
    root=Path(root or os.environ.get("OKX_HISTORY_READ_DIR","/history-read"))
    items=[]
    for suffix in ("-SWAP",""):
        for asset in ASSETS:
            inst=asset+"-USDT"+suffix
            stem=root/(inst+"_5m")
            db=Path(str(stem)+".csv.sqlite")
            quality=Path(str(stem)+".quality.json")
            item=dict(instrument=inst,rows=None,expected=EXPECTED,state="unknown",quality_verified=False,complete_reported=False)
            try:
                # Read committed rows; never use immutable=1 against a live writer.
                if db.is_file():
                    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=0.25)) as c:
                        c.execute("PRAGMA query_only=ON")
                        c.execute("BEGIN")
                        ids=c.execute("SELECT id,cursor FROM state").fetchall()
                        if len(ids)!=1 or json.loads(ids[0][0])!=[inst,"5m",START,END]:
                            raise ValueError("identity mismatch")
                        count,lo,hi=c.execute("SELECT COUNT(*),MIN(ts),MAX(ts) FROM candles").fetchone()
                        if not 0<=count<=EXPECTED or (count and not START<=lo<=hi<END):
                            raise ValueError("count mismatch")
                        item.update(rows=count,state="checkpoint")
                if quality.is_file():
                    q=read_json(quality,65536)
                    if (q.get("instrument"),q.get("bar"),q.get("start"),q.get("end"))!=(inst,"5m",START,END):
                        raise ValueError("quality identity")
                    n=q["rows"]
                    if type(n) is not int or not 0<=n<=EXPECTED or q["expected"]!=EXPECTED or q["missing"]!=EXPECTED-n:
                        raise ValueError("quality count")
                    if item["rows"] is not None and n!=item["rows"]:
                        raise ValueError("quality/checkpoint mismatch")
                    item.update(rows=n,state="reported")
                    if q["complete"] is True and n==EXPECTED and Path(str(stem)+".csv").is_file():
                        item.update(state="complete_reported",complete_reported=True)
            except sqlite3.OperationalError:
                item.update(state="unavailable",rows=None,quality_verified=False)
            except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.DatabaseError):
                item.update(state="invalid",rows=None,quality_verified=False)
            items.append(item)
    return dict(start="2024-12-09",end_exclusive="2026-12-09",bar="5m",items=items,
                observed_rows=sum(x["rows"] or 0 for x in items),
                known_instruments=sum(x["rows"] is not None for x in items),
                expected_rows=EXPECTED*len(items),
                reported_complete=sum(x["complete_reported"] for x in items),
                worker_state="unknown")

def registry():
    try:
        with closing(connect()) as c:
            tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            return {k:c.execute("SELECT COUNT(*) FROM "+t).fetchone()[0] if t in tables else 0
                    for k,t in (("combinations","combinations"),("experiments","experiments"),("portfolios","ui_portfolios"))}
    except (OSError,sqlite3.Error):
        return None

def engine_observation(s):
    # A persisted observation is not a process liveness or exchange check.
    state=s['state']
    if state=='fresh':
        state='halted' if s['halted'] else 'error_reported' if s['error_present'] else 'paused' if s['paused'] is True else 'recent_report'
        if s['checkpoint_state']=='invalid': state='invalid'
        elif state in ('recent_report','paused'):
            if s.get('checkpoint_match') is False: state='checkpoint_mismatch'
            elif s.get('snapshot_consistency')!='verified': state='unverified_report'
            elif s['checkpoint_state']!='checksum_ok': state='checkpoint_unavailable'
            elif s.get('checkpoint_match') is not True: state='unverified_report'
    return dict(state=state,timestamp=s['timestamp'],age_seconds=s['age_seconds'],source='paper_report',paused=s['paused'],liveness_verified=False,snapshot_consistency=s.get('snapshot_consistency','unverified'),checkpoint_match=s.get('checkpoint_match'))

def monitor():
    s=snapshot()
    q=queue_report()
    return dict(observed_at=int(time.time()*1000),ui="ok",paper_report=s["state"],
                paper_timestamp=s["timestamp"],paper_halted=s["halted"],paper_paused=s["paused"],paper_error_present=s["error_present"],
                checkpoint=s["checkpoint_state"],history=history(),registry=registry(),
                engine=engine_observation(s)["state"],engine_observation=engine_observation(s),exchange="unknown",telegram="not_integrated",
                ai="not_integrated",worker=q["state"],research_queue=q,live_trading=False)
