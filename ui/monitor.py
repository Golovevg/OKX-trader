"""Read-only inventory of fixed research history and persisted observations."""
import json
import os
import sqlite3
import time
from math import isfinite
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

def validated_performance(p):
    if not isinstance(p,dict): return None
    counts=('window','checkpoint_successes','checkpoint_failures','checkpoint_samples')
    if any(type(p.get(k)) is not int or p[k]<0 for k in counts) or p['window']<1 or p['checkpoint_samples']>min(p['window'],p['checkpoint_successes']): return None
    def nonnegative(v): return type(v) in (int,float) and 0<=v<=1e18 and isfinite(v)
    durations=('checkpoint_last_ms','checkpoint_p95_ms','process_sample_age_ms')
    size=p.get('checkpoint_bytes')
    if size is not None and (type(size) is not int or size<0): return None
    if any(p.get(k) is not None and not nonnegative(p[k]) for k in durations): return None
    proc=p.get('process')
    if proc is not None:
        fields=('cpu_seconds','peak_rss_bytes','rss_bytes','write_bytes','output_blocks')
        if not isinstance(proc,dict) or not nonnegative(proc.get('cpu_seconds')) or any(proc.get(k) is not None and (type(proc[k]) is not int or proc[k]<0) for k in fields[1:]): return None
        rates=('cpu_percent_one_core','write_bytes_per_second')
        if any(proc.get(k) is not None and not nonnegative(proc[k]) for k in rates): return None
        proc={k:proc.get(k) for k in (*fields,*rates)}
    return {**{k:p[k] for k in counts},**{k:p.get(k) for k in durations},'checkpoint_bytes':size,'process':proc}

def validated_market(m):
    if not isinstance(m,dict): return None
    keys=('expected','observed','fresh','errors','max_age_ms')
    if any(type(m.get(k)) is not int or m[k]<0 for k in keys) or not 0<=m['fresh']<=m['observed']<=m['expected'] or m['errors']>m['expected'] or m['max_age_ms']<=0: return None
    age=m.get('oldest_age_ms')
    if age is not None and (type(age) is not int or age<0): return None
    state='book_poll_error' if m['errors'] else 'book_stale' if m['fresh']<m['observed'] else 'book_observed' if m['expected'] and m['fresh']==m['expected'] else 'book_partial' if m['observed'] else 'unknown'
    if m.get('state')!=state or (state=='book_observed' and (age is None or age>m['max_age_ms'])): return None
    return {**{k:m[k] for k in keys},'oldest_age_ms':age,'state':state}

def engine_observation(s,bridge=None,probe_state='not_configured'):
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
    result=dict(state=state,report_state=state,timestamp=s['timestamp'],age_seconds=s['age_seconds'],source='paper_report',paused=s['paused'],liveness_verified=False,snapshot_consistency=s.get('snapshot_consistency','unverified'),checkpoint_match=s.get('checkpoint_match'),
                process_state=probe_state,worker_alive=None,shutdown_requested=None,bridge_paused=None,bridge_halted=None,bridge_error_present=None,archive_ok=None,
                cycle_in_progress=None,cycle_elapsed_ms=None,last_cycle_age_ms=None,last_cycle_duration_ms=None,interval_ms=None,performance=None,market=None)
    if bridge is None: return result
    flags=('paused','halted','worker_alive','shutdown_requested','error_present','cycle_in_progress')
    times=('cycle_elapsed_ms','last_cycle_age_ms','last_cycle_duration_ms')
    if not isinstance(bridge,dict) or bridge.get('mode')!='offline_paper' or bridge.get('live_trading') is not False or any(type(bridge.get(k)) is not bool for k in flags) or any(bridge.get(k) is not None and (type(bridge[k]) is not int or bridge[k]<0) for k in times) or type(bridge.get('interval_ms')) is not int or bridge['interval_ms']<=0 or (bridge.get('archive_ok') is not None and type(bridge['archive_ok']) is not bool) or bridge['cycle_in_progress']!=(bridge.get('cycle_elapsed_ms') is not None) or (bridge.get('last_cycle_age_ms') is None)!=(bridge.get('last_cycle_duration_ms') is None):
        result['process_state']='invalid_bridge'
        return result
    result.update(source='paper_bridge_and_report',liveness_verified=True,process_state='responding',worker_alive=bridge['worker_alive'],shutdown_requested=bridge['shutdown_requested'],bridge_paused=bridge['paused'],bridge_halted=bridge['halted'],bridge_error_present=bridge['error_present'],archive_ok=bridge.get('archive_ok'),cycle_in_progress=bridge['cycle_in_progress'],interval_ms=bridge['interval_ms'],**{k:bridge.get(k) for k in times})
    result['performance']=validated_performance(bridge.get('performance'))
    result['market']=validated_market(bridge.get('market'))
    # Process response proves reachability, not healthy trading or a fresh poll.
    if bridge['shutdown_requested']: result['process_state']='shutdown_requested'
    elif not bridge['worker_alive']: result['process_state']='worker_stopped'
    elif bridge['halted']: result['process_state']='risk_halted'
    elif bridge.get('archive_ok') is False: result['process_state']='archive_unavailable'
    elif bridge['error_present']: result['process_state']='worker_error'
    elif bridge['last_cycle_age_ms'] is None: result['process_state']='awaiting_first_cycle'
    elif state=='recent_report' and (bridge['paused'] or bridge['halted']) or state=='paused' and not bridge['paused']:
        result['process_state']='report_disagreement'
    return result

def monitor(bridge=None,probe_state='not_configured'):
    s=snapshot()
    q=queue_report()
    observation=engine_observation(s,bridge,probe_state)
    return dict(observed_at=int(time.time()*1000),ui="ok",paper_report=s["state"],
                paper_timestamp=s["timestamp"],paper_halted=s["halted"],paper_paused=s["paused"],paper_error_present=s["error_present"],
                checkpoint=s["checkpoint_state"],history=history(),registry=registry(),
                engine=observation["state"],engine_observation=observation,exchange=observation["market"]["state"] if observation["market"] else "unknown",telegram="not_integrated",
                ai="not_integrated",worker=q["state"],research_queue=q,live_trading=False)
