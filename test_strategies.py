import unittest
from strategies import signals

def rows(prices):
    return [[str(i*300000),str(p),str(p+.1),str(p-.1),str(p),'1','1','1','1'] for i,p in enumerate(prices)]

class Tests(unittest.TestCase):
    def run_s(self,r,s): return signals(r,s,fast=3,slow=8,entry=4,exit=2,lookback=4,atr_n=3)
    def test_trends(self):
        for s in ('donchian','ema_trend','momentum'):
            for direction in (1,-1):
                a=self.run_s(rows([100+direction*i for i in range(20)]),s)
                self.assertEqual(a[-1].target,direction); self.assertGreater(a[-1].stop_distance,0)
    def test_prefix(self):
        r=rows([100+i%7 for i in range(50)])
        for s in ('donchian','ema_trend','momentum','pullback'):
            full=self.run_s(r,s)
            for n in range(1,len(r)): self.assertEqual(full[:n],self.run_s(r[:n],s))
    def test_flat(self):
        for s in ('donchian','ema_trend','momentum','pullback'):
            self.assertTrue(all(x.target==0 for x in self.run_s(rows([100]*30),s)))
    def test_pullback(self):
        for d in (1,-1):
            a=self.run_s(rows([100+d*i for i in range(20)]+[100+d*16,100+d*20]),'pullback')
            self.assertEqual(a[-1].target,d)
    def test_bad(self):
        r=rows([100,101]);r[1][8]='0'
        with self.assertRaises(ValueError): self.run_s(r,'momentum')
    def test_duplicate(self):
        r=rows([100,101]);r[1][0]=r[0][0]
        with self.assertRaises(ValueError): self.run_s(r,'momentum')
    def test_warmup(self):
        for s in ('donchian','ema_trend','momentum','pullback'):
            self.assertTrue(all(x.target==0 for x in self.run_s(rows([100,101]),s)))
if __name__=='__main__': unittest.main()
