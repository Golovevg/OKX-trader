"""Offline simulator checkpoints. Single writer; recovery always halts."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from decimal import Decimal as D
from execution_sim import ExecutionSimulator, Order, Fill, positive, validate_new_order


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def checksummed(value, key='state'):
    """Return the canonical envelope and digest without encoding its payload twice."""
    raw=canonical(value)
    digest=hashlib.sha256(raw).hexdigest()
    # The only envelope keys used here are state/payload and sha256. Preserve
    # canonical key ordering and exact version-1 bytes for existing readers.
    if key=='state': data=b'{"sha256":"'+digest.encode()+b'","state":'+raw+b'}'
    elif key=='payload': data=b'{"payload":'+raw+b',"sha256":"'+digest.encode()+b'"}'
    else: raise ValueError('unsupported envelope key')
    return data,digest


def record_row(obj):
    return {k:str(v) if isinstance(v,D) else v for k,v in vars(obj).items()}

def encode(sim):
    state = dict(version=1, fee=str(sim.fee), latency=sim.latency,
                 orders=[record_row(o) for o in sim.orders.values()],
                 fills=[record_row(f) for f in sim.fills], last=sim.last)
    return checksummed(state)[0]


def decode_order(r):
    o=Order(**{**r,'quantity':D(r['quantity']),'filled':D(r['filled']), 'limit':None if r['limit'] is None else D(r['limit'])})
    validate_new_order(Order(o.id,o.instrument,o.side,o.quantity,o.submitted_ms,o.limit))
    if not o.filled.is_finite() or not 0<=o.filled<=o.quantity or o.status not in ('open','partial','filled','cancelled'):
        raise ValueError('invalid order state')
    if o.status=='filled' and o.filled!=o.quantity or o.status=='open' and o.filled!=0 or o.status=='partial' and not 0<o.filled<o.quantity:
        raise ValueError('invalid status')
    return o

def restore_last(sim,last):
    if not isinstance(last,dict) or any(not isinstance(k,str) or type(v) is not int or v<0 for k,v in last.items()):
        raise ValueError('invalid timestamps')
    sim.last=last

def decode_fill(r,sim):
    f=Fill(**{**r,**{k:D(r[k]) for k in ('quantity','price','fee')}})
    o=sim.orders[f.order_id]
    if not positive(f.quantity) or not positive(f.price) or f.fee!=f.quantity*f.price*sim.fee or type(f.timestamp_ms) is not int or not o.submitted_ms<f.timestamp_ms<=sim.last.get(o.instrument,-1) or f.timestamp_ms<o.submitted_ms+sim.latency or (o.limit is not None and o.side*(f.price-o.limit)>0):
        raise ValueError('invalid fill')
    return f,o

def decode(raw):
    envelope=json.loads(raw)
    s=envelope['state']
    if s['version'] != 1 or hashlib.sha256(canonical(s)).hexdigest()!=envelope['sha256']:
        raise ValueError('invalid checkpoint')
    sim=ExecutionSimulator(D(s['fee']),s['latency'])
    for r in s['orders']:
        o=decode_order(r)
        if o.id in sim.orders: raise ValueError('invalid order')
        sim.orders[o.id]=o
        if o.status in ('open','partial'): sim.active.add(o.id)
    restore_last(sim,s['last'])
    totals={k:D(0) for k in sim.orders}
    seen=set()
    for r in s['fills']:
        f,o=decode_fill(r,sim)
        key=(f.order_id,f.timestamp_ms)
        if key in seen: raise ValueError('invalid fill')
        seen.add(key); totals[o.id]+=f.quantity; sim.fills.append(f)
    if any(totals[k]!=o.filled for k,o in sim.orders.items()):
        raise ValueError('fill totals mismatch')
    sim.changed_orders.update(sim.orders)  # legacy migration must persist every order
    sim.halt()
    return sim


def atomic_write(path, data):
    path=Path(path)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
        d=os.open(path.parent,os.O_RDONLY)
        try: os.fsync(d)
        finally: os.close(d)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def save(path, sim):
    path=Path(path); backup=path.with_name(path.name+'.bak')
    data=encode(sim); decode(data)
    if path.exists():
        old=path.read_bytes()
        decode(old)  # never overwrite a good backup with corrupt data
        atomic_write(backup,old)
    atomic_write(path,data)


def restore(path):
    path=Path(path)
    errors=[]
    for candidate in (path,path.with_name(path.name+'.bak')):
        try: return decode(candidate.read_bytes()),candidate
        except (OSError,ValueError,TypeError,KeyError,ArithmeticError,AttributeError) as e:
            errors.append(f'{candidate.name}: {e}')
    raise ValueError('No valid checkpoint: '+'; '.join(errors))
