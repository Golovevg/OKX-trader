import unittest
from portfolio_walkforward import History,run
from test_portfolio import SPEC
from test_strategies import rows

class PortfolioWalkforwardTests(unittest.TestCase):
    def setUp(self):
        self.r=rows([100+i*.2 for i in range(120)])
        self.c=[{('5m','momentum'):{'lookback':2,'atr_n':2}},{('15m','momentum'):{'lookback':2,'atr_n':2}}]
        self.cut=int(self.r[100][0])
    def go(self,r=None,**kw):
        r=self.r if r is None else r
        return run({'A':History(SPEC,r,[0]*len(r)),'B':History(SPEC,r,[0]*len(r))},self.c,train=30,test=20,warmup=10,holdout_start=self.cut,**kw)
    def test_holdout(self):
        a=self.go(min_trades=1); self.assertEqual(len(a['folds']),3); self.assertTrue(all(f['test_end_exclusive']<=self.cut for f in a['folds']))
        r=[x[:] for x in self.r]; r[100:]=[x[:1]+['bad']*8 for x in r[100:]]
        self.assertEqual(a,self.go(r,min_trades=1))
    def test_unordered_history_cannot_leak_holdout(self):
        from portfolio_walkforward_v2 import run as run_v2
        from portfolio_walkforward_v3 import run as run_v3
        # The first 100 rows form a valid contiguous grid, but include
        # 20 holdout bars; the omitted earlier bars are appended at the end.
        r=self.r[20:]+self.r[:20]
        for engine in (run,run_v2,run_v3):
            with self.subTest(engine=engine.__module__):
                with self.assertRaisesRegex(ValueError,'unordered or duplicate history'):
                    engine({'A':History(SPEC,r,[0]*len(r))},self.c,
                           train=30,test=20,warmup=10,holdout_start=self.cut,min_trades=1)
    def test_future(self):
        a=self.go(min_trades=1)['folds'][0]; r=[x[:] for x in self.r]
        for x in r[40:]: x[1:5]=[str(float(v)*2) for v in x[1:5]]
        b=self.go(r,min_trades=1)['folds'][0]; self.assertEqual(a['scores'],b['scores']); self.assertEqual(a['selected'],b['selected'])
    def test_no_candidate(self):
        self.assertTrue(all(f['out_of_sample'] is None for f in self.go(min_trades=100)['folds']))
    def test_nonoverlap(self):
        f=self.go(min_trades=1)['folds']; self.assertEqual(f[0]['test_end_exclusive'],f[1]['test_start'])
    def test_shared_account(self):
        f=self.go(min_trades=1)['folds'][0]; self.assertIsNotNone(f['selected']); r=f['out_of_sample']; self.assertAlmostEqual(r['final']-100,sum(t['net'] for t in r['trades']))
