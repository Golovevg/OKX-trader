"""Read-only funding history and current instrument snapshots. Never place orders."""
import argparse, json, os, time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from okx_data import public_get, BASE


def timestamp(value):
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp()*1000)


def decimal(value, positive=False):
    d = Decimal(str(value))
    if not d.is_finite() or (positive and d <= 0):
        raise ValueError('invalid numeric field')
    return d


def funding(inst, start, end, get=public_get, pause=time.sleep):
    if start >= end or not inst.endswith('-SWAP'):
        raise ValueError('invalid funding request')
    cursor = end
    rows = {}
    reached_start = False
    while cursor > start:
        page = get('/api/v5/public/funding-rate-history', {'instId':inst, 'after':str(cursor), 'limit':'100'})
        if not page:
            break
        oldest = min(int(r['fundingTime']) for r in page)
        if oldest >= cursor:
            raise ValueError('funding pagination stalled')
        for r in page:
            t = int(r['fundingTime'])
            if r['instId'] != inst or t <= 0 or t >= cursor:
                raise ValueError('invalid funding identity or timestamp')
            if start <= t < end:
                rate = decimal(r['realizedRate'])
                if t in rows and Decimal(rows[t]['realizedRate']) != rate:
                    raise ValueError('conflicting funding record')
                rows[t] = {'instId':inst, 'fundingTime':t, 'realizedRate':str(rate)}
        cursor = oldest
        reached_start = cursor <= start
        pause(.25)
    records = [rows[t] for t in sorted(rows)]
    gaps = [b['fundingTime']-a['fundingTime'] for a,b in zip(records, records[1:])]
    return {'instrument':inst,'start':start,'end':end,'reached_start':reached_start,
            'coverage_verified':False,'observed_intervals_ms':sorted(set(gaps)),
            'records':records}


def instruments(kind, get=public_get):
    if kind not in ('SPOT','SWAP'):
        raise ValueError('unsupported type')
    raw = get('/api/v5/public/instruments', {'instType':kind})
    seen=set(); records=[]
    for r in raw:
        if r['instType'] != kind or r['instId'] in seen:
            raise ValueError('invalid instrument identity')
        seen.add(r['instId'])
        for field in ('lotSz','minSz','tickSz'):
            decimal(r[field], True)
        if kind == 'SWAP':
            decimal(r['ctVal'], True)
        records.append(dict(r))
    return {'instrument_type':kind,'observed_at':datetime.now(timezone.utc).isoformat(),
            'historical_specs_verified':False,'records':records}


def atomic_json(path, data):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')
    os.replace(tmp,p)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',default=BASE); sub=p.add_subparsers(dest='command',required=True)
    f=sub.add_parser('funding'); f.add_argument('--instrument',required=True);f.add_argument('--start',required=True);f.add_argument('--end',required=True);f.add_argument('--out',required=True)
    i=sub.add_parser('instruments');i.add_argument('--type',choices=('SPOT','SWAP'),required=True);i.add_argument('--out',required=True)
    a=p.parse_args(); get=lambda path,params:public_get(path,params,a.base)
    result=funding(a.instrument,timestamp(a.start),timestamp(a.end),get) if a.command=='funding' else instruments(a.type,get)
    result['source']=a.base; atomic_json(a.out,result)
    print(json.dumps({k:v for k,v in result.items() if k!='records'}))
    return 2 if a.command=='funding' and not result['reached_start'] else 0

if __name__=='__main__': raise SystemExit(main())
