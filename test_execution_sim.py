import unittest
from decimal import Decimal as D
from execution_sim import Order, ExecutionSimulator

class ExecutionTests(unittest.TestCase):
    def setUp(self): self.s=ExecutionSimulator(latency_ms=10)
    def order(self,id='a',side=1,limit=None): return Order(id,'BTC',side,D(2),100,limit)
    def tick(self,t,qty=1): return self.s.tick('BTC',t,D(99),D(100),D(qty))
    def test_partial(self):
        self.s.submit(self.order());self.assertEqual(self.tick(110)[0].quantity,D(1));self.assertEqual(self.s.orders['a'].status,'partial');self.tick(120);self.assertEqual(self.s.orders['a'].status,'filled')
    def test_latency(self):
        self.s.submit(self.order());self.assertEqual(self.tick(100),[]);self.assertEqual(self.tick(109),[]);self.assertEqual(len(self.tick(110)),1)
    def test_limit(self):
        self.s.submit(self.order(limit=D(99)));self.assertEqual(self.tick(110),[])
    def test_short(self):
        self.s.submit(self.order(side=-1));self.assertEqual(self.tick(110)[0].price,D(99))
    def test_shared_volume(self):
        self.s.submit(self.order('b'));self.s.submit(self.order('a'));self.assertEqual([x.order_id for x in self.tick(110)],['a'])
    def test_cancel(self):
        self.s.submit(self.order());self.tick(110);self.s.cancel('a');self.assertEqual(self.tick(120),[]);self.assertEqual(self.s.orders['a'].filled,D(1))
    def test_halt(self):
        self.s.submit(self.order());self.s.halt();self.assertEqual(self.tick(110),[])
        with self.assertRaises(RuntimeError): self.s.submit(self.order('b'))
    def test_duplicate_and_stale(self):
        self.s.submit(self.order())
        with self.assertRaises(ValueError): self.s.submit(self.order())
        self.tick(110)
        with self.assertRaises(ValueError): self.tick(110)
        with self.assertRaises(ValueError): self.s.submit(self.order('b'))

    def test_book_weighted_partial_and_limit(self):
        self.s.submit(Order('a','BTC',1,D(4),100,D(101)))
        f=self.s.tick_book('BTC',110,[(D(99),D(10))],[(D(100),D(1)),(D(101),D(1)),(D(102),D(9))])
        self.assertEqual(len(f),1)
        self.assertEqual(f[0].quantity,D(2))
        self.assertEqual(f[0].price,D('100.5'))
        self.assertEqual(self.s.orders['a'].status,'partial')
        self.assertEqual(f[0].fee,D(2)*D('100.5')*self.s.fee)
        from recovery import decode,encode
        self.assertEqual(decode(encode(self.s)).fills,self.s.fills)
    def test_book_side_budgets_and_shared_depth(self):
        for ident,side in [('a',1),('b',1),('c',-1)]:
            self.s.submit(Order(ident,'BTC',side,D(2),100))
        f=self.s.tick_book('BTC',110,[(D(99),D(2))],[(D(100),D(1)),(D(101),D(2))])
        self.assertEqual([(x.order_id,x.quantity) for x in f],[('a',D(2)),('b',D(1)),('c',D(2))])
    def test_invalid_depth_does_not_consume_timestamp(self):
        for asks in ([(D(101),D(1)),(D(100),D(1))],[(D(100),D(0))],[(D(98),D(1))]):
            with self.assertRaises(ValueError):
                self.s.tick_book('BTC',110,[(D(99),D(1))],asks)
        self.assertNotIn('BTC',self.s.last)

    def test_locked_book_and_boolean_direction_rejected(self):
        with self.assertRaises(ValueError):
            self.s.submit(self.order(side=True))
        with self.assertRaises(ValueError):
            self.s.tick_book('BTC',110,[(D(100),D(1))],[(D(100),D(1))])
        self.assertNotIn('BTC',self.s.last)
        self.assertFalse(self.s.orders)

    def test_active_index_preserves_history_and_recovery(self):
        from recovery import encode,decode
        self.s.submit(self.order('a'))
        self.s.submit(self.order('b'))
        self.tick(110,2)
        self.assertEqual(self.s.active,{'b'})
        self.assertEqual(len(self.s.orders),2)
        self.s.cancel('b')
        self.assertFalse(self.s.active)
        self.s.submit(Order('c','BTC',1,D(2),110))
        self.assertEqual(self.s.active,{'c'})
        restored=decode(encode(self.s))
        self.assertFalse(restored.active)
        self.assertTrue(restored.halted)
        self.assertEqual(len(restored.orders),3)
        self.assertEqual(restored.fills,self.s.fills)

    def test_book_budget_is_not_reused_after_partial_fill(self):
        self.s.submit(Order('a','BTC',1,D(3),100))
        self.s.submit(Order('b','BTC',1,D(3),100))
        first=self.s.tick_book('BTC',110,[(D(99),D(8))],[(D(100),D(2)),(D(101),D(2))])
        self.assertEqual([(f.order_id,f.quantity) for f in first],[('a',D(3)),('b',D(1))])
        # Aggregate execution prices can be repeating decimals. Bound the
        # reconstruction error by one ULP of the expected total, not a
        # currency-scale tolerance. Quantities and budget remain exact.
        from decimal import localcontext
        with localcontext() as ctx:
            expected=D(402)
            ulp=D(1).scaleb(expected.adjusted()-ctx.prec+1)
            self.assertEqual(first[0].price,D(301)/D(3))
            self.assertEqual(first[1].price,D(101))
            self.assertLessEqual(abs(sum(f.quantity*f.price for f in first)-expected),ulp)
            self.assertLessEqual(abs(sum(f.fee for f in first)-expected*self.s.fee),ulp*self.s.fee)
        from recovery import encode,decode
        self.assertEqual(decode(encode(self.s)).fills,self.s.fills)
        self.assertEqual(self.s.active,{'b'})
        second=self.s.tick_book('BTC',120,[(D(99),D(8))],[(D(103),D(1))])
        self.assertEqual([(f.order_id,f.quantity,f.price) for f in second],[('b',D(1),D(103))])
        self.assertEqual(self.s.orders['b'].filled,D(2))
        self.assertEqual(self.s.orders['b'].status,'partial')
