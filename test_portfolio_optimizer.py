import unittest
from portfolio_optimizer import optimize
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
