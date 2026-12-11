"""Transactional, resumable public candle download; no trading endpoints."""
import argparse, csv, json, os, sqlite3, time
from contextlib import closing
from pathlib import Path
from okx_data import BARS, FIELDS, BASE, public_get, validate, ms, epoch_ms


def download(db, inst, bar, start, end, get=public_get, pause=.15):
    if bar not in BARS or start>=end or start%BARS[bar] or end%BARS[bar]:
        raise ValueError('range must align with candle grid')
    identity=json.dumps([inst,bar,start,end])
    with closing(sqlite3.connect(db)) as c:
        c.execute('CREATE TABLE IF NOT EXISTS state (id TEXT PRIMARY KEY, cursor INTEGER NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS candles (ts INTEGER PRIMARY KEY, row TEXT NOT NULL)')
        state=c.execute('SELECT id,cursor FROM state').fetchall()
        if state and (len(state)!=1 or state[0][0]!=identity): raise ValueError('checkpoint identity mismatch')
        if not state:
            c.execute('INSERT INTO state VALUES (?,?)',(identity,end)); c.commit()
        cursor=state[0][1] if state else end
        while cursor>start:
            page=get('/api/v5/market/history-candles',{'instId':inst,'bar':bar,'after':str(cursor),'limit':'100'})
            if not page: raise RuntimeError('history exhausted before start; checkpoint preserved')
            if any(len(r)!=9 for r in page): raise ValueError('unexpected candle schema')
            stamps=[epoch_ms(r[0]) for r in page]
            oldest=min(stamps)
            if oldest>=cursor: raise RuntimeError('pagination stalled')
            if any(t>=cursor for t in stamps): raise ValueError('candle outside requested cursor')
            with c:
                for r in page:
                    ts=epoch_ms(r[0])
                    if not start<=ts<end: continue
                    if r[8]!='1': raise ValueError('unconfirmed candle in requested range')
                    validate([r],bar,start,end)
                    encoded=json.dumps(r,separators=(',',':'))
                    prev=c.execute('SELECT row FROM candles WHERE ts=?',(ts,)).fetchone()
                    if prev and prev[0]!=encoded: raise ValueError('conflicting duplicate')
                    c.execute('INSERT OR IGNORE INTO candles VALUES (?,?)',(ts,encoded))
                c.execute('UPDATE state SET cursor=? WHERE id=?',(oldest,identity))
            cursor=oldest
            if pause: time.sleep(pause)
        rows=[json.loads(r[0]) for r in c.execute('SELECT row FROM candles ORDER BY ts')]
        return rows,validate(rows,bar,start,end)


def main():
    p=argparse.ArgumentParser();p.add_argument('--instrument',required=True);p.add_argument('--bar',choices=BARS,required=True);p.add_argument('--start',required=True);p.add_argument('--end',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True)
    rows,report=download(str(out)+'.sqlite',a.instrument,a.bar,ms(a.start),ms(a.end))
    report.update(instrument=a.instrument,bar=a.bar,start=ms(a.start),end=ms(a.end),source=BASE)
    out.with_suffix('.quality.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    if not report['complete']: return 2
    tmp=out.with_suffix(out.suffix+'.tmp')
    with tmp.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(FIELDS);w.writerows(rows)
    os.replace(tmp,out);return 0

if __name__=='__main__': raise SystemExit(main())
