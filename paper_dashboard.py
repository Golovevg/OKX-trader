"""Local dashboard extension. No live trading or external web assets."""
import argparse, html, json, threading, time
from pathlib import Path
from decimal import Decimal as D
from http.server import ThreadingHTTPServer
from paper_console import Console, handler, load, exclusive_state
from paper_analytics import trade_stats, daily_sharpe
from recovery import atomic_write, canonical
from okx_data import public_get

def refresh_specs(config,get=public_get):
    c=json.loads(json.dumps(config)); c['specifications_verified']=False
    for i,s in c['instruments'].items():
        rows=get('/api/v5/public/instruments',{'instType':'SWAP','instId':i})
        if len(rows)!=1: raise ValueError('instrument count')
        r=rows[0]
        if r['instId']!=i or r['instType']!='SWAP' or r['ctType']!='linear' or r['settleCcy']!='USDT' or r['ctValCcy']!=i.split('-')[0] or r['state']!='live': raise ValueError('unsupported instrument')
        if D(r.get('ctMult') or '1')!=1: raise ValueError('unsupported multiplier')
        for k,v in [('lot_step','lotSz'),('min_lots','minSz'),('base_per_lot','ctVal')]:
            d=D(r[v]);
            if not d.is_finite() or d<=0: raise ValueError('invalid specification')
            s[k]=str(d)
    c['specifications_verified']=True; return c

HISTORY_RECENT=500
DAY_MS=86400000

def compact_history(samples):
    """Retain the latest samples and the last observation of every older UTC day."""
    recent=samples[-HISTORY_RECENT:]
    older={}
    for row in samples[:-HISTORY_RECENT]:
        day=row[0]//DAY_MS
        if day not in older or row[0]>older[day][0]: older[day]=row
    return sorted(older.values(),key=lambda row:row[0])+recent

class Dashboard(Console):
    def __init__(self,config,directory):
        super().__init__(config,directory)
        self.history_path=Path(directory)/'equity_history.json'
        self.history=compact_history(json.loads(self.history_path.read_text())) if self.history_path.exists() else []
        self._stats_key=None; self._stats=None
    def step(self):
        super().step()
        with self.lock:
            if self.report and not self.report['error'] and not self.error:
                t=self.report['timestamp']; e=str(self.runtime.account()['equity']); peak=str(self.runtime.peak)
                if not self.history or t>self.history[-1][0]:
                    self.history=compact_history(self.history+[[t,e,peak]])
                    atomic_write(self.history_path,canonical(self.history))
    def snapshot(self):
        with self.lock:
            s=super().snapshot()
            key=(id(self.runtime.sim),len(self.runtime.sim.fills))
            if key!=self._stats_key:
                self._stats=trade_stats(self.runtime); self._stats_key=key
            from copy import deepcopy
            s['analytics']=deepcopy(self._stats); s['sharpe']=daily_sharpe([(t,e) for t,e,p in self.history]); s['history']=deepcopy(self.history[-HISTORY_RECENT:]); return s

def render(s,token):
    esc=lambda x:html.escape(str(x)); fmt=lambda x:'N/A' if x is None else esc(x)
    cards=''.join(f'<article><small>{esc(k)}</small><h2>{fmt(v)}</h2></article>' for k,v in s['account'].items())
    def chart(values):
        if not values:return '<p>No observations</p>'
        lo,hi=min(values),max(values); span=hi-lo or D(1); pts=' '.join(f'{j*780/max(1,len(values)-1):.2f},{float(140-130*(v-lo)/span):.2f}' for j,v in enumerate(values)); return f'<svg viewBox="0 0 780 150" role="img"><polyline fill="none" stroke="#38bdf8" stroke-width="2" points="{pts}"/></svg><p>{esc(lo)} – {esc(hi)}</p>'
    history=s['history']; eq=chart([D(e) for t,e,p in history]); dd=chart([100*(1-D(e)/D(p)) for t,e,p in history]); stats=s['analytics']; rows=''.join('<tr>'+''.join('<td>'+fmt(v)+'</td>' for v in [k,m['trades'],m['net'],m['win_rate'],m['profit_factor']])+'</tr>' for k,m in [('Total',stats['total']),*stats['groups'].items()]); details=lambda k:'<h2>'+esc(k)+'</h2><pre>'+esc(json.dumps(s[k],default=str,indent=2))+'</pre>'
    return f'''<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=10><meta name=viewport content="width=device-width"><title>OKX Paper</title><style>body{{background:#101827;color:#e5e7eb;font:16px system-ui;margin:24px;max-width:1200px}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}}article,pre,table{{background:#1e293b;padding:12px;border-radius:8px}}h2{{font-size:20px}}button{{padding:12px;margin:6px}}td,th{{padding:8px;text-align:left}}pre{{overflow:auto}}svg{{width:100%;max-height:200px}}</style><h1>OKX Paper — simulation only</h1><p>Paused: {s['paused']} | Halted: {s['halted']} | Error: {fmt(s['error'])}</p><form method=post><input type=hidden name=token value="{esc(token)}"><button name=action value=start>Start entries</button><button name=action value=pause>Pause entries</button><button name=action value=emergency>Emergency: exit on future quotes</button></form><section>{cards}</section><h2>Equity</h2>{eq}<h2>Drawdown (%)</h2>{dd}<h2>Closed trades (win rate as fraction)</h2><table><tr><th>Group</th><th>Trades</th><th>Net</th><th>Win rate</th><th>Profit factor</th></tr>{rows}</table><p>Daily Sharpe (365 days, zero risk-free): {fmt(s['sharpe'])}</p>{details('positions')}{details('fills')}{details('report')}{details('config')}'''

def dashboard_handler(console):
    class Handler(handler(console)):
        def do_GET(self):
            if not self.valid_host(): return self.send(403,'Forbidden')
            if self.path=='/bridge/status': return super().do_GET()
            if self.path!='/': return self.send(404,'Not found')
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"); self.end_headers(); self.wfile.write(render(console.snapshot(),console.token).encode())
    return Handler

def main():
    p=argparse.ArgumentParser(); p.add_argument('--config',required=True); p.add_argument('--directory',default='paper_state'); p.add_argument('--port',type=int,default=8765); p.add_argument('--refresh-specs-out'); a=p.parse_args()
    if a.refresh_specs_out:
        c=refresh_specs(json.loads(Path(a.config).read_text())); out=Path(a.refresh_specs_out)
        with out.open('x') as f: json.dump(c,f,indent=2)
        return
    with exclusive_state(a.directory):
        c=Dashboard(a.config,a.directory)
        with ThreadingHTTPServer(('127.0.0.1',a.port),dashboard_handler(c)) as server:
            c.start_worker()
            try: server.serve_forever()
            finally:
                c.stop_requested.set(); c.worker_thread.join()
if __name__=='__main__': main()
