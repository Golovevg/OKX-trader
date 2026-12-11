import unittest
from decimal import Decimal as D
from portfolio_walkforward_v2 import run, History, daily_sharpe
from test_portfolio import SPEC
from test_strategies import rows

class CompoundedTests(unittest.TestCase):
    def go(self, **kw):
        r=rows([100+i*.2 for i in range(120)])
        return run({'A':History(SPEC,r,[0]*len(r))},[{('5m','momentum'):{'lookback':2,'atr_n':2}}],train=30,test=20,warmup=10,holdout_start=int(r[100][0]),min_trades=1,**kw)
    def test_compounding(self):
        x=self.go(min_sharpe=None); cash=D(100); count=0
        for f in x['folds']:
            r=f['out_of_sample']
            if r is not None:
                count+=1; self.assertAlmostEqual(r['final'],cash+sum(t['net'] for t in r['trades'])); cash=r['final']
        self.assertGreater(count,1); self.assertEqual(x['final'],cash)
    def test_missing_sharpe(self):
        x=self.go(); self.assertEqual(x['final'],D(100)); self.assertTrue(all(f['selected'] is None for f in x['folds']))
    def test_daily_sharpe(self):
        step=300000; ends=[100,101,103,102]; curve=[(d*86400000+i*step,D(e)) for d,e in enumerate(ends) for i in range(288)]
        self.assertIsNotNone(daily_sharpe(curve,D(100)))
        self.assertIsNone(daily_sharpe(curve[:288],D(100)))
    def test_prior_peak_halts(self):
        from portfolio_v2 import simulate_portfolio
        from multiframe import build_series
        r=rows([100+i*.2 for i in range(20)])
        s=build_series(SPEC,r,[0]*len(r),{('5m','momentum'):{'lookback':2,'atr_n':2}})
        x=simulate_portfolio({'A':s},'5m',initial=D(85),prior_peak=D(100))
        self.assertTrue(x['halted']); self.assertEqual(x['max_dd'],D('.15')); self.assertFalse(x['trades'])

    def test_daily_sharpe_rejects_duplicate_and_missing_interior_bar(self):
        step=300000
        curve=[(d*86400000+i*step,D(e)) for d,e in enumerate([100,101,103]) for i in range(288)]
        self.assertIsNotNone(daily_sharpe(curve,D(100)))
        curve[288+50]=curve[288+49]
        self.assertIsNone(daily_sharpe(curve,D(100)))

