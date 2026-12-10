"""Offline portfolio research from an explicit, hashed input manifest."""
import argparse
import csv
import hashlib
import json
from dataclasses import asdict, is_dataclass
from decimal import Decimal as D
from pathlib import Path
from okx_data import FIELDS, BARS, validate
from okx_reference import atomic_json, timestamp
from portfolio import Instrument
from portfolio_walkforward_v3 import History, run
from funding_alignment import align_funding
from risk_engine import Limits


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def encode(x):
    if isinstance(x,D): return str(x)
    if is_dataclass(x): return asdict(x)
    raise TypeError(type(x).__name__)


def research(manifest, output, progress=None):
    manifest=Path(manifest).resolve(); output=Path(output).resolve()
    m=load_json(manifest); root=manifest.parent; hashes={str(manifest):digest(manifest)}
    evaluation=m.get('evaluation')
    settings=m['settings']
    if m['mode']!='scenario':
        raise ValueError('only scenario research supported; no exchange-verified historical specs or mark price')
    start,end,holdout=(timestamp(m[k]) for k in ('start','end','holdout_start'))
    step=BARS['5m']
    if not start<end or (evaluation is None and end>holdout) or any(t%step for t in (start,end,holdout)):
        raise ValueError('pre-holdout range must be aligned; holdout data must not be loaded')
    if evaluation is not None:
        from evaluation_protocol import evaluate,canonical_hash,SCENARIOS
        if evaluation["scenario"] not in SCENARIOS:raise ValueError("Invalid scenario")
        frozen=evaluation["lock"]["frozen"]
        if canonical_hash(frozen)!=evaluation["lock"]["sha256"]:raise ValueError("Frozen configuration hash mismatch")
        if m["candidates"]!=[frozen["candidate"]] or m["limits"]!=frozen["limits"] or m["settings"]["initial"]!=frozen["initial"] or m["settings"]["warmup"]!=frozen["warmup"] or m["holdout_start"]!=frozen["holdout_start"]:raise ValueError("Frozen parameters changed")
        if {n:{"spec":v["spec"],"borrow_per_bar":v.get("borrow_per_bar")} for n,v in m["instruments"].items()}!=frozen["instruments"]:raise ValueError("Frozen instruments changed")
        actual={p.name:digest(p) for p in Path(__file__).parent.glob("*.py") if p.name in frozen["code_sha256"]}
        for name in ("strategies.py","multiframe.py","combination_math.py","portfolio_v3.py","risk_engine.py","margin_accounting.py","portfolio.py","portfolio_walkforward_v3.py","evaluation_protocol.py"):
            if actual.get(name)!=frozen["code_sha256"].get(name) or name not in actual:raise ValueError("Frozen kernel changed")
        if evaluation["kind"]=="holdout":
            begin=holdout
            if evaluation["scenario"]!="baseline" or end<=holdout or end!=timestamp(frozen["holdout_end"]):raise ValueError("Invalid holdout")
        elif evaluation["kind"]=="stress":
            begin=frozen["validation_start_ms"]
            if end!=frozen["validation_end_ms"] or end>holdout:raise ValueError("Invalid stress period")
        else:raise ValueError("Unknown evaluation kind")
        if start!=begin-settings["warmup"]*step:raise ValueError("Wrong warmup range")
    def source(name):
        path=(root/name).resolve()
        value=digest(path)
        expected=m.get("queued_input_sha256")
        if expected is not None and expected.get(str(path))!=value:raise ValueError("Queued input changed")
        hashes[str(path)]=value
        return path
    histories={}
    for name,item in m['instruments'].items():
        path=source(item['candles'])
        with path.open(newline='',encoding='utf-8') as f:
            reader=csv.reader(f)
            if next(reader,None)!=FIELDS: raise ValueError('invalid candle header')
            rows=list(reader)
        if any(len(r)!=9 for r in rows) or not validate(rows,'5m',start,end)['complete']:
            raise ValueError('incomplete or invalid candle history')
        s=item['spec']
        spec=Instrument(s['market'],s['group'],*[D(str(s[k])) for k in ('lot_step','min_lots','base_per_lot','fee','slippage','leverage')],maintenance_rate=D(str(s['maintenance_rate'])) if s.get('maintenance_rate') is not None else None,expires_ms=s.get('expires_ms'))
        if spec.market=='swap':
            funding=load_json(source(item['funding']))
            calendar=load_json(source(item['calendar']))
            if any(obj['instrument']!=name or obj['start']!=start or obj['end']!=end for obj in (funding,calendar)):
                raise ValueError('funding/calendar identity or range mismatch')
            if not calendar.get('source') or not calendar.get('expected_times'):
                raise ValueError('explicit nonempty calendar and provenance required')
            carry=align_funding(rows,funding['records'],calendar['expected_times'],name)
        elif spec.market in ('spot','futures'):
            if 'borrow_per_bar' in item:raise ValueError('Cash SPOT or dated futures cannot borrow')
            carry=[D(0)]*len(rows)
        elif spec.market=='margin':
            carry=[D(str(item['borrow_per_bar']))]*len(rows)
        else: raise ValueError('unsupported market')
        histories[name]=History(spec,rows,carry)
    candidates=[]
    for candidate in m['candidates']:
        c={}
        rule=candidate if isinstance(candidate,dict) else None
        entries=rule['components'] if rule is not None else candidate
        for entry in entries:
            key=entry['bar'],entry['strategy']
            if key in c or key[0] not in BARS: raise ValueError('invalid or duplicate strategy')
            c[key]=entry['params']
        if not c: raise ValueError('empty candidate')
        if rule is not None:
            if set(rule)!={'components','mode','threshold','conflict'} or rule['mode'] not in ('AND','OR','weighted') or rule['conflict'] not in ('hold','flat'):
                raise ValueError('invalid combination candidate')
            candidates.append(rule)
        else:candidates.append(c)
    limits=Limits(**{k:int(v) if k=='max_age_ms' else D(str(v)) for k,v in m.get('limits',{}).items()})
    if evaluation is None:
        result=run(histories,candidates,train=settings['train'],test=settings['test'],warmup=settings['warmup'],holdout_start=holdout,min_trades=settings.get('min_trades',3),initial=D(str(settings.get('initial','100'))),limits=limits,min_sharpe=1.0,progress=progress)
    else:
        result=evaluate(histories,candidates[0],start=begin,end=end,warmup=settings["warmup"],initial=D(str(settings["initial"])),limits=limits,scenario=evaluation["scenario"])

    for name,value in hashes.items():
        if digest(Path(name))!=value:raise ValueError("Input changed during research")
    code={p.name:digest(p) for p in sorted(Path(__file__).parent.glob('*.py')) if not p.name.startswith('test_')}
    if output in map(Path,hashes): raise ValueError('output would overwrite input')
    payload={'mode':'scenario_only' if evaluation is None else evaluation['kind']+'_scenario','warnings':['Historical contract specifications unverified','Funding uses candle open instead of mark price','Calendar provenance supplied by operator, not independently verified','Maintenance stress is optional and conditional; actual liquidation and futures settlement are not modeled; margin borrow is scenario input'], 'inputs_sha256':hashes,'code_sha256':code,'manifest':m,'result':result}
    atomic_json(output,json.loads(json.dumps(payload,default=encode,allow_nan=False)))
    return payload


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    research(a.manifest,a.out)
    print('Scenario research saved:',a.out)

if __name__=='__main__': main()
