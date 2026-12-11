import unittest
from decimal import Decimal as D
from funding_alignment import align_funding
from portfolio_v3 import simulate_portfolio
from test_portfolio import case

class FundingTests(unittest.TestCase):
    def setUp(self):
        self.s = case([100]*4,[1]*4)
        self.ts = [int(r[0]) for r in self.s.rows]
    def rec(self,i,rate='.01'):
        return {'instId':'BTC-USDT-SWAP','fundingTime':self.ts[i],'realizedRate':rate}
    def align(self,records,expected):
        return align_funding(self.s.rows,records,expected,'BTC-USDT-SWAP')
    def test_alignment(self):
        self.assertEqual(self.align([self.rec(2)],[self.ts[2]]),[0,0,D('.01'),0])
    def test_missing(self):
        with self.assertRaises(ValueError): self.align([], [self.ts[2]])
    def test_extra(self):
        with self.assertRaises(ValueError): self.align([self.rec(2)], [])
    def test_duplicate(self):
        with self.assertRaises(ValueError): self.align([self.rec(2)]*2,[self.ts[2]])
    def test_fractional_funding_time(self):
        r=self.rec(2);r['fundingTime']+=0.5
        with self.assertRaises(ValueError):self.align([r],[self.ts[2]])
    def test_off_grid(self):
        r=self.rec(2);r['fundingTime']+=1
        with self.assertRaises(ValueError): self.align([r],[self.ts[2]])
    def test_entry_not_charged(self):
        s=case([100]*4,[1]*4,carry=[0,D('.01'),0,0]);r=simulate_portfolio({'A':s},'5m');self.assertEqual(r['carry'],0)
    def test_exit_charged(self):
        s=case([100]*4,[1,0,0,0],carry=[0,0,D('.01'),0]);r=simulate_portfolio({'A':s},'5m');self.assertEqual(r['carry'],D('.05'));self.assertEqual(r['final'],D('99.95'))
    def test_short_credit(self):
        s=case([100]*4,[-1]*4,carry=[0,0,D('.01'),0]);r=simulate_portfolio({'A':s},'5m');self.assertEqual(r['carry'],D('-.05'));self.assertEqual(r['final'],D('100.05'))
