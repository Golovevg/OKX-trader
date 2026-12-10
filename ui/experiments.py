"""Immutable research plans; no worker or trading access."""
import hashlib
import json
from contextlib import closing
from datetime import date, datetime, timezone
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from combinations import connect
from strategy_catalog import catalog
from parameter_grid import expand

Asset = Literal["BTC","ETH","SOL","BNB","XRP","DOT","LINK"]
Frame = Literal["5m","15m","1H","4H","1Dutc"]
Risk = Literal[0.25,0.5,1,1.5,2]

class Experiment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(min_length=1,max_length=120)]
    strategy: Literal["all","donchian","ema_trend","pullback","momentum","combination"]
    combination_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    assets: Annotated[list[Asset], Field(min_length=1,max_length=7)]
    timeframes: Annotated[list[Frame], Field(min_length=1,max_length=5)]
    markets: Annotated[list[Literal["SWAP","SPOT","MARGIN"]], Field(min_length=1,max_length=3)]
    start: date = date(2024,12,9)
    end_exclusive: date = date(2026,12,9)
    validation_start: date = date(2025,9,1)
    holdout_start: date = date(2026,1,1)
    method: Literal["single","grid","walk_forward","stress"] = "walk_forward"
    parameter_grid: dict[str,dict[str,dict[str,float]]] = Field(default_factory=dict)
    joint_risk: bool = False
    capital: Annotated[float, Field(gt=0,le=1e9,allow_inf_nan=False)] = 100
    risks_pct: Annotated[list[Risk], Field(min_length=1,max_length=5)] = [0.25,0.5,1,1.5,2]
    max_leverage: Annotated[float,Field(ge=1,le=10,allow_inf_nan=False)] = 10
    max_drawdown_pct: Annotated[float,Field(gt=0,le=15,allow_inf_nan=False)] = 15

    @model_validator(mode="after")
    def check_plan(self):
        if not self.name.strip():
            raise ValueError("empty name")
        if not date(2024,12,9)<=self.start<self.validation_start<self.holdout_start<self.end_exclusive<=date(2026,12,9):
            raise ValueError("invalid research boundaries")
        for group in (self.assets,self.timeframes,self.markets,self.risks_pct):
            if len(set(group)) != len(group):
                raise ValueError("duplicate selection")
        if (self.strategy=="combination") != (self.combination_id is not None):
            raise ValueError("combination reference required only for combination")
        if self.joint_risk and ("SPOT" in self.markets and "MARGIN" in self.markets):
            raise ValueError("Joint scenario cannot double-count the same spot order book")
        if self.parameter_grid:
            if self.strategy=="combination" or self.method!="walk_forward":raise ValueError("Grid requires base-strategy walk-forward")
            expand(self.strategy,self.timeframes,self.parameter_grid)
        return self

def db():
    conn=connect()
    conn.execute("CREATE TABLE IF NOT EXISTS experiments (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
    return conn

def save_experiment(plan: Experiment):
    with closing(db()) as conn, conn:
        payload=plan.model_dump(mode="json")
        payload["strategy_versions"]={s["id"]:s["version"] for s in catalog() if plan.strategy in ("all",s["id"])}
        if plan.combination_id:
            row=conn.execute("SELECT payload FROM combinations WHERE id=?",(plan.combination_id,)).fetchone()
            if row is None:
                raise ValueError("combination not found")
            combo=json.loads(row[0])
            payload["combination_snapshot"]=combo
            payload["strategy_versions"]=combo["kernel_versions"]
            if set(plan.timeframes)!={c["timeframe"] for c in combo["components"]}:
                raise ValueError("timeframes must match combination")
            if plan.risks_pct!=[combo["risk_pct"]]:
                raise ValueError("risk must match combination")
        payload["market_semantics_version"]=2
        payload["status"]="draft"
        payload["execution_supported"]=False
        payload["result"]=None
        payload["data_verified"]=False
        payload["cost_model"]="scenario_pending"
        payload["base_variants"]=len(plan.assets)*len(plan.markets)*len(plan.risks_pct)*(1 if plan.strategy=="combination" else len(plan.timeframes)*(4 if plan.strategy=="all" else 1))
        payload["candidate_count"]=1 if plan.strategy=="combination" else len(expand(plan.strategy,plan.timeframes,plan.parameter_grid))
        encoded=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
        ident=hashlib.sha256(encoded.encode()).hexdigest()
        conn.execute("INSERT OR IGNORE INTO experiments VALUES (?,?,?)",(ident,datetime.now(timezone.utc).isoformat(),encoded))
        row=conn.execute("SELECT id,created_at,payload FROM experiments WHERE id=?",(ident,)).fetchone()
        return {"id":row[0],"created_at":row[1],**json.loads(row[2])}

def experiments():
    with closing(db()) as conn:
        rows=conn.execute("SELECT id,created_at,payload FROM experiments ORDER BY created_at DESC,id LIMIT 200").fetchall()
    return [{"id":r[0],"created_at":r[1],**json.loads(r[2])} for r in rows]
