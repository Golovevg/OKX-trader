"""Sequential, resumable public history downloads; no credentials."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from okx_data import BARS, ms

ASSETS = ('BTC','ETH','SOL','BNB','XRP','DOT','LINK')

def run_batch(start, end, directory, bar='5m', assets=ASSETS, markets=('SWAP','SPOT'), runner=subprocess.run):
    if bar not in BARS or ms(start)>=ms(end) or any(ms(t)%BARS[bar] for t in (start,end)):
        raise ValueError('invalid range')
    if not assets or not markets or len(set(assets))!=len(assets) or len(set(markets))!=len(markets) or not set(assets)<=set(ASSETS) or not set(markets)<={'SWAP','SPOT'}:
        raise ValueError('invalid instrument selection')
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    results=[]
    for market in markets:
        for asset in assets:
            inst=f'{asset}-USDT'+('-SWAP' if market=='SWAP' else '')
            out=directory/f'{inst}_{bar}.csv'
            args=[sys.executable,str(Path(__file__).with_name('okx_resume.py')),'--instrument',inst,'--bar',bar,'--start',start,'--end',end,'--out',str(out)]
            try:
                code=runner(args,check=False).returncode
                results.append({'instrument':inst,'returncode':code,'complete':code==0})
            except OSError as exc:
                results.append({'instrument':inst,'complete':False,'error':str(exc)})
            report={'start':start,'end':end,'bar':bar,'results':results,'complete':len(results)==len(assets)*len(markets) and all(r['complete'] for r in results)}
            tmp=directory/'batch_status.tmp'; tmp.write_text(json.dumps(report,indent=2)); tmp.replace(directory/'batch_status.json')
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--start',required=True); p.add_argument('--end',required=True); p.add_argument('--directory',default='data'); p.add_argument('--bar',choices=BARS,default='5m'); p.add_argument('--assets',nargs='+',choices=ASSETS,default=ASSETS); p.add_argument('--markets',nargs='+',choices=['SWAP','SPOT'],default=['SWAP','SPOT']); a=p.parse_args()
    return 0 if run_batch(a.start,a.end,a.directory,a.bar,a.assets,a.markets)['complete'] else 2

if __name__=='__main__': raise SystemExit(main())
