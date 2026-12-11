"""Read-only OKX public candle collector. No credentials or order endpoints."""
import argparse, csv, json, time, urllib.parse, urllib.request, urllib.error, os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
BASE=os.environ.get('OKX_API_BASE', 'https://openapi.okx.com').rstrip('/')
HEADERS={'User-Agent':'curl/8.0','Accept':'application/json'}
BARS={'5m':300000,'15m':900000,'1H':3600000,'4H':14400000,'1Dutc':86400000}
FIELDS=['ts','open','high','low','close','vol','volCcy','volCcyQuote','confirm']
ASSETS=('BTC','ETH','SOL','BNB','XRP','DOT','LINK')
def public_get(path, params, base=BASE):
    parsed=urllib.parse.urlsplit(base)
    if parsed.scheme!='https' or parsed.netloc not in ('openapi.okx.com','www.okx.com','eea.okx.com','us.okx.com') or parsed.path not in ('','/') or parsed.query or parsed.fragment:
        raise ValueError('invalid OKX HTTPS API base')
    url=base.rstrip('/')+path+'?'+urllib.parse.urlencode(params)
    for i in range(4):
        delay=2**i
        try:
            request=urllib.request.Request(url,headers=HEADERS)
            with urllib.request.urlopen(request,timeout=20) as r: payload=json.load(r)
            if payload.get('code')=='0': return payload['data']
            if payload.get('code') not in ('50011','50040'): raise ValueError(payload)
        except urllib.error.HTTPError as exc:
            if exc.code==403:
                raise RuntimeError('OKX HTTP 403: access denied; check API domain and network policy') from exc
            if exc.code not in (429,500,502,503,504) or i==3: raise
            retry=exc.headers.get('Retry-After','') if exc.headers else ''
            if retry.isdigit(): delay=max(delay,min(int(retry),60))
        except (OSError,TimeoutError):
            if i==3: raise
        if i<3: time.sleep(delay)
    raise RuntimeError('API retry limit exceeded')
def epoch_ms(value):
    """Accept integer milliseconds or ASCII decimal strings; never truncate."""
    if type(value) is not int and not (isinstance(value,str) and value.isascii() and value.isdecimal()):
        raise ValueError('invalid millisecond timestamp')
    t=int(value)
    if not 0<=t<=2**63-1:raise ValueError('timestamp out of bounds')
    return t

def collect(inst,bar,start,end,get=public_get):
    if bar not in BARS or start>=end: raise ValueError('invalid range or bar')
    cursor=end; found={}
    while cursor>start:
        page=get('/api/v5/market/history-candles',{'instId':inst,'bar':bar,'after':str(cursor),'limit':'100'})
        if not page: break
        if any(len(r)!=9 for r in page):raise ValueError('unexpected candle schema')
        stamps=[epoch_ms(r[0]) for r in page]
        oldest=min(stamps)
        if oldest>=cursor: raise RuntimeError('pagination stalled')
        if any(t>=cursor for t in stamps): raise ValueError('candle outside requested cursor')
        for r in page:
            if len(r)!=9: raise ValueError('unexpected candle schema')
            ts=epoch_ms(r[0])
            if start<=ts<end and r[8]=='1':
                if ts in found and found[ts]!=r: raise ValueError('conflicting duplicate')
                found[ts]=r
        cursor=oldest; time.sleep(.15)
    return [found[k] for k in sorted(found)]
def validate(rows,bar,start,end):
    step=BARS[bar]; ts=[]
    for r in rows:
        if len(r)!=9:raise ValueError("invalid candle schema")
        t=epoch_ms(r[0]); o,h,l,c=map(Decimal,r[1:5]); volumes=list(map(Decimal,r[5:8]))
        if not all(v.is_finite() for v in (o,h,l,c,*volumes)):raise ValueError("nonfinite candle")
        if not (start<=t<end and t%step==0 and r[8]=='1' and 0<l<=min(o,c)<=max(o,c)<=h and all(v>=0 for v in volumes)): raise ValueError(f'invalid candle {t}')
        ts.append(t)
    if ts!=sorted(set(ts)): raise ValueError('unordered or duplicate timestamps')
    expected=max(0,(end-1)//step-(start+step-1)//step+1)
    return {'rows':len(ts),'expected':expected,'missing':expected-len(ts),'first':ts[0] if ts else None,'last':ts[-1] if ts else None,'complete':len(ts)==expected}
def ms(s):
    dt=datetime.fromisoformat(s.replace('Z','+00:00'))
    if dt.tzinfo is None:dt=dt.replace(tzinfo=timezone.utc)
    delta=dt-datetime(1970,1,1,tzinfo=timezone.utc)
    if delta.microseconds%1000:raise ValueError('sub-millisecond date')
    return epoch_ms((delta.days*86400+delta.seconds)*1000+delta.microseconds//1000)
def main():
    p=argparse.ArgumentParser(); p.add_argument('--instrument',required=True); p.add_argument('--bar',choices=BARS,required=True); p.add_argument('--start',required=True);p.add_argument('--end',required=True);p.add_argument('--out',required=True);p.add_argument('--base',default=BASE); a=p.parse_args()
    start,end=ms(a.start),ms(a.end); out=Path(a.out); out.parent.mkdir(parents=True,exist_ok=True)
    rows=collect(a.instrument,a.bar,start,end,lambda path,params:public_get(path,params,a.base)); report=validate(rows,a.bar,start,end)
    report.update(instrument=a.instrument,bar=a.bar,start=start,end=end,source=a.base)
    tmp=out.with_suffix(out.suffix+'.tmp')
    with tmp.open('w',newline='') as f: w=csv.writer(f);w.writerow(FIELDS);w.writerows(rows)
    os.replace(tmp,out);out.with_suffix('.quality.json').write_text(json.dumps(report,indent=2));print(json.dumps(report));return 0 if report['complete'] else 2
if __name__=='__main__': raise SystemExit(main())
