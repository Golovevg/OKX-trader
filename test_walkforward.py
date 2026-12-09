import unittest
from walkforward import run
from backtest import Config
from test_strategies import rows

class WalkForwardTests(unittest.TestCase):
    def setUp(self):
        self.r=rows([100+i*.2 for i in range(100)])
        self.c=[{'strategy':'momentum','params':{'lookback':3,'atr_n':2}},{'strategy':'donchian','params':{'entry':3,'exit':2,'atr_n':2}}]
        self.cfg=Config('swap',0,0)
    def go(self,r): return run(r,[0]*len(r),'5m',self.cfg,self.c,30,20,10,1)
    def test_nonoverlap(self):
        f=self.go(self.r)['folds']; self.assertEqual(len(f),3); self.assertEqual(f[0]['test_end_exclusive'],f[1]['test_start'])
    def test_future_invariance(self):
        a=self.go(self.r)['folds'][0]; r=self.r[:40]+rows([200+i for i in range(60)])[0:0]+self.r[40:]
        r=[list(x) for x in r]
        for x in r[40:]: x[1:5]=[str(float(v)*2) for v in x[1:5]]
        b=self.go(r)['folds'][0]; self.assertEqual(a['scores'],b['scores']); self.assertEqual(a['selected'],b['selected'])
    def test_missing(self):
        with self.assertRaises(ValueError): self.go(self.r[:50]+self.r[51:])
    def test_no_candidate(self):
        f=run(self.r,[0]*100,'5m',self.cfg,self.c,30,20,10,100)['folds']; self.assertTrue(all(x['selected'] is None and x['out_of_sample'] is None for x in f))
