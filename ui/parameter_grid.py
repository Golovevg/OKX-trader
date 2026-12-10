"""Bounded deterministic Cartesian candidate expansion for offline walk-forward."""
from decimal import Decimal as D
from itertools import product
from strategy_catalog import catalog

MAX_CANDIDATES=64

def expand(strategy,frames,grid):
    known={s["id"]:s for s in catalog()}
    ids=list(known) if strategy=="all" else [strategy]
    if set(grid)-set(ids):raise ValueError("Grid strategy not selected")
    out=[]
    for k in ids:
        spec={p["id"]:p for p in known[k]["parameters"]}
        axes=grid.get(k,{})
        if set(axes)-set(spec):raise ValueError("Unknown grid parameter")
        names=list(spec)
        values=[]
        for name in names:
            p=spec[name]
            if name not in axes:
                values.append([p["default"]]);continue
            axis=axes[name]
            if set(axis)!={"start","end","step"}:raise ValueError("Invalid grid axis")
            a,b,s=(D(str(axis[x])) for x in ("start","end","step"))
            if not all(x.is_finite() for x in (a,b,s)) or not 0<a<=b<=100000 or s<=0:raise ValueError("Invalid grid range")
            if p["type"]=="integer" and any(x!=x.to_integral_value() for x in (a,b,s)):raise ValueError("Integer axis required")
            n=int((b-a)//s)+1
            if n>MAX_CANDIDATES:raise ValueError("Grid axis too large")
            values.append([int(a+i*s) if p["type"]=="integer" else float(a+i*s) for i in range(n)])
        size=len(frames)
        for v in values:size*=len(v)
        if size+len(out)>MAX_CANDIDATES:raise ValueError("At most 64 candidates per job")
        for frame in frames:
            for v in product(*values):
                params=dict(zip(names,v))
                if params.get("fast",50)>=params.get("slow",200) or params.get("exit",10)>params.get("entry",20):
                    raise ValueError("Invalid parameter relationship in grid")
                out.append([{"bar":frame,"strategy":k,"params":params}])
    return out
