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
