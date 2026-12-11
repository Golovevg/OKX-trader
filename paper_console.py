"""Local-only paper console; no private exchange endpoints. Single worker."""
import argparse, json, secrets, threading, time, html, os, hashlib
from decimal import Decimal as D
from copy import deepcopy
from dataclasses import replace
from recovery import atomic_write, canonical
from pathlib import Path
from contextlib import contextmanager, ExitStack
import fcntl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from multi_runtime import MultiRuntime
from strategy_router import Rule, Quote
from paper_cycle import PaperCycle
from risk_engine import Limits, RiskEngine
from okx_data import BARS

@contextmanager
def exclusive_state(directory):
    p=Path(directory); p.mkdir(parents=True,exist_ok=True)
    # Acquire both names in a fixed order, including the legacy container lock.
    # Closing all handles releases acquired locks even if the second fails.
    with ExitStack() as stack:
        for name in ('.engine.lock','.docker-paper.lock'):
            lock=stack.enter_context((p/name).open('a'))
            try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: raise RuntimeError('state directory already in use') from None
        yield

class Gate:
    def __init__(self): self.paused=True
    def status(self): return dict(mode='research',paused=self.paused)

def load(path):
    return load_config(json.loads(Path(path).read_text()))

def load_config(c):
    if c['mode']!='offline_paper': raise ValueError('paper only')
    capital=D(c['capital']); limits=Limits(**{k:int(v) if k=='max_age_ms' else D(v) for k,v in c['limits'].items()}); RiskEngine(limits)
    if not capital.is_finite() or capital<=0 or type(c['max_positions']) is not int or c['max_positions']<1 or type(c['interval']) is not int or c['interval']<1: raise ValueError('configuration')
    specs={}; rules=[]
    for i,s in c['instruments'].items():
        if not i.endswith('-USDT-SWAP'): raise ValueError('linear swaps only')
        vals=[D(s[k]) for k in ('lot_step','min_lots','base_per_lot','leverage')]
        if any(not v.is_finite() or v<=0 for v in vals) or not 1<=vals[-1]<=limits.leverage: raise ValueError('specification')
        specs[i]=Quote(0,D(1),D(1),s['group'],*vals)
        for r in s['rules']:
            if r['strategy'] not in ('donchian','ema_trend','pullback','momentum'): raise ValueError('strategy')
            if r.get('enabled',True): rules.append(Rule(i,r['strategy'],BARS[r['bar']],r.get('priority',0),r.get('parameters',{}),D(r.get('reward','2'))))
    if not rules: raise ValueError('no enabled rules')
    return c,capital,limits,specs,rules

