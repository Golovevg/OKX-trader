"""Paused, flat paper-only configuration changes; persistent version journal."""
import json, hashlib
from threading import Lock
from copy import deepcopy
from pathlib import Path
from paper_console import load_config
from paper_dashboard import refresh_specs
from paper_cycle import PaperCycle
from recovery import canonical, atomic_write

class ConfigManager:
    def __init__(self, console, path, archive, get):
        self.console=console; self.path=Path(path); self.archive=archive; self.get=get; self.apply_lock=Lock()
    def _check(self):
        c=self.console; r=c.runtime
        if c.cycle.poll_lock.locked(): raise ValueError('market polling in progress; retry after cycle')
        if c.stop_requested.is_set() or r.risk.halted or r.sim.halted or c.applied_revision is not None or not c.gate.paused or r.meta or r.risk.pending or any(p.quantity for p in r.ledger.positions.values()) or r.sim.active:
            raise ValueError('pause and flatten first')
        if hasattr(c,'db_ok') and not c.db_ok: raise ValueError('archive unavailable')
    def apply(self, candidate):
        c=self.console
        with self.apply_lock:
            with c.lock:
                self._check()
                previous=deepcopy(c.config); old=c.cycle; generation=old.generation
                if candidate['capital']!=previous['capital'] or candidate['mode']!='offline_paper': raise ValueError('session identity')
            # Network and archive waits never hold the engine lock.
            verified=refresh_specs(candidate,self.get)
            cfg,_,limits,specs,rules=load_config(verified)
            self.archive.record('configuration_prepared',dict(previous=previous,candidate=cfg))
            with c.lock:
                self._check()
                if c.cycle is not old or old.generation!=generation or c.config!=previous:
                    raise ValueError('engine changed during configuration preparation')
                r=c.runtime
                if r.account()['equity']<=r.peak*(1-limits.drawdown): raise ValueError('drawdown limit already breached')
                cycle=PaperCycle(r,rules,specs,old.report,get=old.get,clock=old.clock)
                cycle.lock=c.lock
                cycle.scanner.seen=set(old.scanner.seen); cycle.scanner.audit=list(old.scanner.audit); cycle.scanner.audit_sequence=old.scanner.audit_sequence
                key=hashlib.sha256(canonical(previous)).hexdigest()
                backup=self.path.with_name('config-'+key+'.json')
                atomic_write(backup,canonical(previous))
                c.commit_config(cfg,None)
                old.generation+=1; old.retired=True
                c.config=cfg; r.risk.limits=limits; r.max_positions=cfg['max_positions']; c.cycle=cycle
                c.report=None; c.publish_control_observation()
                return key
    def rollback(self,key):
        if len(key)!=64 or any(x not in '0123456789abcdef' for x in key): raise ValueError('version')
        raw=self.path.with_name('config-'+key+'.json').read_bytes(); candidate=json.loads(raw)
        if hashlib.sha256(canonical(candidate)).hexdigest()!=key: raise ValueError('checksum')
        return self.apply(candidate)
