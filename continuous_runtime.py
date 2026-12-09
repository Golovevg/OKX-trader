"""Offline single-instrument runtime; durable metadata and fail-closed restart."""
from decimal import Decimal as D
from pathlib import Path
from threading import RLock
from dataclasses import replace
from execution_sim import ExecutionSimulator, Order, positive
from risk_engine import RiskEngine, Snapshot, Decision
from position_ledger import Ledger, Position
from recovery import atomic_write, canonical, encode, decode
import json, hashlib

class ContinuousRuntime:
    def __init__(self,path,store,capital):
        self.path=Path(path); self.store=store; self.lock=RLock()
        self.risk=RiskEngine(); self.sim=ExecutionSimulator(); self.ledger=Ledger(capital)
        self.meta=None; self.mark=None; self.peak=capital; self.exit_id=None
        if self.path.exists():
            e=json.loads(self.path.read_bytes()); s=e['state']
            if hashlib.sha256(canonical(s)).hexdigest()!=e['sha256'] or s['capital']!=str(capital): raise ValueError('checkpoint mismatch')
            self.sim=decode(s['sim'].encode()); self.ledger=Ledger.replay(capital,self.sim)
            self.meta=s['meta']; self.mark=None if s['mark'] is None else D(s['mark']); self.peak=D(s['peak']); self.exit_id=s['exit_id']; self.risk.halted=True
        else: self.persist()

    def persist(self):
        s=dict(capital=str(self.ledger.capital),sim=encode(self.sim).decode(),meta=self.meta,mark=None if self.mark is None else str(self.mark),peak=str(self.peak),exit_id=self.exit_id)
        try: atomic_write(self.path,canonical(dict(state=s,sha256=hashlib.sha256(canonical(s)).hexdigest())))
        except Exception:
            self.sim.halt(); self.risk.halted=True; raise

    def ready(self):
        try:
            s=self.store.status(); return not self.sim.halted and not self.risk.halted and s['mode']=='research' and s['paused'] is False
        except Exception:
            self.sim.halt(); self.risk.halted=True; raise

    def account(self):
        marks={}; lev={}
        if self.meta:
            i=self.meta['instrument']; marks[i]=self.mark; lev[i]=D(self.meta['leverage'])
        return self.ledger.account(marks,lev)

    def submit(self,request,target,now):
        with self.lock:
            if not self.ready() or self.meta is not None: return Decision(False,'busy_or_halted')
            if request.id in self.sim.orders or request.fee!=self.sim.fee or not positive(target) or request.side*(target-request.price*(1+request.side*request.slippage))<=0: return Decision(False,'invalid_entry')
            a=self.account(); s=Snapshot(a['equity'],self.peak,a['free_margin'],now,True,True,True)
            d=self.risk.reserve(s,request,now)
            if not d.accepted: return d
            try:
                self.sim.submit(Order(request.id,request.instrument,request.side,d.lots*request.base_per_lot,now,request.price*(1+request.side*request.slippage)))
                self.meta=dict(instrument=request.instrument,entry=request.id,stop=str(request.stop),target=str(target),leverage=str(request.leverage)); self.mark=request.price; self.persist()
            except Exception:
                self.sim.halt(); self.risk.halted=True; raise
            return d

    def tick(self,instrument,t,bid,ask,available):
        with self.lock:
            if not self.ready(): return []
            try:
                if self.meta and instrument==self.meta['instrument']:
                    p=self.ledger.positions.get(instrument,Position())
                    if p.quantity and not self.exit_id and self.ledger.exit_trigger(instrument,bid,ask,D(self.meta['stop']),D(self.meta['target'])):
                        self.sim.cancel(self.meta['entry']); self.exit_id='exit:'+self.meta['entry']; self.sim.submit(Order(self.exit_id,instrument,-1 if p.quantity>0 else 1,abs(p.quantity),t))
                fills=self.sim.tick(instrument,t,bid,ask,available)
                for f in fills: self.ledger.apply(self.sim.orders[f.order_id],f)
                if self.meta and instrument==self.meta['instrument']:
                    p=self.ledger.positions.get(instrument,Position()); self.mark=bid if p.quantity>=0 else ask
                    if self.exit_id and not p.quantity:
                        self.risk.resolve(self.meta['entry'],exchange_confirmed=True); self.meta=None; self.exit_id=None
                    a=self.account(); self.peak=max(self.peak,a['equity'])
                    if a['equity']<=self.peak*(1-self.risk.limits.drawdown) or a['free_margin']<0:
                        self.sim.halt(); self.risk.halted=True
                self.persist(); return fills
            except Exception:
                self.sim.halt(); self.risk.halted=True; raise
