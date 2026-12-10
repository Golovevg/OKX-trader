"""Immutable research portfolio allocations. No orders or return forecasts."""
import hashlib
import json
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from combinations import connect
from strategy_catalog import catalog

class Allocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["strategy","combination"]
    reference: Annotated[str, Field(min_length=1,max_length=64)]
    weight: Annotated[Decimal, Field(gt=0,le=100,allow_inf_nan=False)] = Decimal("1")

class Portfolio(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str,Field(min_length=1,max_length=120)]
    capital: Annotated[Decimal,Field(gt=0,le=1000000000,allow_inf_nan=False)] = Decimal("100")
    reserve_pct: Annotated[Decimal,Field(ge=0,le=50,allow_inf_nan=False)] = Decimal("20")
    method: Literal["manual","equal"] = "manual"
    allocations: Annotated[list[Allocation],Field(min_length=1,max_length=32)]
    max_leverage: Annotated[Decimal,Field(ge=1,le=10,allow_inf_nan=False)] = Decimal("10")
    max_drawdown_pct: Annotated[Decimal,Field(gt=0,le=15,allow_inf_nan=False)] = Decimal("15")

    @model_validator(mode="after")
    def check_plan(self):
        if not self.name.strip():
            raise ValueError("empty name")
        keys=[(a.kind,a.reference) for a in self.allocations]
        if len(set(keys))!=len(keys):
            raise ValueError("duplicate allocation")
        return self

def db():
    conn=connect()
    conn.execute("CREATE TABLE IF NOT EXISTS ui_portfolios (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
    return conn

def save_portfolio(plan: Portfolio):
    known={s["id"]:s for s in catalog()}
    with closing(db()) as conn, conn:
        payload=plan.model_dump(mode="json")
        reserve=plan.capital*plan.reserve_pct/100
        available=plan.capital-reserve
        weights=[a.weight if plan.method=="manual" else Decimal(1) for a in plan.allocations]
        total=sum(weights)
        assigned=Decimal(0)
        details=[]
        for i,(a,w) in enumerate(zip(plan.allocations,weights)):
            if a.kind=="strategy":
                if a.reference not in known:
                    raise ValueError("unknown strategy")
                snapshot=known[a.reference]
            else:
                row=conn.execute("SELECT payload FROM combinations WHERE id=?",(a.reference,)).fetchone()
                if row is None:
                    raise ValueError("unknown combination")
                snapshot=json.loads(row[0])
            amount=available*w/total if i<len(weights)-1 else available-assigned
            assigned+=amount
            details.append({"kind":a.kind,"reference":a.reference,"snapshot":snapshot,
                            "capital":str(amount),"weight_fraction":str(w/total)})
        payload.update(reserve=str(reserve),available=str(available),details=details,
                       status="draft",execution_supported=False,
                       portfolio_risk_verified=False,metrics=None)
        encoded=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
        ident=hashlib.sha256(encoded.encode()).hexdigest()
        conn.execute("INSERT OR IGNORE INTO ui_portfolios VALUES (?,?,?)",(ident,datetime.now(timezone.utc).isoformat(),encoded))
        row=conn.execute("SELECT id,created_at,payload FROM ui_portfolios WHERE id=?",(ident,)).fetchone()
        return {"id":row[0],"created_at":row[1],**json.loads(row[2])}

def portfolios():
    with closing(db()) as conn:
        rows=conn.execute("SELECT id,created_at,payload FROM ui_portfolios ORDER BY created_at DESC,id LIMIT 200").fetchall()
    return [{"id":r[0],"created_at":r[1],**json.loads(r[2])} for r in rows]
