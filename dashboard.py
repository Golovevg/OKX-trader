"""Local, read-only scenario research dashboard. No broker or order access."""
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from datetime import datetime, timezone


def number(value):
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError('invalid numeric result') from None
    if not n.is_finite():
        raise ValueError('nonfinite result')
    return n


def summarize(payload):
    if not isinstance(payload, dict) or payload.get('mode') != 'scenario_only':
        raise ValueError('only scenario research results are supported')
    r = payload['result']
    initial, final, dd = map(number, (r['initial'], r['final'], r['max_dd']))
    if initial <= 0 or dd < 0:
        raise ValueError('invalid capital or drawdown')
    curve=[]
    previous=-1
    for t, e in r['equity']:
        if type(t) is not int or t <= previous:
            raise ValueError('equity timestamps must increase')
        curve.append({'UTC':datetime.fromtimestamp(t/1000,timezone.utc), 'USDT':float(number(e))})
        previous=t
    folds=[]
    for f in r['folds']:
        folds.append({'Test start (UTC)':datetime.fromtimestamp(f['test_start']/1000,timezone.utc).isoformat(), 'Candidate':f['selected'], 'Final USDT':str(f['out_of_sample']['final']) if f['out_of_sample'] is not None else None})
    return dict(initial=initial, final=final, return_pct=(final/initial-1)*100, drawdown_pct=dd*100, sharpe=None if r.get('sharpe') is None else number(r['sharpe']), halted=bool(r['halted']), curve=curve, folds=folds, warnings=payload.get('warnings',[]))


def read_result(path, max_bytes=100_000_000):
    with Path(path).open('rb') as f:
        raw=f.read(max_bytes+1)
    if len(raw)>max_bytes:
        raise ValueError('result exceeds size limit')
    return summarize(json.loads(raw))


def main():
    import streamlit as st
    import pandas as pd
    st.set_page_config(page_title='OKX Research',layout='wide')
    st.title('OKX Research — scenario only')
    st.warning('Offline research; no live/demo trading or exchange credentials. Results do not establish future returns.')
    paths=sorted(Path('logs').glob('*.json'))
    if not paths:
        st.info('No research results in logs/. Run research_cli.py first.')
        return
    selected=st.selectbox('Research result',paths,format_func=lambda p:p.name)
    try:
        s=read_result(selected)
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        st.error(f'Cannot display result: {exc}')
        return
    a,b,c,d=st.columns(4)
    a.metric('Final USDT',f"{s['final']:.2f}"); b.metric('Return',f"{s['return_pct']:.2f}%")
    c.metric('Drawdown',f"{s['drawdown_pct']:.2f}%"); d.metric('Daily Sharpe',str(s['sharpe']) if s['sharpe'] is not None else 'N/A')
    if s['halted']: st.warning('Simulation halted by risk engine')
    for warning in s['warnings']: st.warning(str(warning))
    if s['curve']: st.line_chart(pd.DataFrame(s['curve']).set_index('UTC'))
    st.dataframe(pd.DataFrame(s['folds']))

if __name__=='__main__': main()
