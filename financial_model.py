"""Offline linear-contract financial calculations; not exchange liquidation rules."""
from decimal import Decimal as D
from dataclasses import dataclass

def check(x, positive=False):
    if not isinstance(x,D) or not x.is_finite() or (positive and x<=0):
        raise ValueError('invalid decimal')
    return x

def funding(quantity, mark, rate):
    return -check(quantity)*check(mark,True)*check(rate)

def borrow_interest(principal, hourly_rate, hours, conversion=D(1)):
    for x in (principal,hourly_rate,hours):
        if check(x)<0: raise ValueError('negative borrowing input')
    return principal*hourly_rate*hours*check(conversion,True)

def execution_cost(quantity, price, fee_rate):
    return abs(check(quantity))*check(price,True)*check(fee_rate)

def adverse_price(side,bid,ask,slippage):
    if type(side) is not int or side not in (-1,1) or check(bid,True)>check(ask,True) or not D(0)<=check(slippage)<1:
        raise ValueError('invalid quote')
    return (ask if side==1 else bid)*(1+side*slippage)

@dataclass(frozen=True)
class Margin:
    unrealized: D
    initial: D
    maintenance: D
    equity: D
    breached: bool

def margin(quantity, entry, mark, leverage, maintenance_rate, collateral, close_fee=D(0)):
    check(quantity); check(entry,True); check(mark,True); check(collateral)
    if check(leverage)<1 or not 0<=check(maintenance_rate)<1 or not 0<=check(close_fee)<1:
        raise ValueError('invalid margin parameters')
    notional=abs(quantity)*mark
    pnl=quantity*(mark-entry)
    equity=collateral+pnl
    maintenance=notional*(maintenance_rate+close_fee)
    return Margin(pnl,notional/leverage,maintenance,equity,bool(quantity and equity<=maintenance))
