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
