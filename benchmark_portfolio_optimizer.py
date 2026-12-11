"""Deterministic optimizer benchmark; no network or optional dependencies."""
import json
from time import perf_counter
from portfolio_optimizer import optimize

def main():
    for n in (3,4,8,16):
        data={str(i):[.002+.01*(1+i/n)*(-1 if (j&(i+1)).bit_count()%2 else 1)
                      for j in range(32)] for i in range(n)}
        for method in ("equal","risk_parity","minimum_variance","maximum_sharpe"):
            start=perf_counter()
            result=optimize(data,method,1,.2)
            elapsed=perf_counter()-start
            print(json.dumps(dict(components=n,method=method,elapsed_seconds=elapsed,
                                  converged=result["converged"])),flush=True)
            if not result["converged"]:raise RuntimeError("Optimizer did not converge")

if __name__=="__main__":main()
