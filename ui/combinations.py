"""Versioned research configurations only; no execution or order endpoints."""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator
from strategy_catalog import catalog

class Component(BaseModel):
    model_config = ConfigDict(extra="forbid")
    strategy: str
    timeframe: Literal["5m","15m","1H","4H","1Dutc"]
    weight: Annotated[float, Field(gt=0, le=100, allow_inf_nan=False)] = 1
    parameters: dict[str, int | float] = Field(default_factory=dict)

class Combination(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(min_length=1, max_length=120)]
    mode: Literal["AND","OR","weighted"]
    components: Annotated[list[Component], Field(min_length=1, max_length=32)]
    threshold: Annotated[float, Field(ge=0.5, le=1, allow_inf_nan=False)] = 0.6
    conflict: Literal["hold","flat"] = "flat"
    risk_pct: Literal[0.25,0.5,1,1.5,2] = 0.5

    @model_validator(mode="after")
    def check_components(self):
        if not self.name.strip():
            raise ValueError("empty name")
        known = {s["id"]: s for s in catalog()}
        seen = set()
        for c in self.components:
            if c.strategy not in known:
                raise ValueError("unknown strategy")
            key = (c.strategy,c.timeframe)
            if key in seen:
                raise ValueError("duplicate strategy and timeframe")
            seen.add(key)
            spec = {p["id"]:p for p in known[c.strategy]["parameters"]}
            values = {p: d["default"] for p,d in spec.items()}
            for p,v in c.parameters.items():
                if p not in spec or type(v) not in (int,float) or not 0 < v <= 100000:
                    raise ValueError("invalid strategy parameter")
                if spec[p]["type"] == "integer" and type(v) is not int:
                    raise ValueError("integer parameter required")
                values[p] = v
            if values.get("fast",50) >= values.get("slow",200) or values.get("exit",10) > values.get("entry",20):
                raise ValueError("invalid parameter relationship")
            c.parameters = values
        return self

def database_path():
    return Path(os.environ.get("OKX_UI_DB","/ui-state/combinations.sqlite"))

def connect():
    db = database_path()
    db.parent.mkdir(parents=True,exist_ok=True)
    conn = sqlite3.connect(db,timeout=5)
    conn.execute("CREATE TABLE IF NOT EXISTS combinations (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
    return conn

def save(config: Combination):
    versions = {s["id"]:s["version"] for s in catalog()}
    payload = config.model_dump(mode="json")
    payload["kernel_versions"] = {c.strategy:versions[c.strategy] for c in config.components}
    payload["status"] = "draft"
    payload["execution_supported"] = False
    encoded = json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    ident = hashlib.sha256(encoded.encode()).hexdigest()
    with closing(connect()) as conn, conn:
        conn.execute("INSERT OR IGNORE INTO combinations VALUES (?,?,?)",(ident,datetime.now(timezone.utc).isoformat(),encoded))
        row = conn.execute("SELECT id,created_at,payload FROM combinations WHERE id=?",(ident,)).fetchone()
    return {"id":row[0],"created_at":row[1],**json.loads(row[2])}

def list_saved():
    with closing(connect()) as conn:
        rows = conn.execute("SELECT id,created_at,payload FROM combinations ORDER BY created_at DESC,id LIMIT 200").fetchall()
    return [{"id":r[0],"created_at":r[1],**json.loads(r[2])} for r in rows]
