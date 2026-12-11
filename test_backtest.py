import unittest
from backtest import Config,simulate
from strategies import Signal,signals
from test_strategies import rows
class BacktestTests(unittest.TestCase):
 def run_case(self,prices,targets,market='swap',fee=0,slippage=0,carry=None,dist=10):
  r=rows(prices); s=[Signal(int(x[0]),t,dist if t else None) for x,t in zip(r,targets)]
  return simulate(r,s,'5m',Config(market,fee,slippage),carry if carry is not None else [0]*len(r))
 def test_next_open(self):
  a=self.run_case([100,110,120],[1,1,1]); self.assertEqual(a['trades'][0]['entry'],110); self.assertAlmostEqual(a['final'],100.5)
 def test_short(self):
  a=self.run_case([100,100,90],[ -1,-1,-1]); self.assertAlmostEqual(a['final'],100.5)
 def test_gap(self):
  a=self.run_case([100,100,70],[1,1,1]); self.assertEqual(a['trades'][0]['reason'],'gap_stop'); self.assertAlmostEqual(a['final'],98.5)
 def test_costs(self):
  a=self.run_case([100,100,100],[1,1,1],fee=.001,slippage=.001,carry=[0,.001,.001]); self.assertLess(a['final'],100); self.assertAlmostEqual(a['final']-100,sum(t['net'] for t in a['trades'])); self.assertGreater(a['carry'],0)
 def test_funding_short(self):
  a=self.run_case([100,100,100],[-1,-1,-1],carry=[0,.001,.001]); self.assertGreater(a['final'],100)
 def test_borrow(self):
  for d in (-1,1): self.assertLess(self.run_case([100,100,100],[d]*3,market='margin',carry=[0,.001,.001])['final'],100)
 def test_last_signal(self): self.assertEqual(self.run_case([100,100],[0,1])['trades'],[])
 def test_missing(self):
  r=rows([100,101,102]); r.pop(1)
  with self.assertRaises(ValueError): simulate(r,signals(r,'momentum'),'5m',Config('swap',0,0),[0,0])
 def test_stop_no_reentry(self):
  a=self.run_case([100,100,98,99,100],[1]*5,dist=1); self.assertEqual(len(a['trades']),1)
 def test_drawdown(self):
  a=self.run_case([100,100,1,1],[1]*4,dist=.2); self.assertTrue(a['halted']); self.assertGreater(a['max_dd'],.15)
 def test_strategy_integration(self):
  r=rows([100+i*.2 for i in range(250)])
  for name in ('donchian','ema_trend','pullback','momentum'):
   a=simulate(r,signals(r,name),'5m',Config('swap',.001,.001),[0]*len(r)); self.assertAlmostEqual(a['final']-100,sum(t['net'] for t in a['trades']),places=8)
 def test_prior_volume_cap(self):
  for market,index in [('swap',6),('margin',5)]:
   r=rows([100,100,101]);r[0][index]='0.01';r[1][index]='100'
   s=[Signal(int(x[0]),1,10) for x in r]
   result=simulate(r,s,'5m',Config(market,0,0),[0]*len(r))
   self.assertAlmostEqual(result['trades'][0]['quantity'],.01)
   self.assertTrue(result['exit_liquidity_modeled'])
 def test_zero_prior_volume_blocks_entry(self):
  r=rows([100,100]);r[0][6]='0'
  s=[Signal(int(x[0]),1,10) for x in r]
  result=simulate(r,s,'5m',Config('swap',0,0),[0]*len(r))
  self.assertEqual(result['trades'],[])
 def test_partial_exit_and_unresolved_exposure(self):
  r=rows([100,100,105,106]);r[0][6]='1';r[1][6]='0.02';r[2][6]='0'
  sig=[Signal(int(x[0]),side,10 if side else None) for x,side in zip(r,[1,0,0,0])]
  result=simulate(r,sig,'5m',Config('swap',0,0),[0]*len(r))
  self.assertEqual(result['trades'],[])
  self.assertAlmostEqual(result['exit_fills'][0]['quantity'],.02)
  self.assertAlmostEqual(result['open_quantity'],.03)
  self.assertTrue(result['unclosed_position'])
  self.assertAlmostEqual(result['final'],100+.02*5+.03*6)
 def test_entry_exit_share_one_budget(self):
  r=rows([100,100]);r[0][6]='0.02'
  sig=[Signal(int(x[0]),1,10) for x in r]
  result=simulate(r,sig,'5m',Config('swap',0,0),[0]*len(r))
  self.assertEqual(result['trades'],[])
  self.assertAlmostEqual(result['open_quantity'],.02)
 def test_volume_participation(self):
  r=rows([100,100]);r[0][6]='0.1'
  sig=[Signal(int(x[0]),1,10) for x in r]
  result=simulate(r,sig,'5m',Config('swap',0,0,volume_participation=.1),[0]*len(r))
  self.assertAlmostEqual(result['open_quantity'],.01)
  with self.assertRaises(ValueError):
   simulate(r,sig,'5m',Config('swap',0,0,volume_participation=1.1),[0]*len(r))
 def test_partial_exits_count_one_trade(self):
  r=rows([100,100,105,106]);r[0][6]='1';r[1][6]='.02';r[2][6]='1'
  sig=[Signal(int(x[0]),side,10 if side else None) for x,side in zip(r,[1,0,0,0])]
  result=simulate(r,sig,'5m',Config('swap',0,0),[0]*len(r))
  self.assertEqual(len(result['trades']),1)
  self.assertEqual(len(result['exit_fills']),2)
  self.assertAlmostEqual(result['trades'][0]['quantity'],.05)
  self.assertAlmostEqual(result['trades'][0]['net'],result['final']-100)
 def test_partial_stop_marks_adverse_residual(self):
  r=rows([100,100,100]);r[0][6]='1';r[1][6]='0'
  r[1][3]='1'
  sig=[Signal(int(x[0]),1,1) for x in r]
  result=simulate(r,sig,'5m',Config('swap',0,0,risk=.02),[0]*len(r))
  self.assertTrue(result['halted'])
  self.assertGreater(result['max_dd'],.15)
 def test_noninteger_signal_rejected(self):
  from dataclasses import replace
  r=rows([100,100,101]); valid=[Signal(int(x[0]),1,10) for x in r]
  for field,value in [('target',True),('target',1.0),('ts',0.0),('ts',False)]:
   with self.subTest(field=field,value=value):
    bad=[replace(valid[0],**{field:value}),*valid[1:]]
    with self.assertRaisesRegex(ValueError,'invalid signal'):
     simulate(r,bad,'5m',Config('swap',0,0),[0]*len(r))
if __name__=='__main__': unittest.main()
