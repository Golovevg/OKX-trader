"""Offline market contracts. No network, order submission or borrowing."""
from dataclasses import dataclass
from decimal import Decimal as D
from enum import Enum
import re

class Market(str,Enum):
    SPOT="SPOT"
    MARGIN="MARGIN"
    SWAP="SWAP"
    FUTURES="FUTURES"

@dataclass(frozen=True)
class Instrument:
    market:Market
    symbol:str
    lot_step:D
    min_lots:D
    tick_size:D
    base_per_lot:D
    leverage:D
    expires_ms:int|None=None

    def validate(self,now):
        if not isinstance(self.market,Market):raise ValueError("Unknown market")
        nums=(self.lot_step,self.min_lots,self.tick_size,self.base_per_lot,self.leverage)
        if any(not isinstance(x,D) or not x.is_finite() or x<=0 for x in nums):raise ValueError("Invalid metadata")
        pattern={Market.SPOT:r"[A-Z0-9]+-USDT",Market.MARGIN:r"[A-Z0-9]+-USDT",Market.SWAP:r"[A-Z0-9]+-USDT-SWAP",Market.FUTURES:r"[A-Z0-9]+-USDT-[0-9]{6}"}[self.market]
        if not re.fullmatch(pattern,self.symbol):raise ValueError("Unsupported symbol")
        if self.market in (Market.SPOT,Market.MARGIN) and self.base_per_lot!=1:raise ValueError("Cash quantities must be base units")
        if not 1<=self.leverage<=10 or self.market==Market.SPOT and self.leverage!=1:raise ValueError("Invalid leverage")
        if self.market==Market.FUTURES:
            if type(self.expires_ms) is not int or now>=self.expires_ms:raise ValueError("Expired or unknown expiry")
        elif self.expires_ms is not None:raise ValueError("Unexpected expiry")

@dataclass(frozen=True)
class Intent:
    id:str
    instrument:Instrument
    side:int
    price:D
    stop:D
    fee:D
    slippage:D
    quote_ms:int

class SpotAdapter:
    market=Market.SPOT
    def validate(self,i):
        if i.side!=1:raise ValueError("Cash spot cannot open short")
class MarginAdapter:
    market=Market.MARGIN
    def validate(self,i):
        if i.side not in (-1,1):raise ValueError("Invalid direction")
class SwapAdapter(MarginAdapter):
    market=Market.SWAP
class FuturesAdapter(MarginAdapter):
    market=Market.FUTURES
ADAPTERS={a.market:a for a in (SpotAdapter(),MarginAdapter(),SwapAdapter(),FuturesAdapter())}