class Console:
    def __init__(self,config,directory):
        self.config,capital,limits,specs,rules=load(config); p=Path(directory); p.mkdir(parents=True,exist_ok=True)
        self.settings_path=p/'applied_config.json'
        self.base_config_hash=hashlib.sha256(canonical(self.config)).hexdigest()
        self.applied_revision=None
        if self.settings_path.exists():
            envelope=json.loads(self.settings_path.read_bytes()); saved=envelope['state']
            if envelope['sha256']!=hashlib.sha256(canonical(saved)).hexdigest() or saved['base_config_hash']!=self.base_config_hash or type(saved['revision']) is not int or saved['revision']<0:
                raise ValueError('invalid applied configuration checkpoint')
            self.config,capital,limits,specs,rules=load_config(saved['config'])
            self.applied_revision=saved['revision'] or None
        if self.config.get('specifications_verified') is not True: raise ValueError('verify contract specifications before running')
        self.gate=Gate(); self.runtime=MultiRuntime(p/'state.json',self.gate,capital,self.config['max_positions'],limits=limits)
        self.cycle=PaperCycle(self.runtime,rules,specs,p/'report.json'); self.lock=self.cycle.lock; self.report=None; self.error=None; self.token=secrets.token_urlsafe(32)
        self.worker_thread=None; self.stop_requested=threading.Event(); self.clean_stop_requested=False
        self.cycle_started=None; self.cycle_completed=None; self.cycle_duration_ms=None
        self.bridge_token=os.getenv('OKX_PAPER_BRIDGE_TOKEN')
        if self.bridge_token is not None and len(self.bridge_token)<32: raise ValueError('bridge token too short')
    def flat(self):
        r=self.runtime
        return not r.meta and not r.risk.pending and not r.sim.active and not any(p.quantity for p in r.ledger.positions.values())
    def control_state(self):
        with self.lock:
            now=time.monotonic()
            return dict(mode='offline_paper',paused=self.gate.paused,halted=self.runtime.risk.halted or self.runtime.sim.halted,live_trading=False,applied_revision=self.applied_revision,shutdown_requested=self.stop_requested.is_set(),worker_alive=self.worker_thread is not None and self.worker_thread.is_alive(),flat=self.flat(),
                        error_present=self.error is not None,cycle_in_progress=self.cycle_started is not None,
                        cycle_elapsed_ms=None if self.cycle_started is None else int((now-self.cycle_started)*1000),
                        last_cycle_age_ms=None if self.cycle_completed is None else int((now-self.cycle_completed)*1000),
                        last_cycle_duration_ms=self.cycle_duration_ms,interval_ms=int(self.config['interval']*1000),performance=self.runtime.telemetry.snapshot(),market=self.cycle.market_observation())
    def commit_config(self,config,revision):
        # Single durable configuration authority; base input remains immutable.
        saved=dict(base_config_hash=self.base_config_hash,revision=revision or 0,config=config)
        atomic_write(self.settings_path,canonical(dict(state=saved,sha256=hashlib.sha256(canonical(saved)).hexdigest())))
    def apply_draft(self,draft):
        # Only settings that this existing SWAP simulator can actually enforce.
        with self.lock:
            if self.stop_requested.is_set() or not self.gate.paused or self.runtime.risk.halted or self.runtime.sim.halted or not self.flat():
                raise ValueError('paused, flat, reconciled engine required')
            if self.cycle.poll_lock.locked(): raise ValueError('market polling in progress; retry after cycle')
            if draft.get('mode')!='paper' or type(draft.get('revision')) is not int or draft['revision']<1:
                raise ValueError('saved paper revision required')
            if self.applied_revision is not None and draft['revision']<=self.applied_revision:
                raise ValueError('revision already applied or stale')
            markets=draft['markets']
            if set(markets)!={'SWAP','SPOT','MARGIN','FUTURES'} or any(type(m['enabled']) is not bool for m in markets.values()):
                raise ValueError('invalid allocation')
            if not markets['SWAP']['enabled'] or D(markets['SWAP']['weight_pct'])!=100 or D(draft['reserve_pct'])!=0 or any(m['enabled'] or D(m['weight_pct'])!=0 for k,m in markets.items() if k!='SWAP'):
                raise ValueError('only 100 percent SWAP without reserve supported')
            if D(draft['capital'])!=self.runtime.ledger.capital: raise ValueError('capital change requires new reconciled session')
            leverage=D(markets['SWAP']['leverage'])
            limits=replace(self.runtime.risk.limits,risk=D(draft['risk_pct'])/100,drawdown=D(draft['drawdown_pct'])/100,leverage=leverage)
            RiskEngine(limits)
            if self.runtime.account()['equity']<=self.runtime.peak*(1-limits.drawdown): raise ValueError('drawdown limit already breached')
            specs={k:replace(v,leverage=leverage) for k,v in self.cycle.specs.items()}
            config=deepcopy(self.config)
            config['limits'].update(risk=str(limits.risk),drawdown=str(limits.drawdown),leverage=str(leverage))
            for v in config['instruments'].values(): v['leverage']=str(leverage)
            load_config(config)
            self.commit_config(config,draft['revision'])
            self.runtime.risk.limits=limits; self.cycle.specs=specs; self.config=config
            self.applied_revision=draft['revision']
            self.report=None
            self.cycle.generation+=1
            self.publish_control_observation()
            return self.control_state()
    def action(self,action):
        with self.lock:
            if action not in ('start','pause','emergency'): raise ValueError('unknown action')
            if action=='start' and (self.stop_requested.is_set() or self.runtime.risk.halted or self.runtime.sim.halted): raise ValueError('halted or shutdown requested')
            self.report=None
            self.cycle.generation+=1
            if action=='pause':
                self.gate.paused=True
                for m in self.runtime.meta.values(): self.runtime.sim.cancel(m['entry'])
                try: self.runtime.persist()
                except Exception as exc:
                    self.gate.paused=True; self.runtime.risk.halted=True; self.error=type(exc).__name__
                    Path(self.cycle.report).unlink(missing_ok=True)
                    raise
            elif action=='start':
                self.gate.paused=False
            elif action=='emergency':
                self.gate.paused=True; self.runtime.risk.halted=True
                for m in self.runtime.meta.values(): self.runtime.sim.cancel(m['entry'])
                try: self.runtime.persist()
                except Exception:
                    Path(self.cycle.report).unlink(missing_ok=True)
                    raise
            self.publish_control_observation()
    def publish_control_observation(self,*,clean_shutdown=False):
        try:
            self.cycle.write_report(self.error,clean_shutdown=clean_shutdown)
        except Exception as exc:
            self.gate.paused=True; self.runtime.risk.halted=True; self.error=type(exc).__name__
            for m in self.runtime.meta.values(): self.runtime.sim.cancel(m['entry'])
            try: self.runtime.persist()
            finally: Path(self.cycle.report).unlink(missing_ok=True)
            raise
    def step(self):
        with self.lock:
            cycle=self.cycle
            generation=cycle.generation
        try:
            report=cycle.step()
            with self.lock:
                if cycle is self.cycle and generation==cycle.generation:
                    self.report=report; self.error=None
        except Exception as e:
            with self.lock:
                self.gate.paused=True; self.runtime.risk.halted=True; self.report=None; self.error=type(e).__name__
                for m in self.runtime.meta.values(): self.runtime.sim.cancel(m['entry'])
                try:
                    self.runtime.persist()
                    self.publish_control_observation()
                except Exception:
                    # No old healthy report after a persistence failure.
                    Path(self.cycle.report).unlink(missing_ok=True)
    def snapshot(self):
        with self.lock:
            r=self.runtime
            return deepcopy(dict(mode='offline_paper',paused=self.gate.paused,halted=r.risk.halted or r.sim.halted,report=self.report,error=self.error,account=r.account(),peak=r.peak,positions={i:dict(**{k:v for k,v in r.meta.get(i,{}).items() if k != "entry"}, quantity=p.quantity, entry=p.entry, entry_order_id=r.meta.get(i,{}).get("entry"), mark=r.marks.get(i)) for i,p in r.ledger.positions.items() if p.quantity},fills=[vars(f) for f in r.sim.fills[-100:]],config=self.config))
    def worker(self):
        try:
            while not self.stop_requested.is_set():
                with self.lock: self.cycle_started=time.monotonic()
                try:
                    self.step()
                except BaseException:
                    with self.lock: self.cycle_started=None
                    raise
                else:
                    with self.lock:
                        self.cycle_completed=time.monotonic()
                        self.cycle_duration_ms=int((self.cycle_completed-self.cycle_started)*1000)
                        self.cycle_started=None
                # Resource sampling is outside the engine control lock.
                self.runtime.telemetry.sample()
                self.stop_requested.wait(self.config['interval'])
        finally:
            with self.lock:
                self.gate.paused=True
                clean=self.clean_stop_requested and not self.runtime.risk.halted and not self.runtime.sim.halted and self.flat()
                if not clean: self.runtime.risk.halted=True
                for m in self.runtime.meta.values(): self.runtime.sim.cancel(m['entry'])
                try:
                    self.publish_control_observation(clean_shutdown=clean)
                except Exception:
                    self.runtime.risk.halted=True
                    Path(self.cycle.report).unlink(missing_ok=True)
                    raise
    def start_worker(self):
        with self.lock:
            if self.worker_thread is not None: raise RuntimeError('worker already started')
            self.worker_thread=threading.Thread(target=self.worker,daemon=True)
            self.worker_thread.start()
    def request_shutdown(self):
        with self.lock:
            if not self.gate.paused or not self.flat():
                raise ValueError('pause and reconcile all positions before shutdown')
            self.clean_stop_requested=True
            self.cycle.generation+=1
            self.stop_requested.set()
            return self.control_state()

