"""Offline closed-bar scanner. Explicit quote events; no exchange access."""
from dataclasses import dataclass, field, asdict
import hashlib
import json
from pathlib import Path
from recovery import atomic_write, canonical, checksummed
from decision_journal import DecisionJournal
from types import MappingProxyType
from decimal import Decimal as D
from strategies import StrategyState,Signal,required_bars
from risk_engine import Request
from execution_sim import positive

@dataclass(frozen=True)
class Rule:
    instrument: str
    strategy: str
    interval_ms: int
    priority: int = 0
    parameters: dict = field(default_factory=dict)
    reward: D = D(2)

    def __post_init__(self):
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))

@dataclass(frozen=True)
class Quote:
    timestamp: int
    bid: D
    ask: D
    group: str
    lot_step: D
    min_lots: D
    base_per_lot: D
    leverage: D

def exact_bar_time(value):
    # Signed integer offsets remain supported by deterministic local fixtures.
    if type(value) is int:return value
    if isinstance(value,str):
        digits=value[1:] if value.startswith('-') else value
        if digits.isascii() and digits.isdecimal():return int(value)
    raise ValueError('invalid bar timestamp')

class Scanner:
    MAX_HISTORY_ROWS = 10000
    def __init__(self, runtime, rules, checkpoint=None):
        self.runtime = runtime
        self.rules = tuple(rules)
        self.seen = set()
        self.audit = []
        self.audit_sequence = 0
        self.history_cache = {}
        self.states = {}
        self.checkpoint = Path(checkpoint) if checkpoint is not None else None
        keys = [(r.instrument,r.strategy,r.interval_ms) for r in self.rules]
        self.minimum={(r.instrument,r.strategy,r.interval_ms):required_bars(r.strategy,**r.parameters) for r in self.rules}
        if len(set(keys)) != len(keys) or any(type(r.interval_ms) is not int or r.interval_ms <= 0 or not positive(r.reward) for r in self.rules):
            raise ValueError('invalid rules')

        if self.checkpoint is not None and self.checkpoint.exists():
            self.restore()
        self.journal=DecisionJournal(self.checkpoint.with_name(self.checkpoint.name+'.audit.sqlite')) if self.checkpoint is not None else None
        if self.journal is not None:
            rows=self.journal.recent()
            self.audit=[(order_id,reason) for _,order_id,reason in rows]
            self.audit_sequence=rows[-1][0] if rows else 0

    def begin_decision(self,order_id):
        return self.journal.begin(order_id) if self.journal is not None else None

    def finish_decision(self,seq,order_id,reason):
        if self.journal is not None: self.journal.finish(seq,reason)
        self.audit.append((order_id,reason))
        self.audit_sequence=seq if seq is not None else self.audit_sequence+1
        if len(self.audit)>1000: del self.audit[:-1000]


    def identity(self):
        return [{"key":[r.instrument,r.strategy,r.interval_ms],"parameters":dict(r.parameters),
                 "priority":r.priority,"reward":str(r.reward)} for r in self.rules]

    def save(self):
        if self.checkpoint is None: return
        streams=[]
        for key,state in self.states.items():
            data={k:v for k,v in vars(state).items() if k not in ('last','params','strategy','minimum')}
            data['last']=asdict(state.last)
            streams.append({"key":list(key),"state":data,"history":self.history_cache[key]})
        payload={"version":1,"rules":self.identity(),"streams":streams,"seen":[list(k) for k in sorted(self.seen)]}
        data,_=checksummed(payload,'payload')
        if self.checkpoint.exists() and self.checkpoint.read_bytes()==data: return
        atomic_write(self.checkpoint,data)

    def restore(self):
        envelope=json.loads(self.checkpoint.read_bytes())
        payload=envelope["payload"]
        if envelope["sha256"]!=hashlib.sha256(canonical(payload)).hexdigest() or type(payload["version"]) is not int or payload["version"]!=1 or payload["rules"]!=self.identity():
            raise ValueError('invalid strategy checkpoint or changed configuration')
        rules={(r.instrument,r.strategy,r.interval_ms):r for r in self.rules}
        for stream in payload["streams"]:
            key=tuple(stream["key"])
            if key not in rules or key in self.states: raise ValueError('invalid strategy stream')
            r=rules[key]; state=StrategyState(r.strategy,**r.parameters)
            data=stream["state"]
            expected=set(vars(state))-{'params','strategy','minimum'}
            if set(data)!=expected: raise ValueError('invalid strategy state fields')
            history=[tuple(x) for x in stream["history"]]
            if not history or len(history)>self.MAX_HISTORY_ROWS or any(len(x)!=9 or str(x[8])!='1' for x in history):
                raise ValueError('invalid strategy checkpoint history')
            timestamps=[exact_bar_time(x[0]) for x in history]
            if any(b-a!=r.interval_ms for a,b in zip(timestamps,timestamps[1:])):
                raise ValueError('invalid strategy checkpoint continuity')
            if type(data['count']) is not int or data['count']<len(history) or type(data['prev_ts']) is not int or data['prev_ts']!=timestamps[-1]:
                raise ValueError('invalid strategy checkpoint cursor')
            last=Signal(**data['last'])
            if type(last.ts) is not int or type(last.target) is not int or type(data['pos']) is not int or last.ts!=data['prev_ts'] or last.target!=data['pos'] or last.target not in (-1,0,1):
                raise ValueError('invalid strategy checkpoint signal')
            for name in ('highs','lows','closes','tr'):
                if not isinstance(data[name],list): raise ValueError('invalid strategy checkpoint buffer')
            width=max(state.params['entry'],state.params['exit'])
            if len(data['highs'])!=min(width,data['count']) or len(data['lows'])!=len(data['highs']) or len(data['closes'])!=min(state.params['lookback'],data['count']) or len(data['tr'])!=(data['count'] if data['count']<state.params['atr_n'] else 0):
                raise ValueError('invalid strategy checkpoint buffer length')
            from math import isfinite
            numbers=[*data['highs'],*data['lows'],*data['closes'],*data['tr'],data['ef'],data['es']]
            if data['atr'] is not None: numbers.append(data['atr'])
            if last.stop_distance is not None: numbers.append(last.stop_distance)
            if not all(type(v) in (float,int) and isfinite(v) and v>=0 for v in numbers):
                raise ValueError('invalid strategy checkpoint numbers')
            if (data['atr'] is None)!=(data['count']<state.params['atr_n']) or (last.stop_distance is None)!=(last.target==0) or (last.target and last.stop_distance<=0):
                raise ValueError('invalid strategy checkpoint readiness')
            state.__dict__.update({**data,'last':last})
            self.states[key]=state; self.history_cache[key]=history
        self.seen={tuple(k) for k in payload["seen"]}
        if any(len(k)!=4 or k[:3] not in rules or type(k[3]) is not int for k in self.seen):
            raise ValueError('invalid strategy checkpoint deduplication')

    def scan(self, histories, quotes, now):
        if type(now) is not int or now<0:raise ValueError('invalid scan clock')
        # Old bar keys cannot become eligible again under the freshness gate.
        self.seen={k for k in self.seen if now-k[3]<2*k[2]}
        candidates = {}
        prepared={}
        staged_states={}
        staged_histories={}
        for r in self.rules:
            rows = histories.get((r.instrument,r.interval_ms), [])
            q = quotes.get(r.instrument)
            if not rows or q is None: continue
            if type(q.timestamp) is not int or q.timestamp<0 or not 0 <= now-q.timestamp <= self.runtime.risk.limits.max_age_ms or not positive(q.bid) or not positive(q.ask) or q.bid > q.ask: continue
            # Validate and materialize each candle stream once per poll. Rules
            # share this immutable history; their indicator cursors remain independent.
            source=(r.instrument,r.interval_ms)
            if source not in prepared:
                stamped=[(exact_bar_time(x[0]),x) for x in rows]
                closed=[(t,x) for t,x in stamped if t+r.interval_ms<=now]
                incoming={t:tuple(x) for t,x in closed}
                if len(incoming)!=len(closed) or any(len(x)!=9 or str(x[8])!='1' for _,x in closed):
                    raise ValueError('invalid closed history')
                ordered=tuple(x for _,x in sorted(incoming.items()))
                if any(int(b[0])-int(a[0])!=r.interval_ms for a,b in zip(ordered,ordered[1:])):
                    raise ValueError('history continuity lost')
                if len(ordered)>self.MAX_HISTORY_ROWS:
                    raise ValueError('strategy history capacity exceeded; reconciliation required')
                prepared[source]=(incoming,ordered)
            incoming,ordered=prepared[source]
            if not ordered: continue
            stream=(r.instrument,r.strategy,r.interval_ms)
            previous=self.history_cache.get(stream,[])
            state=self.states.get(stream)
            if state is None:
                state=StrategyState(r.strategy,**r.parameters)
            if previous:
                last=state.prev_ts
                if max(incoming)<last or min(incoming)>last+r.interval_ms:
                    raise ValueError('history continuity lost')
                for x in previous:
                    t=int(x[0])
                    if t in incoming and tuple(x)!=incoming[t]:
                        raise ValueError('closed candle revised')
                ordered_new=[x for x in ordered if int(x[0])>last]
            else:
                ordered_new=ordered
            if ordered_new:
                from copy import deepcopy
                state=deepcopy(state)
                for x in ordered_new:
                    state.push(x)
            staged_states[stream]=state
            staged_histories[stream]=ordered
            if state.count<self.minimum[stream]:continue
            s=state.last
            end = s.ts+r.interval_ms
            if not end <= q.timestamp or now-end >= r.interval_ms: continue
            key = (r.instrument,r.strategy,r.interval_ms,s.ts)
            if s.target and s.stop_distance is None: continue
            candidates.setdefault(r.instrument,[]).append((r,s,q,key))
        self.states.update(staged_states)
        self.history_cache.update(staged_histories)
        self.save()  # persist the indicator cursor before any order decisions
        selected = []
        for instrument, items in candidates.items():
            if len(items) != sum(r.instrument == instrument for r in self.rules): continue
            from portfolio import consensus
            side, distance = consensus([s for r,s,q,k in items])
            active = [x for x in items if x[1].target == side]
            if hasattr(self.runtime, 'apply_signal') and self.runtime.apply_signal(instrument, side, now):
                self.seen.update(k for r,s,q,k in items)
                continue
            if not side: continue
            r,s,q,key = min(active,key=lambda x:(-x[0].priority,x[0].strategy,x[0].interval_ms))
            if any(k in self.seen for _,_,_,k in items): continue
            from dataclasses import replace
            selected.append((r,replace(s,stop_distance=distance),q,key))
        for r,s,q,key in sorted(selected,key=lambda x:(-x[0].priority,x[0].instrument)):
            price = q.ask if s.target == 1 else q.bid
            distance = D(str(s.stop_distance))
            stop = price-s.target*distance
            target = price+s.target*distance*r.reward
            if not positive(stop) or not positive(target): continue
            order_id = ':'.join(map(str,key))
            # Observed spread is a conservative scenario allowance, not a
            # measured market-impact estimate. Do not silently budget zero.
            slippage = (q.ask-q.bid)/q.bid
            if slippage >= 1: continue
            request = Request(order_id,r.instrument,q.group,s.target,price,stop,q.lot_step,q.min_lots,q.base_per_lot,q.leverage,self.runtime.sim.fee,slippage,q.timestamp)
            # Write ahead of execution: a crash may skip an entry, but must
            # never replay a different rule from the same consumed bar group.
            keys={k for _,_,_,k in candidates[r.instrument]}
            if self.checkpoint is not None:
                self.seen.update(keys)
                self.save()
            seq=self.begin_decision(order_id)
            try:
                decision=self.runtime.submit(request,target,now)
            except Exception:
                self.finish_decision(seq,order_id,'submission_unconfirmed')
                raise
            self.finish_decision(seq,order_id,decision.reason)
            if decision.accepted: self.seen.update(keys)
            elif self.checkpoint is not None:
                self.seen.difference_update(keys)
                self.save()
        self.save()
        return list(self.audit)
