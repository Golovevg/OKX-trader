"""Paused, flat paper-only configuration changes; persistent version journal."""
import json, tempfile, hashlib
from pathlib import Path
from paper_console import load
from paper_dashboard import refresh_specs
from paper_cycle import PaperCycle
from recovery import canonical, atomic_write

class ConfigManager:
    def __init__(self, console, path, archive, get):
        self.console=console; self.path=Path(path); self.archive=archive; self.get=get
    def apply(self, candidate):
        c=self.console
        with c.lock:
            r=c.runtime
            if c.cycle.poll_lock.locked(): raise ValueError('market polling in progress; retry after cycle')
            if c.stop_requested.is_set() or r.risk.halted or r.sim.halted or c.applied_revision is not None or not c.gate.paused or r.meta or r.risk.pending or any(p.quantity for p in r.ledger.positions.values()) or any(o.status in ('open','partial') for o in r.sim.orders.values()):
                raise ValueError('pause and flatten first')
            if candidate['capital']!=c.config['capital'] or candidate['mode']!='offline_paper': raise ValueError('session identity')
            verified=refresh_specs(candidate,self.get)
            with tempfile.TemporaryDirectory() as t:
                p=Path(t)/'config'; p.write_bytes(canonical(verified)); cfg,capital,limits,specs,rules=load(p)
            if r.account()['equity']<=r.peak*(1-limits.drawdown): raise ValueError('drawdown limit already breached')
            cycle=PaperCycle(r,rules,specs,c.cycle.report,get=c.cycle.get,clock=c.cycle.clock)
            cycle.lock=c.lock
            c.cycle.generation+=1
            cycle.scanner.seen=set(c.cycle.scanner.seen); cycle.scanner.audit=list(c.cycle.scanner.audit); cycle.scanner.audit_sequence=c.cycle.scanner.audit_sequence
            previous=c.config
            key=hashlib.sha256(canonical(previous)).hexdigest()
            backup=self.path.with_name('config-'+key+'.json')
            atomic_write(backup,canonical(previous))
            self.archive.record('configuration_prepared',dict(previous=previous,candidate=cfg))
            c.commit_config(cfg,None)
            c.config=cfg; r.risk.limits=limits; r.max_positions=cfg['max_positions']; c.cycle=cycle
            c.report=None; c.publish_control_observation()
            return key
    def rollback(self,key):
        if len(key)!=64 or any(x not in '0123456789abcdef' for x in key): raise ValueError('version')
        raw=self.path.with_name('config-'+key+'.json').read_bytes(); candidate=json.loads(raw)
        if hashlib.sha256(canonical(candidate)).hexdigest()!=key: raise ValueError('checksum')
        return self.apply(candidate)
