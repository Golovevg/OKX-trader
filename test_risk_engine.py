import unittest
from dataclasses import replace
from decimal import Decimal as D
from risk_engine import *
class RiskTests(unittest.TestCase):
 def setUp(self):
  self.e=RiskEngine(); self.s=Snapshot(D(100),D(100),D(100),1000,True,True,True)
  self.r=Request('a','BTC','crypto',1,D(100),D(95),D('.01'),D('.01'),D(1),D(3),D('.001'),D('.001'),1000)
 def reserve(self,s=None,r=None): return self.e.reserve(s or self.s,r or self.r,1000)
 def test_sizing(self):
  d=self.reserve(); self.assertTrue(d.accepted); self.assertEqual(d.lots,D('.09')); self.assertLessEqual(self.e.pending['a'].risk,D('.5'))
 def test_short(self): self.assertTrue(self.reserve(r=replace(self.r,side=-1,stop=D(105))).accepted)
 def test_drawdown_latched(self):
  self.assertEqual(self.reserve(replace(self.s,equity=D(85))).reason,'drawdown'); self.assertEqual(self.reserve().reason,'halted')
 def test_stale(self): self.assertEqual(self.reserve(r=replace(self.r,quote_ms=-20000)).reason,'stale')
 def test_future(self): self.assertEqual(self.reserve(r=replace(self.r,quote_ms=1001)).reason,'stale')
 def test_unsafe(self):
  for field in ('connected','reconciled','stops_confirmed'): self.assertFalse(self.reserve(replace(self.s,**{field:False})).accepted)
 def test_leverage(self): self.assertFalse(self.reserve(r=replace(self.r,leverage=D(11))).accepted)
 def test_minimum(self): self.assertFalse(self.reserve(r=replace(self.r,min_lots=D(1))).accepted)
 def test_margin(self): self.assertFalse(self.reserve(replace(self.s,free_margin=D(0))).accepted)
 def test_duplicate(self):
  self.reserve(); self.assertFalse(self.reserve().accepted); self.e.resolve('a',exchange_confirmed=True); self.assertFalse(self.reserve().accepted)
 def test_pending_group(self):
  for i in range(2): self.assertTrue(self.reserve(r=replace(self.r,id=str(i),instrument=str(i))).accepted)
  self.assertFalse(self.reserve(r=replace(self.r,id='z',instrument='z')).accepted)
 def test_total(self):
  for i in range(4): self.assertTrue(self.reserve(r=replace(self.r,id=str(i),instrument=str(i),group=str(i))).accepted)
  self.assertFalse(self.reserve(r=replace(self.r,id='z',instrument='z',group='z',min_lots=D('.05'))).accepted)
 def test_nan(self): self.assertFalse(self.reserve(r=replace(self.r,price=D('NaN'))).accepted)
 def test_resolution(self):
  self.reserve(); self.assertRaises(ValueError,self.e.resolve,'a',exchange_confirmed=False); self.assertIn('a',self.e.pending)
 def test_overlap(self):
  self.reserve(); self.assertEqual(self.reserve(replace(self.s,exposures=(self.e.pending['a'],)),replace(self.r,id='b')).reason,'reservation_reconciliation_required')
 def test_no_add(self):
  self.reserve(); self.assertEqual(self.reserve(r=replace(self.r,id='b')).reason,'instrument_already_exposed')

 def test_safety_flags_require_real_booleans(self):
  for field in ('connected','reconciled','stops_confirmed'):
   for value in ('false',1,'true'):
    self.assertEqual(self.reserve(replace(self.s,**{field:value})).reason,'unsafe_state')
  self.assertFalse(self.e.pending)
 def test_timestamps_and_side_require_integers(self):
  self.assertEqual(self.reserve(replace(self.s,timestamp_ms=1000.0)).reason,'stale')
  self.assertEqual(self.reserve(r=replace(self.r,quote_ms='1000')).reason,'stale')
  self.assertEqual(self.reserve(r=replace(self.r,side=True)).reason,'invalid_order')
  with self.assertRaises(ValueError): RiskEngine(replace(Limits(),max_age_ms=True))

 def test_identity_types_fail_closed(self):
  for field in ('id','instrument','group'):
   for value in (1,True,['BTC'],None,''):
    with self.subTest(field=field,value=value):
     self.assertEqual(self.reserve(r=replace(self.r,**{field:value})).reason,'duplicate_or_invalid_id')
  exposure=Exposure('e','ETH','crypto',D('.1'),D(10),D(5))
  for field in ('id','instrument','group'):
   for value in (1,True,['ETH'],None,''):
    with self.subTest(field=field,value=value):
     self.assertEqual(self.reserve(replace(self.s,exposures=(replace(exposure,**{field:value}),))).reason,'invalid_exposure')
  self.assertEqual(self.reserve(replace(self.s,exposures=({},))).reason,'invalid_exposure')
  self.assertFalse(self.e.pending)
  self.assertFalse(self.e.seen)

 def test_pending_margin_conservation_and_release(self):
  # Exact reference: price 100, leverage 1, no fees/slippage,
  # stop distance 1, risk budget .5, lot step .1.
  # Each .5-lot reservation consumes 50 cash; only 10 remains.
  s=replace(self.s,free_margin=D(60))
  a=replace(self.r,price=D(100),stop=D(99),leverage=D(1),
            fee=D(0),slippage=D(0),lot_step=D('.1'),min_lots=D('.1'))
  b=replace(a,id='b',instrument='ETH',group='other')
  self.assertEqual(self.reserve(s,a),Decision(True,'reserved',D('.5')))
  self.assertEqual(self.e.pending['a'].margin,D(50))
  self.assertEqual(self.reserve(s,b),Decision(True,'reserved',D('.1')))
  self.assertEqual(sum(e.margin for e in self.e.pending.values()),D(60))
  c=replace(b,id='c',instrument='SOL')
  self.assertEqual(self.reserve(s,c).reason,'insufficient_budget')
  self.assertNotIn('c',self.e.pending)
  self.e.resolve('a',exchange_confirmed=True)
  self.assertEqual(self.reserve(s,c),Decision(True,'reserved',D('.5')))
  self.assertEqual(sum(e.margin for e in self.e.pending.values()),D(60))

 def test_wrong_side_stop_rejected_before_sizing(self):
  for side,stop in ((1,D(105)),(-1,D(95)),(1,D(100)),(-1,D(100))):
   with self.subTest(side=side,stop=stop):
    engine=RiskEngine()
    result=engine.reserve(self.s,replace(self.r,side=side,stop=stop),1000)
    self.assertFalse(result.accepted)
    self.assertEqual(result.reason,'invalid_order')
    self.assertFalse(engine.pending)
    self.assertFalse(engine.seen)
