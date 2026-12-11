"""Versioned configuration drafts. No engine access or trading authorization."""
import json
from contextlib import closing
from decimal import Decimal
from datetime import datetime,timezone
from typing import Literal,Annotated
from pydantic import BaseModel,ConfigDict,Field,model_validator
from combinations import connect

Market=Literal["SPOT","MARGIN","SWAP","FUTURES"]
Percent=Annotated[Decimal,Field(ge=0,le=100,allow_inf_nan=False,max_digits=9,decimal_places=4)]
class MarketDraft(BaseModel):
    model_config=ConfigDict(extra="forbid")
    enabled:Annotated[bool,Field(strict=True)]=False
    weight_pct:Percent|None=None
    leverage:Annotated[Decimal,Field(ge=1,le=10,allow_inf_nan=False)]|None=None

class Draft(BaseModel):
    model_config=ConfigDict(extra="forbid")
    revision:Annotated[int,Field(ge=0,strict=True)]
    mode:Literal["paper","demo","live"]|None=None
    capital:Annotated[Decimal,Field(gt=0,le=1000000000,allow_inf_nan=False)]|None=None
    reserve_pct:Percent|None=None
    risk_pct:Annotated[Decimal,Field(gt=0,le=2,allow_inf_nan=False)]|None=None
    drawdown_pct:Annotated[Decimal,Field(gt=0,le=15,allow_inf_nan=False)]|None=None
    markets:dict[Market,MarketDraft]
    @model_validator(mode="after")
    def check(self):
        if set(self.markets)!={"SPOT","MARGIN","SWAP","FUTURES"}:raise ValueError("All four markets required")
        for name,m in self.markets.items():
            if not m.enabled and m.weight_pct not in (None,Decimal(0)):raise ValueError("Disabled market cannot have positive weight")
            if name=="SPOT" and m.leverage not in (None,Decimal(1)):raise ValueError("Cash spot leverage must be one")
        total=sum((m.weight_pct or Decimal(0) for m in self.markets.values()),Decimal(0))+(self.reserve_pct or Decimal(0))
        if total>100:raise ValueError("Allocation exceeds 100 percent")
        return self

def db():
    c=connect()
    c.execute("CREATE TABLE IF NOT EXISTS trading_drafts (revision INTEGER PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
    return c

def result(d,created_at=None):
    complete=all(x is not None for x in (d.mode,d.capital,d.reserve_pct,d.risk_pct,d.drawdown_pct))
    complete=complete and all(m.weight_pct is not None and (not m.enabled or (m.weight_pct>0 and m.leverage is not None)) for m in d.markets.values())
    complete=complete and any(m.enabled for m in d.markets.values()) and sum((m.weight_pct or Decimal(0) for m in d.markets.values()),Decimal(0))+(d.reserve_pct or Decimal(0))==100
    return {"draft":d.model_dump(mode="json"),"created_at":created_at,"allocation_complete":complete,"approved":False,"trading_enabled":False}

def load():
    with closing(db()) as c:
        row=c.execute("SELECT revision,payload,created_at FROM trading_drafts ORDER BY revision DESC LIMIT 1").fetchone()
    if row:
        draft=Draft.model_validate_json(row[1])
        if draft.revision!=row[0]:raise ValueError("Stored draft revision mismatch")
        return result(draft,row[2])
    return result(Draft(revision=0,markets={m:MarketDraft() for m in ("SPOT","MARGIN","SWAP","FUTURES")}))

def save(d):
    with closing(db()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        current=c.execute("SELECT COALESCE(MAX(revision),0) FROM trading_drafts").fetchone()[0]
        if current!=d.revision:raise ValueError("Draft changed; reload before saving")
        d=d.model_copy(update={"revision":current+1})
        created=datetime.now(timezone.utc).isoformat()
        c.execute("INSERT INTO trading_drafts VALUES (?,?,?)",(d.revision,created,d.model_dump_json()))
    return result(d,created)
