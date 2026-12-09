"""Paper configuration staging and PostgreSQL audit; no live endpoints."""
import json, hashlib, tempfile
from pathlib import Path
from paper_console import load
from recovery import canonical, atomic_write

class Archive:
    def __init__(self, connection): self.connection=connection
    def migrate(self):
        with self.connection.transaction(), self.connection.cursor() as c:
            c.execute('CREATE TABLE IF NOT EXISTS paper_events (event_id text PRIMARY KEY, kind text NOT NULL, payload jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now())')
    def record(self, kind, payload):
        raw=canonical(dict(kind=kind,payload=payload)); key=hashlib.sha256(raw).hexdigest()
        with self.connection.transaction(), self.connection.cursor() as c:
            c.execute('INSERT INTO paper_events(event_id,kind,payload) VALUES (%s,%s,%s::jsonb) ON CONFLICT DO NOTHING',(key,kind,raw.decode()))
        return key

def stage(console, candidate, directory, archive):
    """Stage only; never mutate a running runtime or overwrite its config."""
    with console.lock:
        r=console.runtime
        if not console.gate.paused or r.meta or any(p.quantity for p in r.ledger.positions.values()) or any(o.status in ('open','partial') for o in r.sim.orders.values()):
            raise ValueError('pause and flatten first')
        candidate=json.loads(json.dumps(candidate,allow_nan=False))
        candidate['specifications_verified']=False
        if candidate['capital']!=console.config['capital']: raise ValueError('capital change requires new session')
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'config.json'; p.write_bytes(canonical(candidate)); load(p)
        event=dict(previous=console.config,candidate=candidate)
        key=archive.record('configuration_staged',event)
        out=Path(directory)/('config-'+key+'.json'); atomic_write(out,canonical(candidate)); return out

def archive_snapshot(console, archive):
    with console.lock:
        s=console.snapshot()
        payload=json.loads(json.dumps(s,default=str,allow_nan=False))
        return archive.record('paper_snapshot',payload)
