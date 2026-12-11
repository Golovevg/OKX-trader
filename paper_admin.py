"""Local paper administration; PostgreSQL archive is mandatory for new entries."""
import argparse, html, json, os, secrets, threading
from pathlib import Path
from urllib.parse import parse_qs
from http.server import ThreadingHTTPServer
from paper_dashboard import Dashboard, dashboard_handler
from paper_console import exclusive_state
from paper_config_manager import ConfigManager
from paper_settings import Archive
from okx_data import public_get
from recovery import atomic_write, canonical, record_row

class Admin(Dashboard):
    ARCHIVE_BATCH=1000
    def __init__(self, config, directory, archive, get=public_get):
        super().__init__(config,directory)
        self.archive=archive; self.db_ok=False
        self.manager=ConfigManager(self,config,archive,get)
        self.journal=Path(directory)/'pending_events.json'
        self.pending=json.loads(self.journal.read_text()) if self.journal.exists() else []
        if not isinstance(self.pending,list) or any(not isinstance(row,(list,tuple)) or len(row)!=2 or row[0] not in ('fill','decision') or not isinstance(row[1],dict) for row in self.pending):
            raise ValueError('invalid pending archive journal')
        self.audit_session=self.cycle.scanner.journal.session
        self.audit_seen=self.cycle.scanner.journal.acknowledged()
        self.fill_offset=0
        self.cursor_path=Path(directory)/'archive_cursor.json'
        if self.cursor_path.exists():
            cursor=json.loads(self.cursor_path.read_bytes())
            if type(cursor) is not int or not 0<=cursor<=len(self.runtime.sim.fills): raise ValueError('invalid archive cursor')
            self.fill_offset=cursor
    def flush(self):
        if not self.pending: return
        for kind,payload in self.pending: self.archive.record(kind,payload)
        atomic_write(self.cursor_path,canonical(self.fill_offset))
        self.cycle.scanner.journal.acknowledge(self.audit_seen)
        atomic_write(self.journal,canonical([])); self.pending=[]
    def collect(self):
        r=self.runtime; journal=self.cycle.scanner.journal
        capacity=self.ARCHIVE_BATCH-len(self.pending)
        if capacity<=0: return False
        # Bound temporary fill and decision allocations even after a prolonged outage.
        new_fills=r.sim.fills[self.fill_offset:self.fill_offset+capacity]
        events=[('fill',dict(fill=record_row(f),instrument=r.sim.orders[f.order_id].instrument,side=r.sim.orders[f.order_id].side)) for f in new_fills]
        remaining=capacity-len(events)
        rows=journal.after(self.audit_seen,limit=remaining) if remaining else []
        sequence=rows[-1][0] if rows else self.audit_seen
        events.extend(('decision',dict(session=journal.session,index=seq-1,decision=(order_id,reason))) for seq,order_id,reason in rows)
        if not events: return False
        pending=self.pending+events
        atomic_write(self.journal,canonical(pending))
        self.pending=pending; self.audit_seen=sequence; self.fill_offset+=len(new_fills)
        return True
    def drain(self):
        # Flush outside the control lock; never advance the durable cursor
        # before the corresponding PostgreSQL records have committed.
        self.flush()
        while True:
            with self.lock:
                collected=self.collect()
            if not collected: return
            self.flush()
    def archive_failure(self,exc):
        with self.lock:
            self.db_ok=False
            self.error=type(exc).__name__
            self.action('emergency')
    def step(self):
        # The worker exclusively owns pending events and archive cursors.
        # Database waits must not hold the engine control lock.
        try:
            self.drain()
            self.archive.record('health',{'mode':'offline_paper'})
            with self.lock: self.db_ok=True
        except Exception as exc:
            self.archive_failure(exc)
        super().step()
        try:
            self.drain()
        except Exception as exc:
            self.archive_failure(exc)
    def action(self,action):
        with self.lock:
            if action=='start' and not self.db_ok: raise ValueError('archive unavailable')
            super().action(action)
    def control_state(self):
        with self.lock:
            return {**super().control_state(),'archive_ok':self.db_ok}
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
                self.connection.settimeout(5)
                d=parse_qs(self.rfile.read(n).decode(),strict_parsing=True)
                if not secrets.compare_digest(d['token'][0],console.token): return self.send(403,'Forbidden')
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