def handler(console):
    class Handler(BaseHTTPRequestHandler):
        def send(self,status,body,kind='text/html; charset=utf-8'):
            self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Cache-Control','no-store'); self.send_header('Content-Security-Policy',"default-src 'none'; form-action 'self'; frame-ancestors 'none'"); self.end_headers(); self.wfile.write(body.encode())
        def valid_host(self): return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
        def bridge_authorized(self):
            token=console.bridge_token
            return token is not None and secrets.compare_digest(self.headers.get('Authorization',''), 'Bearer '+token)
        def bridge(self,action=None):
            if not self.bridge_authorized(): return self.send(403,'Forbidden')
            try:
                if action=='apply':
                    n=int(self.headers.get('Content-Length','0'))
                    if not 0<n<=8192: raise ValueError('body size')
                    self.connection.settimeout(5)
                    draft=json.loads(self.rfile.read(n))
                with console.lock:
                    if action=='apply': console.apply_draft(draft)
                    elif action=='shutdown': console.request_shutdown()
                    elif action is not None: console.action(action)
                    result=console.control_state()
            except (ValueError,KeyError,TypeError,ArithmeticError): return self.send(409,'Rejected')
            except Exception: return self.send(503,'Unconfirmed')
            try: self.send(200,json.dumps(result),'application/json')
            finally:
                if action=='shutdown': threading.Thread(target=self.server.shutdown,daemon=True).start()
        def do_GET(self):
            if not self.valid_host(): return self.send(403,'Forbidden')
            if self.path=='/bridge/status': return self.bridge()
            if self.path!='/': return self.send(404,'Not found')
            s=console.snapshot(); esc=lambda x:html.escape(json.dumps(x,default=str,indent=2,ensure_ascii=False))
            buttons=''.join(f'<button name="action" value="{a}">{b}</button>' for a,b in [('start','Start entries'),('pause','Pause entries'),('emergency','Emergency: close on future quotes')])
            self.send(200,'<!doctype html><meta charset=utf-8><title>OKX Paper</title><h1>OKX Paper — simulation only</h1><form method=post><input type=hidden name=token value="'+console.token+'">'+buttons+'</form><p>Refresh page for current state. Configuration changes require restart and reconciliation.</p>'+''.join('<h2>'+html.escape(k)+'</h2><pre>'+esc(v)+'</pre>' for k,v in s.items()))
        def do_POST(self):
            from urllib.parse import parse_qs
            if not self.valid_host(): return self.send(403,'Forbidden')
            if self.path in ('/bridge/start','/bridge/pause','/bridge/emergency','/bridge/apply','/bridge/shutdown'):
                return self.bridge(self.path.rsplit('/',1)[1])
            if self.path!='/': return self.send(403,'Forbidden')
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=4096: raise ValueError('length')
                d=parse_qs(self.rfile.read(n).decode(),strict_parsing=True)
                if not secrets.compare_digest(d['token'][0],console.token): return self.send(403,'Forbidden')
                console.action(d['action'][0])
            except (ValueError,KeyError): return self.send(400,'Rejected')
            self.send_response(303); self.send_header('Location','/'); self.end_headers()
    return Handler

def main():
    p=argparse.ArgumentParser(); p.add_argument('--config',required=True); p.add_argument('--directory',default='paper_state'); p.add_argument('--port',type=int,default=8765); p.add_argument('--validate',action='store_true'); a=p.parse_args()
    if a.validate: load(a.config); print('Configuration valid (not exchange verified)'); return
    with exclusive_state(a.directory):
        c=Console(a.config,a.directory)
        with ThreadingHTTPServer(('127.0.0.1',a.port),handler(c)) as server:
            c.start_worker(); print(f'http://127.0.0.1:{a.port}',flush=True)
            try: server.serve_forever()
            finally:
                c.stop_requested.set(); c.worker_thread.join()
if __name__=='__main__': main()
