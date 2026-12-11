"""Long-only allocation of synchronized daily strategy returns, not trade execution."""
from math import sqrt,isfinite,fsum
from statistics import mean

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def matvec(c,w):return [dot(row,w) for row in c]
def linear_vertex(cost,cap):
    """Minimizer of a linear objective on the capped simplex."""
    w=[0.0]*len(cost); remaining=1.0
    for i in sorted(range(len(cost)),key=cost.__getitem__):
        w[i]=min(cap,remaining);remaining-=w[i]
        if remaining<=0:break
    return w

def project(v,cap):
    # The sum of clipped weights is piecewise linear in the threshold.
    n=len(v)
    if n*cap<=1:return [1/n]*n
    offset=max(v);v=[x-offset for x in v]
    events=sorted([(x-cap,1) for x in v]+[(x,-1) for x in v])
    value=n*cap;active=0;last=events[0][0]
    for pos,change in events:
        nxt=value-active*(pos-last)
        if active and nxt<=1<=value:
            threshold=last+(value-1)/active
            w=[min(cap,max(0,x-threshold)) for x in v]
            if abs(fsum(w)-1)>1e-8:raise ValueError("Infeasible weights")
            return w
        value=nxt;active+=change;last=pos
    raise ValueError("Infeasible weights")

def _cholesky_solve(a,b):
    n=len(b);l=[[0.0]*n for _ in b]
    for i in range(n):
        for j in range(i+1):
            v=a[i][j]-sum(l[i][k]*l[j][k] for k in range(j))
            if i==j:
                if v<=0:return None
                l[i][j]=sqrt(v)
            else:l[i][j]=v/l[j][j]
    y=[]
    for i in range(n):y.append((b[i]-dot(l[i][:i],y))/l[i][i])
    x=[0.0]*n
    for i in reversed(range(n)):x[i]=(y[i]-sum(l[j][i]*x[j] for j in range(i+1,n)))/l[i][i]
    return x

def _face_direction(c,w,g,cap,i,j):
    # Quadratic search direction on a feasible face, releasing the most violated pair.
    free=[k for k in range(len(w)) if 0<w[k]<cap or k in (i,j)]
    while len(free)>1:
        anchor=free[-1];ix=free[:-1]
        a=[[c[k][h]-c[k][anchor]-c[anchor][h]+c[anchor][anchor] for h in ix] for k in ix]
        z=_cholesky_solve(a,[g[anchor]-g[k] for k in ix])
        if z is None:break
        d=[0.0]*len(w)
        for k,v in zip(ix,z):d[k]=v
        d[anchor]=-sum(z)
        bad=[k for k in free if (w[k]==0 and d[k]<0) or (w[k]==cap and d[k]>0)]
        if not bad and dot(g,d)<0:return d
        if not bad:break
        free=[k for k in free if k not in bad]
    d=[0.0]*len(w);d[i]=1;d[j]=-1
    return d

def solve(cov,mu,cap,method):
    """Feasible exact line search with a global first-order residual.

    For positive mean, Sharpe superlevel sets are convex. Its tangent
    condition is the first-order condition for a convex norm-minus-linear
    objective. The linear gap is scaled by portfolio variance.
    """
    n=len(mu);sharpe=method=="maximum_sharpe"
    scale=max(cov[i][i] for i in range(n))
    c=[[v/scale for v in row] for row in cov]
    w=[1/n]*n
    if sharpe:
        mean_scale=max(abs(v) for v in mu)
        if mean_scale==0:raise ValueError("No positive mean return")
        mu=[v/mean_scale for v in mu]
        best=linear_vertex([-v for v in mu],cap)
        if dot(mu,best)<=0:raise ValueError("No feasible positive mean return")
        if dot(mu,w)<=0:w=best
    if cap==1/n:return w,True
    for _ in range(20000):
        cw=matvec(c,w);v=dot(w,cw)
        if not isfinite(v) or v<=0:raise ValueError("Nonfinite portfolio variance")
        m=dot(mu,w) if sharpe else 1.0
        g=[a-v/m*b for a,b in zip(cw,mu)] if sharpe else cw
        vertex=linear_vertex(g,cap)
        gap=dot(g,[a-b for a,b in zip(w,vertex)])
        if gap<=1e-8*v:return w,True
        i=min((i for i in range(n) if w[i]<cap),key=g.__getitem__)
        j=max((j for j in range(n) if w[j]>0),key=g.__getitem__)
        if i==j or g[i]>=g[j]:break
        d=_face_direction(c,w,g,cap,i,j)
        limits=[((cap-w[k])/x if x>0 else -w[k]/x,k,cap if x>0 else 0.) for k,x in enumerate(d) if x]
        bound,k,edge=min(limits)
        a=dot(cw,d);curvature=dot(d,matvec(c,d))
        if bound<=0 or curvature<=0:break
        if sharpe:
            b=dot(mu,d)
            denominator=m*curvature-b*a
            step=min(bound,(b*v-m*a)/denominator) if denominator>0 else bound
        else:step=min(bound,-a/curvature)
        if step<=0 or not isfinite(step):break
        w=[min(cap,max(0.,x+step*y)) for x,y in zip(w,d)]
        if step==bound:w[k]=edge
    return w,False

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
        w,converged=solve(cov,mu,cap,method)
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
