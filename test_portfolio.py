import unittest
from decimal import Decimal as D
from dataclasses import replace
from portfolio import Series,Instrument,simulate_portfolio,consensus
from risk_engine import Limits
from strategies import Signal,signals
from test_strategies import rows

SPEC=Instrument('swap','crypto',D('.0001'),D('.0001'),D('1'),D('0'),D('0'),D('3'))
def case(prices,targets,*,spec=SPEC,dist=10,carry=None):
    r=rows(prices)
    return Series(spec,r,{'test':[Signal(int(x[0]),t,dist if t else None) for x,t in zip(r,targets)]},carry if carry is not None else [0]*len(r))
class PortfolioTests(unittest.TestCase):
    def test_next_open_and_accounting(self):
        r=simulate_portfolio({'BTC':case([100,110,120],[1]*3)},'5m')
        self.assertEqual(r['trades'][0]['entry'],D(110));self.assertEqual(r['final'],D('100.5'))
    def test_short(self):
        r=simulate_portfolio({'BTC':case([100,100,90],[-1]*3)},'5m');self.assertEqual(r['final'],D('100.5'))
    def test_group_budget(self):
        s=case([100,100,100],[1]*3)
        r=simulate_portfolio({k:s for k in 'ABC'},'5m')
        self.assertEqual(len(r['trades']),2);self.assertEqual(r['rejected']['insufficient_budget'],2)
    def test_conflict(self):
        s=case([100]*3,[1]*3);s.signals['other']=case([100]*3,[-1]*3).signals['test']
        self.assertEqual(simulate_portfolio({'A':s},'5m')['trades'],[])
    def test_cost_accounting(self):
        s=case([100,101,103],[1]*3,spec=replace(SPEC,fee=D('.001'),slippage=D('.001')),carry=[0,.001,.001]);r=simulate_portfolio({'A':s,'B':s},'5m')
        self.assertAlmostEqual(r['final']-100,sum(t['net'] for t in r['trades']));self.assertGreater(r['fees'],0);self.assertGreater(r['carry'],0)
    def test_gap_stop_no_reentry(self):
        r=simulate_portfolio({'A':case([100,100,70,100],[1]*4)},'5m');self.assertEqual(len(r['trades']),1);self.assertEqual(r['trades'][0]['reason'],'gap_stop')
    def test_large_gap_halts(self):
        r=simulate_portfolio({'A':case([100,100,1,1],[1]*4,dist=.2)},'5m');self.assertTrue(r['halted']);self.assertGreater(r['max_dd'],D('.15'))
    def test_minimum_lot(self):
        r=simulate_portfolio({'A':case([100]*3,[1]*3,spec=replace(SPEC,min_lots=D(10)))},'5m');self.assertFalse(r['trades'])
    def test_invalid_alignment(self):
        with self.assertRaises(ValueError): simulate_portfolio({'A':case([100]*3,[1]*3),'B':case([100]*4,[1]*4)},'5m')
    def test_margin_carry(self):
        for side in (-1,1):
            r=simulate_portfolio({'A':case([100]*3,[side]*3,spec=replace(SPEC,market='margin'),carry=[0,.001,.001])},'5m');self.assertLess(r['final'],100)
    def test_determinism(self):
        a=case([100,100,120],[1]*3);b=case([100,100,80],[-1]*3)
        self.assertEqual(simulate_portfolio({'A':a,'B':b},'5m'),simulate_portfolio({'B':b,'A':a},'5m'))
    def test_four_algorithms(self):
        rr=rows([100+i*.2 for i in range(250)])
        ss=Series(SPEC,rr,{k:signals(rr,k) for k in ('donchian','ema_trend','pullback','momentum')},[0]*len(rr))
        r=simulate_portfolio({'A':ss},'5m');self.assertTrue(r['trades']);self.assertAlmostEqual(r['final']-100,sum(t['net'] for t in r['trades']))
