"""Offline multi-instrument coordinator, single writer, fail-closed recovery."""
from continuous_runtime import *
from risk_engine import Exposure, Limits
from financial_model import funding
from execution_sim import validate_book
from recovery import checksummed, record_row
from runtime_history import History, preview
from runtime_cache import bind_runtime, DiskMap
from runtime_telemetry import RuntimeTelemetry
from time import monotonic_ns
import sqlite3

class MultiRuntime(ContinuousRuntime):
    def __init__(self,path,store,capital,max_positions=10,*,limits=Limits(),disk_cache=True):
        if type(max_positions) is not int or max_positions<1: raise ValueError('max_positions')
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True); self.store=store; self.lock=RLock(); self.max_positions=max_positions
        self.risk=RiskEngine(limits); self.sim=ExecutionSimulator(); self.ledger=Ledger(capital)
        self.telemetry=RuntimeTelemetry(); self._checkpoint_bytes=None
        self.cash_events={}; self._pending_cash={}; self._cash_total=D(0); self.meta={}; self.marks={}; self.peak=capital; self.recovered=False
        self.history=History(self.path); self._history_head=None; self._saved_fills=0; self._saved_orders=0
        backup=self.path.with_name(self.path.name+'.bak')
        if self.path.exists() or backup.exists():
            for p in (self.path,backup):
                try:
                    s=self.read_envelope(p)
                    risk=RiskEngine(limits); cache=None; pending_cash={}
                    if s['version']==2:
                        settings=s['sim_settings']
                        if set(settings)!={'fee','latency','last'}: raise ValueError('invalid simulator settings')
                        sim=ExecutionSimulator(D(settings['fee']),settings['latency']); ledger=Ledger(capital)
                        if disk_cache: cache=bind_runtime(sim,ledger,risk,self.path.parent)
                        events=DiskMap(cache,'cash_events') if cache is not None else {}
                        self.history.restore(s['history_head'],settings,sim,ledger,events)
                    else:
                        sim=decode(s['sim'].encode()); ledger=Ledger.replay(capital,sim)
                        if disk_cache: cache=bind_runtime(sim,ledger,risk,self.path.parent)
                        events=DiskMap(cache,'cash_events') if cache is not None else {}
                    if D(s['capital'])!=capital: raise ValueError('capital mismatch')
                    if not isinstance(s['marks'],dict) or not isinstance(s['meta'],dict):
                        raise ValueError('invalid checkpoint metadata')
                    marks={k:D(v) for k,v in s['marks'].items()}; meta=s['meta']; peak=D(s['peak'])
                    if set(marks)!=set(meta): raise ValueError('inconsistent checkpoint marks')
                    for instrument,m in meta.items():
                        if not isinstance(m,dict) or not isinstance(instrument,str) or not instrument:
                            raise ValueError('invalid position metadata')
                        entry=sim.orders[m['entry']]
                        if entry.instrument!=instrument or not all(positive(D(m[k])) for k in ('stop','target','leverage')) or not positive(marks[instrument]):
                            raise ValueError('invalid entry metadata')
                        if m['exit'] is not None:
                            exit_order=sim.orders[m['exit']]
                            if exit_order.instrument!=instrument or exit_order.side!=-entry.side:
                                raise ValueError('invalid exit metadata')
                    if not peak.is_finite() or peak<capital: raise ValueError('invalid peak')
                    if type(s.get('clean_shutdown',False)) is not bool: raise ValueError('invalid shutdown seal')
                    if any(v.quantity and k not in meta for k,v in ledger.positions.items()): raise ValueError('missing metadata')
                    ledger.account(marks,{k:D(v['leverage']) for k,v in meta.items()})
                    if s['version']==2 and 'cash_count' in s:
                        if 'cash_events' in s or type(s['cash_count']) is not int or len(events)!=s['cash_count']: raise ValueError('cash event count')
                        cash_total=sum((D(v['amount']) for v in events.values()),D(0))
                        if cash_total!=D(s['cash_total']): raise ValueError('cash total mismatch')
                    else:
                        legacy=s.get('cash_events',{})
                        if len(events) or not isinstance(legacy,dict): raise ValueError('cash events')
                        cash_total=D(0)
                        for k,v in legacy.items():
                            if not D(v['amount']).is_finite(): raise ValueError('cash events')
                            events[k]=v; cash_total+=D(v['amount'])
                        pending_cash=legacy
                    self.cash_events=events; self._cash_total=cash_total; self._pending_cash=pending_cash
                    if s['version']==2 and s['history_preview']!=preview(sim): raise ValueError('history preview mismatch')
                    self.sim=sim; self.ledger=ledger; self.risk=risk; self.meta=meta; self.marks=marks; self.peak=peak; self.recovered=True; self.risk.halted=True
                    self._cache=cache; self._history_head=None; self._saved_fills=0; self._saved_orders=0
                    if s['version']==2:
                        self._history_head=s['history_head']; self._saved_fills=len(sim.fills); self._saved_orders=len(sim.orders)
                        # History.restore already tracks only cancellations caused by recovery.
                    # Only a verified primary checkpoint explicitly sealed at a flat,
                    # paused, non-halted shutdown can resume without manual recovery.
                    if p==self.path and s.get('clean_shutdown') is True and not meta and not marks and not any(v.quantity for v in ledger.positions.values()) and (s['version']==1 or not sim.changed_orders) and self.store.status().get('paused') is True and s.get('risk_limits')==self.limit_identity() and self.healthy_account():
                        self.sim.halted=False; self.risk.halted=False; self.recovered=False
                    break
                except (OSError,ValueError,KeyError,TypeError,ArithmeticError,AttributeError,IndexError,sqlite3.Error): continue
            else: raise ValueError('no valid checkpoint')
            # Repair primary without replacing the last valid backup.
            if p==backup: atomic_write(self.path,backup.read_bytes())
        else:
            if disk_cache:
                self._cache=bind_runtime(self.sim,self.ledger,self.risk,self.path.parent)
                self.cash_events=DiskMap(self._cache,'cash_events')
            self.persist()
            self.persist()  # establish both durable copies for a new session
        if disk_cache and not hasattr(self,'_cache'):
            self._cache=bind_runtime(self.sim,self.ledger,self.risk,self.path.parent)
        self.telemetry.cache_metrics=self._cache.metrics if getattr(self,'_cache',None) is not None else None
        # Consume the clean seal before allowing any activity. A crash on this
        # session must not be mistaken for another orderly shutdown.
        if self.path.exists() and not self.recovered and not self.risk.halted:
            self.persist()
    def limit_identity(self):
        from dataclasses import asdict
        return {k:str(v) if isinstance(v,D) else v for k,v in asdict(self.risk.limits).items()}
    def healthy_account(self):
        a=self.account()
        return all(a[k].is_finite() for k in ('equity','free_margin')) and self.peak.is_finite() and self.peak>=a['equity']>self.peak*(1-self.risk.limits.drawdown) and a['free_margin']>=0
    @staticmethod
    def read_envelope(path):
        e=json.loads(path.read_bytes()); s=e['state']
        if s['version'] not in (1,2) or hashlib.sha256(canonical(s)).hexdigest()!=e['sha256']: raise ValueError('checksum')
        return s
    @staticmethod
    def read(path):
        s=MultiRuntime.read_envelope(path)
        if s['version']==2:
            settings=s['sim_settings']
            if set(settings)!={'fee','latency','last'}: raise ValueError('invalid simulator settings')
            s=dict(s,sim=History(path).load(s['history_head'],settings))
            if 'cash_count' in s: s['cash_events']=History(path).load_cash(s['history_head'])
        return s
    def persist(self,*,clean_shutdown=False):
        started=monotonic_ns(); success=False
        try:
            digest=self._persist(clean_shutdown=clean_shutdown)
            success=True
            return digest
        finally: self.telemetry.checkpoint(started,success,self._checkpoint_bytes)
    def _persist(self,*,clean_shutdown=False):
        if type(clean_shutdown) is not bool: raise ValueError('invalid shutdown seal')
        if clean_shutdown and (self.store.status().get('paused') is not True or self.risk.halted or self.sim.halted or self.meta or self.marks or self.risk.pending or any(p.quantity for p in self.ledger.positions.values()) or self.sim.active or not self.healthy_account()):
            raise ValueError('clean shutdown requires paused flat healthy engine')
        try:
            if getattr(self,'_cache',None) is not None: self._cache.check_space()
            if len(self.sim.fills)<self._saved_fills or len(self.sim.orders)<self._saved_orders: raise ValueError('simulator history truncated')
            dirty=self.sim.changed_orders
            if len(self.sim.orders)-self._saved_orders>len(dirty): raise ValueError('untracked orders')
            head=self._history_head
            from itertools import islice
            ids=iter(sorted(dirty)); fills=iter(range(self._saved_fills,len(self.sim.fills))); cash=iter(self._pending_cash.items())
            while True:
                order_ids=list(islice(ids,1000)); fill_ids=list(islice(fills,1000)); cash_rows=list(islice(cash,1000))
                if not order_ids and not fill_ids and not cash_rows:
                    if head==self._history_head: self.history.append(head,[],[])
                    break
                new_fills=self.sim.fills[fill_ids[0]:fill_ids[-1]+1] if fill_ids else []
                head=self.history.append(head,[record_row(self.sim.orders[k]) for k in order_ids],[record_row(f) for f in new_fills],cash_rows)
            s=dict(version=2,clean_shutdown=clean_shutdown,risk_limits=self.limit_identity(),cash_count=len(self.cash_events),cash_total=str(self._cash_total),capital=str(self.ledger.capital),history_head=head,history_preview=preview(self.sim),sim_settings=dict(fee=str(self.sim.fee),latency=self.sim.latency,last=self.sim.last),meta=self.meta,marks={k:str(v) for k,v in self.marks.items()},peak=str(self.peak))
            if self.path.exists():
                old=self.path.read_bytes()
                envelope=json.loads(old); previous=envelope['state']
                if previous['version'] not in (1,2) or hashlib.sha256(canonical(previous)).hexdigest()!=envelope['sha256']: raise ValueError('checksum')
                backup=self.path.with_name(self.path.name+'.bak')
                if previous==s:
                    # An explicit repeat persist must refresh a lagging backup.
                    # Only skip when both durable copies already agree.
                    if not backup.exists() or backup.read_bytes()!=old:
                        atomic_write(backup,old)
                    self._history_committed(head)
                    self._checkpoint_bytes=len(old)
                    return envelope['sha256']
                atomic_write(backup,old)
            data,digest=checksummed(s)
            atomic_write(self.path,data)
            self._history_committed(head)
            self._checkpoint_bytes=len(data)
            return digest
        except Exception:
            self.risk.halted=True; self.sim.halt(); raise
    def _history_committed(self,head):
        self._history_head=head; self._saved_fills=len(self.sim.fills); self._saved_orders=len(self.sim.orders); self.sim.changed_orders.clear(); self._pending_cash.clear()
    def account(self):
        a=self.ledger.account(self.marks,{k:D(v['leverage']) for k,v in self.meta.items()})
        cash=self._cash_total
        a['cash_adjustments']=cash; a['equity']+=cash; a['free_margin']+=cash
        return a
    def record_cash_events(self,events):
        """One accounting path for current and historical funding settlements."""
        with self.lock:
            import sqlite3
            try:
                for key,event in events.items():
                    if key in self.cash_events or not D(event['amount']).is_finite(): raise ValueError('invalid cash event')
            except sqlite3.Error:
                self.risk.halted=True
                try: self.sim.halt()
                except sqlite3.Error: pass
                raise
            try:
                for key,event in events.items():
                    self.cash_events[key]=event
                    self._pending_cash[key]=event
                    self._cash_total+=D(event['amount'])
            except Exception:
                self.risk.halted=True; self.sim.halt(); raise
    def accrue_funding(self,instrument,t,mark,rate):
        """Explicit settlement event; must arrive before subsequent fills."""
        with self.lock:
            if type(t) is not int or t<0: raise ValueError('timestamp')
            key=f'funding:{instrument}:{t}'
            payload=dict(mark=str(mark),rate=str(rate))
            if key in self.cash_events:
                if self.cash_events[key]['inputs']!=payload: raise ValueError('conflicting settlement')
                return False
            if t<=self.sim.last.get(instrument,-1): raise ValueError('late settlement; reconcile against historical fills')
            p=self.ledger.positions.get(instrument,Position())
            amount=funding(p.quantity,mark,rate)
            event=dict(inputs=payload,amount=str(amount))
            self.record_cash_events({key:event})
            a=self.account(); self.peak=max(self.peak,a['equity'])
            if a['equity']<=self.peak*(1-self.risk.limits.drawdown) or a['free_margin']<0:
                self.risk.halted=True
                for m in self.meta.values(): self.sim.cancel(m['entry'])
            self.persist(); return True
    def submit(self,request,target,now):
        with self.lock:
            if not self.ready() or len(self.meta)>=self.max_positions or request.instrument in self.meta: return Decision(False,'busy_or_halted')
            if request.id.startswith('exit:') or request.id in self.sim.orders or request.fee!=self.sim.fee or not positive(target) or request.side*(target-request.price*(1+request.side*request.slippage))<=0: return Decision(False,'invalid_entry')
            # Full original reservations remain held. Add any marked risk or
            # gross exposure exceeding them, including the unfilled remainder.
            excess=[]
            for instrument,m in self.meta.items():
                p=self.ledger.positions.get(instrument,Position())
                if not p.quantity: continue
                entry=self.sim.orders[m['entry']]
                reserved=self.risk.pending.get(entry.id)
                last=self.sim.last.get(instrument)
                if reserved is None or last is None or not 0<=now-last<=self.risk.limits.max_age_ms:
                    self.risk.halted=True
                    for item in self.meta.values(): self.sim.cancel(item['entry'])
                    self.persist()
                    return Decision(False,'unreconciled_or_stale_exposure')
                mark=self.marks[instrument]; side=1 if p.quantity>0 else -1
                stop=D(m['stop']); slip=D(m.get('slippage','0'))
                stopfill=stop*(1-side*slip)
                residual=abs(p.quantity)*max(D(0),side*(mark-stopfill)+stopfill*self.sim.fee)
                remaining=(entry.quantity-entry.filled)/entry.quantity if entry.status in ('open','partial') else D(0)
                risk=max(D(0),residual+reserved.risk*remaining-reserved.risk)
                notional=max(D(0),abs(p.quantity)*mark+reserved.notional*remaining-reserved.notional)
                excess.append(Exposure('marked:'+entry.id,instrument,reserved.group,risk,notional,D(0)))
            a=self.account(); self.peak=max(self.peak,a['equity']); s=Snapshot(a['equity'],self.peak,a['free_margin'],now,True,True,True,tuple(excess))
            d=self.risk.reserve(s,request,now)
            if not d.accepted: return d
            try:
                self.sim.submit(Order(request.id,request.instrument,request.side,d.lots*request.base_per_lot,now,request.price*(1+request.side*request.slippage)))
                self.meta[request.instrument]=dict(entry=request.id,stop=str(request.stop),target=str(target),leverage=str(request.leverage),slippage=str(request.slippage),exit=None)
                self.marks[request.instrument]=request.price; self.persist(); return d
            except Exception:
                self.risk.halted=True; self.sim.halt(); raise
    def apply_signal(self,instrument,side,now):
        """Cancel incompatible entry and request exit; never reverse in one scan."""
        with self.lock:
            m=self.meta.get(instrument)
            if not m: return False
            if self.sim.halted or self.risk.halted: return True
            entry=self.sim.orders[m['entry']]
            if side==entry.side: return True
            self.sim.cancel(entry.id)
            p=self.ledger.positions.get(instrument,Position())
            if p.quantity and not m['exit']:
                key='exit:'+entry.id
                self.sim.submit(Order(key,instrument,-1 if p.quantity>0 else 1,abs(p.quantity),now))
                m['exit']=key
            if not p.quantity:
                if entry.id in self.risk.pending: self.risk.resolve(entry.id,exchange_confirmed=True)
                del self.meta[instrument]; self.marks.pop(instrument,None)
            self.persist()
            return True

    def tick(self,instrument,t,bid,ask,available,*,book=None):
        with self.lock:
            if self.sim.halted:
                if not self.recovered: return []
                # Decoder cancelled all orders. Only protective liquidation is allowed.
                self.risk.halted=True
                self.sim.halted=False
                self.recovered=False
            try:
                if type(t) is not int or t<=self.sim.last.get(instrument,-1) or not positive(bid) or not positive(ask) or bid>ask or not isinstance(available,D) or not available.is_finite() or available<0:
                    raise ValueError('invalid market event')
                if book is not None:
                    bids,asks=validate_book(*book)
                    if bids[0][0]!=bid or asks[0][0]!=ask:
                        raise ValueError('book and quote mismatch')
                    book=(bids,asks)
                status=self.store.status()
                if status['mode']!='research':
                    self.risk.halted=True
                    for m in self.meta.values(): self.sim.cancel(m['entry'])
                    self.persist(); return []
                if status['paused'] or self.risk.halted:
                    for m in self.meta.values(): self.sim.cancel(m['entry'])
                m=self.meta.get(instrument); p=self.ledger.positions.get(instrument,Position())
                if m and p.quantity and (not m['exit'] or self.sim.orders[m['exit']].status=='cancelled'):
                    stop,target=D(m['stop']),D(m['target']); trigger=(bid<=stop or bid>=target) if p.quantity>0 else (ask>=stop or ask<=target)
                    if trigger or self.risk.halted:
                        self.sim.cancel(m['entry']); base='exit:'+m['entry']; key=base; n=0
                        while key in self.sim.orders:
                            n+=1; key=base+':'+str(n)
                        m['exit']=key; self.sim.submit(Order(m['exit'],instrument,-1 if p.quantity>0 else 1,abs(p.quantity),t))
                if book is None:
                    fills=self.sim.tick(instrument,t,bid,ask,available)
                else:
                    bids,asks=book
                    fills=self.sim.tick_book(instrument,t,bids,asks)
                for f in fills: self.ledger.apply(self.sim.orders[f.order_id],f)
                if m:
                    p=self.ledger.positions.get(instrument,Position()); self.marks[instrument]=bid if p.quantity>=0 else ask
                    if not p.quantity and self.sim.orders[m['entry']].status in ('filled','cancelled'):
                        if m['entry'] in self.risk.pending: self.risk.resolve(m['entry'],exchange_confirmed=True)
                        del self.meta[instrument]; del self.marks[instrument]
                a=self.account(); self.peak=max(self.peak,a['equity'])
                if a['equity']<=self.peak*(1-self.risk.limits.drawdown) or a['free_margin']<0:
                    self.risk.halted=True
                    for m in self.meta.values(): self.sim.cancel(m['entry'])
                self.persist(); return fills
            except Exception:
                self.risk.halted=True; self.sim.halt(); raise
