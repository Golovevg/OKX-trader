"""Reconcile explicit settled funding with historical simulated fills.
Historical mark must be supplied at settlement, never substitute current mark.
"""
from decimal import Decimal as D
from financial_model import funding, check

def reconcile(runtime, instrument, settlements, through):
    """Apply known settlements in order; caller must establish schedule completeness."""
    if type(through) is not int or through < 0: raise ValueError('cutoff')
    rows = list(settlements)
    for t, mark, rate in rows:
        if type(t) is not int or not 0 <= t <= through: raise ValueError('settlement timestamp')
        check(mark, True); check(rate)
    with runtime.lock:
        pending = {}
        for t, mark, rate in sorted(rows):
            key = f'funding:{instrument}:{t}'
            # Settlement precedes executions at the identical timestamp.
            q = sum((runtime.sim.orders[f.order_id].side*f.quantity for f in runtime.sim.fills
                     if f.timestamp_ms < t and runtime.sim.orders[f.order_id].instrument == instrument), D(0))
            event = dict(inputs=dict(mark=str(mark), rate=str(rate)), amount=str(funding(q,mark,rate)))
            old = pending.get(key, runtime.cash_events.get(key))
            if old is not None:
                if any(D(old['inputs'][k]) != D(event['inputs'][k]) for k in ('mark','rate')) or D(old['amount']) != D(event['amount']):
                    raise ValueError('conflicting settlement')
            else: pending[key] = event
        if not pending: return 0
        runtime.record_cash_events(pending)
        a = runtime.account(); runtime.peak = max(runtime.peak,a['equity'])
        if a['equity'] <= runtime.peak*(1-runtime.risk.limits.drawdown) or a['free_margin'] < 0:
            runtime.risk.halted = True
            for m in runtime.meta.values(): runtime.sim.cancel(m['entry'])
        runtime.persist()
        return len(pending)
