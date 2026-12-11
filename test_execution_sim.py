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

    def test_book_conserves_each_level_and_limit(self):
        s=ExecutionSimulator(D('.001'))
        s.submit(Order('a','BTC',1,D(2),0,D(100)))
        s.submit(Order('b','BTC',1,D(3),0))
        s.submit(Order('c','BTC',-1,D(2),0))
        bids=[(D(99),D(1)),(D(98),D(1))]
        asks=[(D(100),D(1)),(D(101),D(2))]
        fills=s.tick_book('BTC',1,bids,asks)
        self.assertEqual([(f.order_id,f.quantity,f.price,f.fee) for f in fills],
                         [('a',D(1),D(100),D('.1')),('b',D(2),D(101),D('.202')),('c',D(2),D('98.5'),D('.197'))])
        self.assertEqual(s.orders['a'].status,'partial')
        self.assertEqual(s.orders['b'].status,'partial')
        self.assertEqual(asks,[(D(100),D(1)),(D(101),D(2))])

    def test_invalid_book_does_not_consume_timestamp(self):
        s=ExecutionSimulator()
        s.submit(Order('a','BTC',1,D(1),0))
        for bids,asks in (([],[(D(100),D(1))]), ([(D(100),D(1))],[(D(100),D(1))]),
                          ([(D(99),D(1))],[(D(100),D(1)),(D(100),D(1))]),
                          ([(D(99),D(1))],[(D(100),D(0))])):
            with self.assertRaises(ValueError):s.tick_book('BTC',1,bids,asks)
            self.assertEqual(s.last,{})
            self.assertEqual(s.fills,[])
        self.assertEqual(len(s.tick_book('BTC',1,[(D(99),D(1))],[(D(100),D(1))])),1)
