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
