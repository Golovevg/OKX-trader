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

    def test_v3_partial_exit_preserves_residual_equity(self):
        from portfolio_v3 import simulate_portfolio
        s=case([100,100,105,106],[1,0,0,0])
        for row,volume in zip(s.rows,['1','.02','0','1']): row[6]=volume
        r=simulate_portfolio({'BTC':s},'5m')
        self.assertFalse(r['trades'])
        self.assertEqual(r['exit_fills'][0]['quantity'],D('.02'))
        self.assertEqual(r['unclosed_positions'],{'BTC':D('.03')})
        self.assertEqual(r['final'],D('100.28'))
    def test_v3_zero_volume_and_lot_rounding(self):
        from portfolio_v3 import simulate_portfolio
        s=case([100,100,105],[1,1,1])
        s.rows[0][6]='0';s.rows[1][6]='.00159'
        r=simulate_portfolio({'BTC':s},'5m',volume_participation=D('.1'))
        self.assertEqual(r['unclosed_positions'],{'BTC':D('.0001')})
        self.assertFalse(r['trades'])
        self.assertEqual(r['rejected']['insufficient_liquidity'],1)
    def test_v3_partial_margin_exit_accounting(self):
        from portfolio_v3 import simulate_portfolio
        for side in (-1,1):
            s=case([100,100,101,102],[side,0,0,0],spec=replace(SPEC,market='margin',fee=D('.001')),carry=[0,D('.001'),D('.001'),D('.001')])
            s.rows[0][5]='1';s.rows[1][5]='.01';s.rows[2][5]='1'
            r=simulate_portfolio({'BTC':s},'5m')
            self.assertFalse(r['unclosed_positions'])
            self.assertEqual(len(r['trades']),1)
            self.assertGreaterEqual(len(r['exit_fills']),2)
            self.assertAlmostEqual(r['trades'][0]['net'],sum(t['net'] for t in r['exit_fills']),places=20)
            self.assertAlmostEqual(r['final']-100,sum(t['net'] for t in r['trades']),places=20)
    def test_v3_noninteger_signal_rejected(self):
        from portfolio_v3 import simulate_portfolio
        for field,value in [('target',True),('target',1.0),('ts',0.0),('ts',False)]:
            with self.subTest(field=field,value=value):
                s=case([100,100,101],[1,1,1])
                s.signals['test'][0]=replace(s.signals['test'][0],**{field:value})
                with self.assertRaisesRegex(ValueError,'invalid signal'):
                    simulate_portfolio({'BTC':s},'5m')

    def test_v3_volume_participation_upper_bound(self):
        from portfolio_v3 import simulate_portfolio
        s=case([100,100,101],[1,1,1])
        for bad in (D('1.0001'),D(2),D(0),D(-1)):
            with self.subTest(participation=bad),self.assertRaisesRegex(ValueError,'invalid volume participation'):
                simulate_portfolio({'BTC':s},'5m',volume_participation=bad)
        self.assertIn('final',simulate_portfolio({'BTC':s},'5m',volume_participation=D(1)))
