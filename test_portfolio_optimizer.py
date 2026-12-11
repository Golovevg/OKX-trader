import unittest
from portfolio_optimizer import optimize, project
class OptimizerTests(unittest.TestCase):
    def setUp(self):
        self.r={"A":[.002+(.01 if i%2 else -.01) for i in range(40)],"B":[.001+(.02 if i%4<2 else -.02) for i in range(40)]}
    def test_methods(self):
        for method in ("equal","risk_parity","minimum_variance","maximum_sharpe"):
            r=optimize(self.r,method,.8,.2)
            self.assertAlmostEqual(sum(r["weights"]),1)
            self.assertAlmostEqual(sum(r["capital_weights"]),.8)
            self.assertTrue(all(0<=w<=.80000001 for w in r["weights"]))
            self.assertAlmostEqual(r["correlation"][0][1],0)
    def test_minimum_variance(self):
        r=optimize(self.r,"minimum_variance")
        self.assertAlmostEqual(r["weights"][0],.8,places=3)
    def test_risk_parity(self):
        r=optimize(self.r,"risk_parity")
        self.assertAlmostEqual(r["weights"][0],2/3,places=3)
    def test_invalid(self):
        with self.assertRaises(ValueError):optimize(self.r,"equal",.4)

    def test_nonfinite_intermediate_and_compounded_result_rejected(self):
        for scale in (1e200,1e20):
            returns={"A":[scale*(1+i%2) for i in range(40)],
                     "B":[scale*(1+i%3) for i in range(40)]}
            with self.subTest(scale=scale):
                with self.assertRaisesRegex(ValueError,"Nonfinite portfolio"):
                    optimize(returns,"equal",1,0)

    def test_independent_two_asset_reference(self):
        from math import prod,sqrt
        from statistics import mean,stdev
        a=self.r["A"];b=self.r["B"]
        # Direct daily series reference: no production projection/covariance helpers.
        def reference(w):
            daily=[w*x+(1-w)*y for x,y in zip(a,b)]
            return mean(daily)/stdev(daily),stdev(daily)**2
        for cap in (.6,.8,1.):
            for method in ("equal","risk_parity","minimum_variance","maximum_sharpe"):
                with self.subTest(cap=cap,method=method):
                    r=optimize(self.r,method,cap,.2)
                    w=r["weights"][0]
                    self.assertAlmostEqual(sum(r["weights"]),1,places=7)
                    self.assertTrue(all(0<=x<=cap+1e-8 for x in r["weights"]))
                    daily=[.8*(w*x+(1-w)*y) for x,y in zip(a,b)]
                    self.assertAlmostEqual(r["return_pct"],100*(prod(1+x for x in daily)-1),places=7)
                    self.assertAlmostEqual(r["annualized_volatility"],stdev(daily)*sqrt(365),places=7)
                    self.assertAlmostEqual(r["sharpe"],mean(daily)/stdev(daily)*sqrt(365),places=7)
                    grid=[1-cap+(2*cap-1)*i/2000 for i in range(2001)]
                    if method=="equal": self.assertAlmostEqual(w,.5,places=7)
                    elif method=="risk_parity": self.assertAlmostEqual(w,min(cap,2/3),places=3)
                    elif method=="minimum_variance": self.assertLessEqual(reference(w)[1],min(reference(x)[1] for x in grid)+1e-9)
                    else: self.assertGreaterEqual(reference(w)[0],max(reference(x)[0] for x in grid)-1e-5)

    def test_multicomponent_orthogonal_reference(self):
        from math import prod,sqrt
        from statistics import mean,stdev
        # Walsh signs: exactly zero pairwise sample covariance on 32 days.
        for n in (3,4,8,16):
            scales=[.01*(1+i/n) for i in range(n)]
            data={str(i):[.002+scales[i]*(-1 if (j&(i+1)).bit_count()%2 else 1)
                           for j in range(32)] for i in range(n)}
            for method in ("equal","risk_parity","minimum_variance","maximum_sharpe"):
                with self.subTest(n=n,method=method):
                    r=optimize(data,method,1,.2)
                    if method in ("minimum_variance","maximum_sharpe"): self.assertTrue(r["converged"])
                    powers={"equal":0,"risk_parity":-1,"minimum_variance":-2,"maximum_sharpe":-2}
                    target=[s**powers[method] for s in scales]
                    target=[v/sum(target) for v in target]
                    self.assertAlmostEqual(sum(r["weights"]),1,places=7)
                    for actual,expected in zip(r["weights"],target):
                        self.assertAlmostEqual(actual,expected,delta=0.002)
                    daily=[.8*sum(w*x for w,x in zip(r["weights"],row)) for row in zip(*data.values())]
                    self.assertAlmostEqual(r["return_pct"],100*(prod(1+x for x in daily)-1),places=7)
                    self.assertAlmostEqual(r["annualized_volatility"],stdev(daily)*sqrt(365),places=7)

    def test_singular_and_negative_correlation_reference(self):
        from math import isfinite
        a=[.002+(.01 if i%2 else -.01) for i in range(32)]
        b=[.002-(.01 if i%2 else -.01) for i in range(32)]
        for data in ({"A":a,"B":a[:],"C":b},{"A":a,"B":a[:],"C":a[:]}):
            for method in ("equal","risk_parity","minimum_variance","maximum_sharpe"):
                with self.subTest(negative=data["A"]!=data["C"],method=method):
                    # cap = 1/n forces a unique feasible allocation irrespective of covariance.
                    r=optimize(data,method,1/3,.2)
                    for w in r["weights"]: self.assertAlmostEqual(w,1/3,places=7)
                    self.assertTrue(isfinite(r["return_pct"]))
                    self.assertTrue(isfinite(r["annualized_volatility"]))
                    self.assertAlmostEqual(r["correlation"][0][1],1)
                    self.assertAlmostEqual(r["correlation"][0][2],1 if data["A"]==data["C"] else -1)
                    self.assertEqual(r,optimize(data,method,1/3,.2))

    def test_correlated_three_asset_grid_reference(self):
        from statistics import mean,stdev
        a=self.r["A"];b=self.r["B"]
        c=[.0015+.6*(x-.002)+.4*(y-.001)+(.008 if i%8<4 else -.008)
           for i,(x,y) in enumerate(zip(a,b))]
        data={"A":a,"B":b,"C":c}
        cap=.6
        # Independently enumerate the capped simplex at 1% resolution.
        grid=[(i/100,j/100,(100-i-j)/100)
              for i in range(61) for j in range(61) if 0<=100-i-j<=60]
        def score(w):
            daily=[sum(x*y for x,y in zip(w,row)) for row in zip(*data.values())]
            sd=stdev(daily)
            return sd**2,mean(daily)/sd
        benchmark=[score(w) for w in grid]
        for method in ("minimum_variance","maximum_sharpe"):
            with self.subTest(method=method):
                r=optimize(data,method,cap,0)
                w=r["weights"]
                self.assertAlmostEqual(sum(w),1,places=7)
                self.assertTrue(all(0<=x<=cap+1e-8 for x in w))
                self.assertTrue(r["converged"])
                variance,sharpe=score(w)
                if method=="minimum_variance":
                    self.assertLessEqual(variance,min(x[0] for x in benchmark)+1e-9)
                else:
                    self.assertGreaterEqual(sharpe,max(x[1] for x in benchmark)-1e-5)

    def test_projection_against_bisection_reference(self):
        import random
        rng=random.Random(23)
        for n in range(2,17):
            for _ in range(20):
                cap=rng.uniform(1/n,1)
                v=[rng.uniform(-100,100) for _ in range(n)]
                lo=min(v)-cap;hi=max(v)
                for _ in range(80):
                    mid=(lo+hi)/2
                    if sum(min(cap,max(0,x-mid)) for x in v)>1:lo=mid
                    else:hi=mid
                expected=[min(cap,max(0,x-(lo+hi)/2)) for x in v]
                w=project(v,cap)
                self.assertAlmostEqual(sum(w),1,places=8)
                for a,b in zip(w,expected):self.assertAlmostEqual(a,b,places=8)

    def test_no_feasible_positive_mean(self):
        data={"A":[.01+(.02 if i%2 else -.02) for i in range(40)],
              "B":[-.04+(.02 if i%4<2 else -.02) for i in range(40)]}
        with self.assertRaisesRegex(ValueError,"No feasible positive mean return"):
            optimize(data,"maximum_sharpe",.6)
        r=optimize(data,"maximum_sharpe",.95)
        self.assertTrue(r["converged"])
        self.assertGreater(r["sharpe"],0)

    def test_negative_correlation_free_allocation(self):
        a=[.002+(.01 if i%2 else -.01) for i in range(32)]
        b=[.002-(.01 if i%2 else -.01) for i in range(32)]
        data={"A":a,"B":a[:],"C":b}
        for method in ("minimum_variance","maximum_sharpe"):
            r=optimize(data,method,.8)
            self.assertTrue(r["converged"])
            for x,y in zip(r["weights"],(.25,.25,.5)):
                self.assertAlmostEqual(x,y,delta=1e-5)
