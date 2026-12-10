"""Local paper administration; PostgreSQL archive is mandatory for new entries."""
import argparse, html, json, os, secrets, threading, uuid
from pathlib import Path
from urllib.parse import parse_qs
from http.server import ThreadingHTTPServer
from paper_dashboard import Dashboard, dashboard_handler
from paper_console import exclusive_state
from paper_config_manager import ConfigManager
from paper_settings import Archive
from okx_data import public_get
from recovery import atomic_write, canonical

class Admin(Dashboard):
    def __init__(self, config, directory, archive, get=public_get):
        super().__init__(config,directory)
        self.archive=archive; self.db_ok=False
        self.manager=ConfigManager(self,config,archive,get)
        self.journal=Path(directory)/'pending_events.json'
        self.pending=json.loads(self.journal.read_text()) if self.journal.exists() else []
        self.audit_offset=0
        self.audit_session=uuid.uuid4().hex
        self.audit_seen=0
        self.fill_offset=0
        self.cursor_path=Path(directory)/'archive_cursor.json'
        if self.cursor_path.exists():
            cursor=json.loads(self.cursor_path.read_bytes())
            if type(cursor) is not int or not 0<=cursor<=len(self.runtime.sim.fills): raise ValueError('invalid archive cursor')
            self.fill_offset=cursor
    def flush(self):
        for kind,payload in self.pending: self.archive.record(kind,payload)
        atomic_write(self.cursor_path,canonical(self.fill_offset))
        atomic_write(self.journal,canonical([])); self.pending=[]
    def collect(self):
        r=self.runtime; audit=self.cycle.scanner.audit
        # Stable immutable fill identity; mutable order status is not archived with a fill.
        events=[('fill',json.loads(json.dumps(dict(fill=vars(f),instrument=r.sim.orders[f.order_id].instrument,side=r.sim.orders[f.order_id].side),default=str))) for f in r.sim.fills[self.fill_offset:]]
        # Scanner keeps a bounded rolling audit window; its absolute sequence
        # does not reset when older decisions are removed.
        sequence=self.cycle.scanner.audit_sequence
        if sequence<self.audit_seen: raise ValueError('audit sequence regressed')
        start=sequence-len(audit)
        if self.audit_seen<start: raise ValueError('unarchived audit window lost')
        events.extend(('decision',dict(session=self.audit_session,index=start+i,decision=a)) for i,a in enumerate(audit) if start+i>=self.audit_seen)
        self.pending.extend(events); atomic_write(self.journal,canonical(self.pending)); self.audit_offset=len(audit); self.audit_seen=sequence; self.fill_offset=len(r.sim.fills)
    def step(self):
        with self.lock:
            try:
                self.flush(); self.archive.record('health',{'mode':'offline_paper'}); self.db_ok=True
            except Exception:
                self.db_ok=False; self.gate.paused=True
                self.runtime.risk.halted=True
                for m in self.runtime.meta.values(): self.runtime.sim.cancel(m['entry'])
                self.runtime.persist()
                self.report=None; self.publish_control_observation()
        super().step()
        with self.lock:
            try:
                self.collect(); self.flush()
            except Exception:
                self.db_ok=False; self.gate.paused=True
    def action(self,action):
        with self.lock:
            if action=='start' and not self.db_ok: raise ValueError('archive unavailable')
            super().action(action)
    def snapshot(self):
        with self.lock:
            s=super().snapshot(); s['db_ok']=self.db_ok; return s

def admin_handler(console):
    class Handler(dashboard_handler(console)):
        def do_GET(self):
            if self.path!='/settings': return super().do_GET()
            if not self.valid_host(): return self.send(403,'Forbidden')
            s=console.snapshot(); esc=html.escape
            self.send(200,'<h1>Paper settings</h1><p>Archive healthy: '+str(s['db_ok'])+'</p><form method=post><input type=hidden name=token value="'+esc(console.token)+'"><textarea name=config rows=30 cols=90>'+esc(json.dumps(s['config'],indent=2))+'</textarea><button name=action value=apply>Apply</button></form><form method=post><input type=hidden name=token value="'+esc(console.token)+'"><input name=version required><button name=action value=rollback>Rollback</button></form><a href="/">Dashboard</a>')
        def do_POST(self):
            if self.path!='/settings': return super().do_POST()
            if not self.valid_host(): return self.send(403,'Forbidden')
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=131072: raise ValueError('length')
                d=parse_qs(self.rfile.read(n).decode(),strict_parsing=True)
                if not secrets.compare_digest(d['token'][0],console.token): return self.send(403,'Forbidden')
                with console.lock:
                    if not console.db_ok: raise ValueError('archive unavailable')
                    if d['action']==['apply']: key=console.manager.apply(json.loads(d['config'][0]))
                    elif d['action']==['rollback']: key=console.manager.rollback(d['version'][0])
                    else: raise ValueError('action')
                self.send(200,'Previous version: '+html.escape(key)+' <a href="/settings">Settings</a>')
            except Exception: self.send(400,'Configuration rejected')
    return Handler

def main():
    import psycopg
    p=argparse.ArgumentParser(); p.add_argument('--config',required=True); p.add_argument('--directory',default='paper_state'); p.add_argument('--port',type=int,default=8765); a=p.parse_args()
    with exclusive_state(a.directory):
        with psycopg.connect(os.environ['PAPER_DATABASE_DSN'],connect_timeout=5,options='-c statement_timeout=5000') as conn:
            archive=Archive(conn); archive.migrate(); c=Admin(a.config,a.directory,archive)
            with ThreadingHTTPServer(('127.0.0.1',a.port),admin_handler(c)) as server:
                c.start_worker()
                try: server.serve_forever()
                finally:
                    c.stop_requested.set()
                    c.worker_thread.join()
if __name__=='__main__': main()
