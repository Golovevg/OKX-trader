"""Long-only allocation of synchronized daily strategy returns, not trade execution."""
from math import sqrt,isfinite
from statistics import mean
from itertools import combinations

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def matvec(c,w):return [dot(row,w) for row in c]
def project(v,cap):
    lo=min(v)-cap;hi=max(v)
    for _ in range(80):
        m=(lo+hi)/2
        if sum(min(cap,max(0,x-m)) for x in v)>1:lo=m
        else:hi=m
    w=[min(cap,max(0,x-(lo+hi)/2)) for x in v]
    if abs(sum(w)-1)>1e-8:raise ValueError("Infeasible weights")
    return w

def optimize(returns,method,cap=1.,reserve=.2):
    names=list(returns);n=len(names)
    if not 2<=n<=16 or not 1/n<=cap<=1 or not 0<=reserve<=.5:raise ValueError("Invalid allocation constraints")
    if method not in ("equal","risk_parity","minimum_variance","maximum_sharpe"):raise ValueError("Unknown method")
    xs=[list(map(float,returns[k])) for k in names];t=len(xs[0])
    if t<30 or any(len(x)!=t or any(not isfinite(y) or y<=-1 for y in x) for x in xs):raise ValueError("Need at least 30 aligned finite daily returns")
    mu=[mean(x) for x in xs]
    c=[[sum((a-mu[i])*(b-mu[j]) for a,b in zip(xs[i],xs[j]))/(t-1) for j in range(n)] for i in range(n)]
    if any(not isfinite(v) for v in mu) or any(not isfinite(v) for row in c for v in row):raise ValueError("Nonfinite portfolio moments")
    if any(c[i][i]<=1e-16 for i in range(n)):raise ValueError("Zero variance series")
    corr=[[c[i][j]/sqrt(c[i][i]*c[j][j]) for j in range(n)] for i in range(n)]
    # Small diagonal regularization stabilizes singular covariance.
    ridge=max(c[i][i] for i in range(n))*1e-6
    cov=[[c[i][j]+(ridge if i==j else 0) for j in range(n)] for i in range(n)]
    w=[1/n]*n;converged=True
    if method=="risk_parity":
        # Cyclic coordinate descent of x'C x/2 - sum(log x)/n.
        # Cap is enforced by projection afterwards; report residual, not exact parity.
        x=[1/sqrt(n*cov[i][i]) for i in range(n)]
        converged=False
        for _ in range(4000):
            old=x[:]
            for i in range(n):
                b=sum(cov[i][j]*x[j] for j in range(n) if j!=i)
                x[i]=2/n/(sqrt(b*b+4*cov[i][i]/n)+b)
            if max(abs(a-b)/max(1,abs(b)) for a,b in zip(x,old))<1e-9:converged=True;break
        w=project([a/sum(x) for a in x],cap)
    elif method in ("minimum_variance","maximum_sharpe"):
        if method=="maximum_sharpe" and max(mu)<=0:raise ValueError("No positive mean return")
        def obj(z):
            v=max(dot(z,matvec(cov,z)),1e-30)
            return v if method=="minimum_variance" else -dot(mu,z)/sqrt(v)
        best=None;converged=False
        starts=[w]+[project([float(i==j) for i in range(n)],cap) for j in range(n)] if method=="maximum_sharpe" else [w]
        for z in starts:
            val=obj(z);done=False
            for _ in range(1500):
                cw=matvec(cov,z);v=max(dot(z,cw),1e-30);m=dot(mu,z)
                g=[2*a for a in cw] if method=="minimum_variance" else [-mu[i]/sqrt(v)+m*cw[i]/v**1.5 for i in range(n)]
                scale=max(abs(a) for a in g)
                if scale==0:done=True;break
                step=1/scale
                for _ in range(35):
                    q=project([a-step*b for a,b in zip(z,g)],cap);nv=obj(q)
                    if nv<=val+1e-15:break
                    step*=.5
                if nv>val+1e-15:break
                if max(abs(a-b) for a,b in zip(z,q))<1e-8:done=True;break
                z,val=q,nv
            if best is None or val<best[0]:best=(val,z,done)
        _,w,converged=best
    daily=[(1-reserve)*dot(w,r) for r in zip(*xs)]
    equity=peak=1.;dd=0.
    for r in daily:
        equity*=1+r;peak=max(peak,equity);dd=max(dd,1-equity/peak)
    daily_mean=mean(daily)
    vol=sqrt(sum((r-daily_mean)**2 for r in daily)/(t-1))
    cw=matvec(c,w);var=dot(w,cw)
    rc=[w[i]*cw[i]/var for i in range(n)] if var>0 else None
    if not all(isfinite(v) for v in (*w,equity,dd,vol,var)) or (rc is not None and not all(isfinite(v) for v in rc)) or not isfinite((equity-1)*100) or (vol and not isfinite(daily_mean/vol*sqrt(365))):raise ValueError("Nonfinite portfolio result")
    return dict(method=method,names=names,weights=w,capital_weights=[(1-reserve)*a for a in w],reserve=reserve,correlation=corr,risk_contributions=rc,converged=converged,days=t,annualized_volatility=vol*sqrt(365),sharpe=daily_mean/vol*sqrt(365) if vol else None,return_pct=(equity-1)*100,max_drawdown=dd,mode="in_sample_daily_rebalanced_scenario",portfolio_risk_verified=False)
