"""Conservative conversion of current OKX metadata into offline market contracts."""
from decimal import Decimal as D
from market_adapters import Market,Instrument
from okx_data import epoch_ms

def parse(row,market,leverage,now):
    kind="SPOT" if market in (Market.SPOT,Market.MARGIN) else market.value
    if row["instType"]!=kind or row["state"]!="live":raise ValueError("Instrument unavailable")
    if kind=="SPOT":
        if row.get("quoteCcy")!="USDT":raise ValueError("Only USDT quotes supported")
        multiplier=D(1);expiry=None
        if market==Market.MARGIN and row.get("lever","") in ("","0"):raise ValueError("Margin availability unconfirmed")
    else:
        if row.get("ctType")!="linear" or row.get("settleCcy")!="USDT" or row.get("ctValCcy")!=row["instId"].split("-")[0]:
            raise ValueError("Unsupported contract units")
        multiplier=D(row["ctVal"])*D(row.get("ctMult") or "1")
        expiry=epoch_ms(row["expTime"]) if market==Market.FUTURES else None
    x=Instrument(market,row["instId"],D(row["lotSz"]),D(row["minSz"]),D(row["tickSz"]),multiplier,leverage,expiry)
    x.validate(now)
    return x

def discover(client,market):
    kind="SPOT" if market in (Market.SPOT,Market.MARGIN) else market.value
    return client.request("/api/v5/public/instruments",{"instType":kind})
