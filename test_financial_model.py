import unittest
from decimal import Decimal as D
from financial_model import funding,borrow_interest,execution_cost,adverse_price,margin
class FinanceTests(unittest.TestCase):
    def test_funding(self):
        self.assertEqual(funding(D(2),D(100),D('.001')),D('-.2'))
        self.assertEqual(funding(D(-2),D(100),D('.001')),D('.2'))
    def test_borrow(self):
        self.assertEqual(borrow_interest(D(100),D('.001'),D(2)),D('.2'))
    def test_execution(self):
        self.assertEqual(adverse_price(1,D(99),D(100),D('.01')),D(101))
        self.assertEqual(execution_cost(D(-2),D(100),D('.001')),D('.2'))
    def test_margin(self):
        self.assertTrue(margin(D(1),D(100),D(81),D(5),D('.02'),D(20)).breached)
        self.assertFalse(margin(D(-1),D(100),D(81),D(5),D('.02'),D(20)).breached)
    def test_invalid(self):
        with self.assertRaises(ValueError): funding(D(1),D('NaN'),D(0))
        with self.assertRaises(ValueError): borrow_interest(D(-1),D(0),D(1))

    def test_strict_direction_type(self):
        for side in (True,False,1.0,D(1),'1',0):
            with self.subTest(side=side):
                try:
                    adverse_price(side,D(99),D(100),D('.01'))
                except ValueError:
                    pass
                except TypeError as exc:
                    self.fail("Invalid side must be rejected before arithmetic: "+str(exc))
                else:
                    self.fail("Invalid side was accepted")
        self.assertEqual(adverse_price(-1,D(99),D(100),D('.01')),D('98.01'))
