"""Chronological single-instrument research; independent flat-start folds."""
import argparse, csv, hashlib, json, os, sys
from pathlib import Path
from dataclasses import asdict
from backtest import Config, simulate
from strategies import signals
from okx_data import BARS, FIELDS, validate

STRATEGIES=('donchian','ema_trend','pullback','momentum')

def run(rows, carry, bar, cfg, candidates, train, test, warmup, min_trades=3):
    if min(train,test)<2 or warmup<0 or min_trades<1 or not candidates or len(rows)!=len(carry):
        raise ValueError('invalid research inputs')
    if len(rows)<warmup+train+test or not validate(rows,bar,int(rows[0][0]),int(rows[-1][0])+BARS[bar])['complete']:
        raise ValueError('insufficient or incomplete history')
    def evaluate(candidate,a,b):
        start=max(0,a-warmup)
        sig=signals(rows[start:b],candidate['strategy'],**candidate.get('params',{}))[a-start:]
        return simulate(rows[a:b],sig,bar,cfg,carry[a:b])
    def summary(r):
        return {k:v for k,v in r.items() if k not in ('trades','equity')} | {'trade_count':len(r['trades'])}
    folds=[]
    for a in range(warmup+train,len(rows)-test+1,test):
        scores=[]
        for i,c in enumerate(candidates):
            r=evaluate(c,a-train,a)
            eligible=not r['halted'] and r['unclosed_position'] is False and len(r['trades'])>=min_trades and r['return_pct']>0
            scores.append({'index':i,'eligible':eligible,**summary(r)})
        valid=[s for s in scores if s['eligible']]
        best=max(valid,key=lambda s:(s['return_pct'],-s['max_dd'],-s['index'])) if valid else None
        result=evaluate(candidates[best['index']],a,a+test) if best else None
        folds.append({'train_start':int(rows[a-train][0]),'test_start':int(rows[a][0]),'test_end_exclusive':int(rows[a+test-1][0])+BARS[bar],'scores':scores,'selected':best['index'] if best else None,'out_of_sample':result})
    return {'mode':'independent_flat_start_folds','conditional_costs':True,'config':asdict(cfg),'candidates':candidates,'train':train,'test':test,'warmup':warmup,'min_trades':min_trades,'folds':folds}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--candles',required=True); p.add_argument('--bar',choices=BARS,required=True); p.add_argument('--grid',required=True); p.add_argument('--train',type=int,required=True); p.add_argument('--test',type=int,required=True); p.add_argument('--warmup',type=int,default=200); p.add_argument('--fee',type=float,required=True); p.add_argument('--slippage',type=float,required=True); p.add_argument('--carry-per-bar',type=float,required=True); p.add_argument('--market',choices=['swap','margin'],required=True); p.add_argument('--out',required=True); a=p.parse_args()
    raw=Path(a.candles).read_bytes(); grid=Path(a.grid).read_bytes()
    with Path(a.candles).open(newline='') as f:
        reader=csv.reader(f)
        if next(reader)!=FIELDS: raise ValueError('unexpected CSV header')
        rows=list(reader)
    cfg=Config(a.market,a.fee,a.slippage,conditional_costs=True)
    result=run(rows,[a.carry_per_bar]*len(rows),a.bar,cfg,json.loads(grid),a.train,a.test,a.warmup)
    result.update(candles_sha256=hashlib.sha256(raw).hexdigest(),grid_sha256=hashlib.sha256(grid).hexdigest(),bar=a.bar,carry_per_bar=a.carry_per_bar,python=sys.version,source_sha256={n:hashlib.sha256(Path(__file__).with_name(n).read_bytes()).hexdigest() for n in ('walkforward.py','backtest.py','strategies.py','okx_data.py')})
    out=Path(a.out); out.parent.mkdir(parents=True,exist_ok=True); tmp=out.with_suffix(out.suffix+'.tmp'); tmp.write_text(json.dumps(result,indent=2,allow_nan=False)); os.replace(tmp,out)
    print(f'{len(result["folds"])} independent folds saved to {out}')
if __name__=='__main__': main()
