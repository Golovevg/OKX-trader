"""Offline directional voting on aligned closed-bar targets."""
from decimal import Decimal as D
from math import isfinite
from strategies import Signal

def combine(sequences, weights, mode, threshold, conflict):
    if mode not in ("AND","OR","weighted") or conflict not in ("flat","hold"):
        raise ValueError("invalid combination rule")
    w=[D(str(x)) for x in weights]; q=D(str(threshold))
    if not sequences or len(w)!=len(sequences) or any(not x.is_finite() or x<=0 for x in w) or not q.is_finite() or not D(".5")<=q<=1:
        raise ValueError("invalid voting weights")
    if len({len(s) for s in sequences})!=1: raise ValueError("unaligned signals")
    out=[]; previous=0; distance=None
    for ss in zip(*sequences):
        if len({s.ts for s in ss})!=1 or any(s.target not in (-1,0,1) or (s.target and (s.stop_distance is None or not isfinite(s.stop_distance) or s.stop_distance<=0)) for s in ss):
            raise ValueError("invalid component signals")
        dirs={s.target for s in ss if s.target}
        mixed=len(dirs)>1
        target=0
        if mode=="AND":
            if len(dirs)==1 and all(s.target for s in ss):target=next(iter(dirs))
        elif mode=="OR":
            if len(dirs)==1:target=next(iter(dirs))
        else:
            score=sum(x*s.target for x,s in zip(w,ss))/sum(w)
            if abs(score)>=q:target=1 if score>0 else -1
        if target:
            distance=max(s.stop_distance for s in ss if s.target==target)
        elif mixed and conflict=="hold" and previous:
            target=previous
            # Retain prior stop distance; never open a new direction on conflict.
        else:distance=None
        previous=target
        out.append(Signal(ss[0].ts,target,distance))
    return out
