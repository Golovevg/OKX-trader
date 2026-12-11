import unittest
from decimal import Decimal as D
from execution_sim import Order, Fill, ExecutionSimulator
from position_ledger import Ledger
from recovery import encode, decode

class LedgerTests(unittest.TestCase):
    def setUp(self): self.l=Ledger(D(1000))
    def fill(self,id,side,q,p,t):
        self.l.apply(Order(id,'BTC',side,D(q),0),Fill(id,D(q),D(p),D(1),t))
    def test_long_partial(self):
        self.fill('a',1,2,100,1); self.fill('b',-1,1,120,2)
        a=self.l.account({'BTC':D(110)},{'BTC':D(2)})
        self.assertEqual(a,dict(equity=D(1028),realized=D(20),fees=D(2),unrealized=D(10),margin=D(55),free_margin=D(973)))
    def test_short(self):
        self.fill('a',-1,2,100,1); self.fill('b',1,2,80,2)
        self.assertEqual(self.l.account({}, {})['equity'],D(1038))
    def test_average(self):
        o=Order('a','BTC',1,D(2),0)
        self.l.apply(o,Fill('a',D(1),D(100),D(1),1))
        self.l.apply(o,Fill('a',D(1),D(120),D(1),2))
        self.assertEqual(self.l.positions['BTC'].entry,D(110))
    def test_duplicate(self):
        self.fill('a',1,1,100,1)
        with self.assertRaises(ValueError): self.fill('a',1,1,100,1)
    def test_reversal(self):
        self.fill('a',1,1,100,1)
        with self.assertRaises(ValueError): self.fill('b',-1,2,100,2)
        self.assertEqual(self.l.positions['BTC'].quantity,D(1))
    def test_bracket(self):
        self.fill('a',-1,1,100,1)
        self.assertEqual(self.l.exit_trigger('BTC',D(109),D(110),D(110),D(80)),'stop')
        self.assertEqual(self.l.exit_trigger('BTC',D(79),D(80),D(110),D(80)),'target')
    def test_invalid_order_identity_does_not_mutate_account(self):
        from dataclasses import replace
        order=Order('a','BTC',1,D(2),0)
        fill=Fill('a',D(1),D(100),D(1),1)
        for changes in ({'side':True},{'side':D(1)},{'submitted_ms':False},
                        {'submitted_ms':-1},{'submitted_ms':0.5},{'instrument':''},{'id':''}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):self.l.apply(replace(order,**changes),fill)
                self.assertEqual(self.l.positions,{})
                self.assertEqual(self.l.fees,D(0))
                self.assertFalse(self.l.seen)
                self.assertFalse(self.l.filled_by_order)
        for bad in (True,1.5,[]):
            with self.subTest(timestamp=bad):
                with self.assertRaises(ValueError):self.l.apply(order,replace(fill,timestamp_ms=bad))
        self.l.apply(order,fill)
        self.assertEqual(self.l.positions['BTC'].quantity,D(1))
    def test_replay(self):
        s=ExecutionSimulator(); s.submit(Order('a','BTC',1,D(2),0)); s.tick('BTC',1,D(99),D(100),D(1))
        self.assertEqual(Ledger.replay(D(1000),s).positions,Ledger.replay(D(1000),decode(encode(s))).positions)

    def test_overfill_rejected_atomically_after_partial_execution(self):
        from copy import deepcopy
        order=Order('a','BTC',1,D(2),0)
        self.l.apply(order,Fill('a',D('1.5'),D(100),D(1),1))
        before=deepcopy(vars(self.l))
        with self.assertRaisesRegex(ValueError,'Order overfill'):
            self.l.apply(order,Fill('a',D(1),D(101),D(1),2))
        self.assertEqual(vars(self.l),before)
        self.l.apply(order,Fill('a',D('.5'),D(101),D(1),2))
        self.assertEqual(self.l.positions['BTC'].quantity,D(2))
        self.assertEqual(self.l.filled_by_order['a'],D(2))
        self.assertEqual(self.l.fees,D(2))

    def test_duplicate_partial_fill_with_remaining_capacity(self):
        from copy import deepcopy
        order=Order('a','BTC',1,D(4),0)
        fill=Fill('a',D(1),D(100),D(1),1)
        self.l.apply(order,fill)
        before=deepcopy(vars(self.l))
        with self.assertRaisesRegex(ValueError,'invalid or duplicate fill'):
            self.l.apply(order,fill)
        self.assertEqual(vars(self.l),before)
        self.l.apply(order,Fill('a',D(1),D(100),D(1),2))
        self.assertEqual(self.l.positions['BTC'].quantity,D(2))
