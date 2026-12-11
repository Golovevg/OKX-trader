"""Align realized swap funding events to an independently reconciled calendar.
No inference of missing events, no rounding to candle boundaries.
"""
from decimal import Decimal as D
from okx_data import BARS, validate, epoch_ms


def align_funding(rows, records, expected_times, instrument, bar='5m'):
    if not rows or not instrument.endswith('-SWAP'):
        raise ValueError('missing rows or invalid instrument')
    step = BARS[bar]
    grid = [epoch_ms(r[0]) for r in rows]
    start, end = grid[0], grid[-1]+step
    if not validate(rows,bar,start,end)['complete']:
        raise ValueError('incomplete candle grid')
    expected = list(expected_times)
    if any(type(t) is not int or not start <= t < end or t % step for t in expected):
        raise ValueError('invalid or off-grid expected event')
    if len(set(expected)) != len(expected):
        raise ValueError('duplicate calendar event')
    found = {}
    for r in records:
        t = epoch_ms(r['fundingTime'])
        if r['instId'] != instrument or not start <= t < end or t % step or t in found:
            raise ValueError('invalid, off-grid or duplicate funding event')
        rate = D(str(r['realizedRate']))
        if not rate.is_finite():
            raise ValueError('nonfinite funding rate')
        found[t] = rate
    if set(found) != set(expected):
        raise ValueError('funding calendar mismatch')
    return [found.get(t,D(0)) for t in grid]
