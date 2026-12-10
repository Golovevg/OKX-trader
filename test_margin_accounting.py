import unittest
from decimal import Decimal as D
from margin_accounting import open_position,reservation_check

class MarginAccountingTests(unittest.TestCase):
    def open(self,side=1):
        return open_position(side,D(2),D(100),D(2),D(".001"))
    def test_long_debt(self):
        p=self.open();self.assertEqual(p.quote_debt,D(100));self.assertEqual(p.base_debt,D(0))
        self.assertEqual(p.collateral,D("100.2"))
    def test_short_debt(self):
        p=self.open(-1);self.assertEqual(p.base_debt,D(2));self.assertEqual(p.quote_assets,D(300))
    def test_long_profit(self):
        p=self.open().accrue(D(0),D(".01"))
        r=p.settle(D(110),D(".001"))
        self.assertEqual(r["quote_repayment"],D(101));self.assertEqual(r["pnl"],D("18.58"))
        self.assertTrue(r["fully_repayable"])
    def test_short_profit(self):
        p=self.open(-1).accrue(D(".01"),D(0))
        r=p.settle(D(90),D(".001"))
        self.assertEqual(r["base_repayment"],D("2.02"));self.assertEqual(r["pnl"],D("17.8182"))
    def test_interest_principal(self):
        p=self.open(-1).accrue(D(".01"),D(0)).accrue(D(".01"),D(0))
        self.assertEqual(p.base_interest,D(".04"))
    def test_insolvency(self):
        r=self.open(-1).settle(D(200),D(0))
        self.assertFalse(r["fully_repayable"]);self.assertEqual(r["shortfall"],D(100))
    def test_maintenance(self):
        r=self.open().mark(D(51),D(0),D(".05"))
        self.assertTrue(r["maintenance_breach"]);self.assertEqual(r["equity"],D(2))
    def test_reserve(self):
        p=self.open();self.assertTrue(reservation_check(p,D("100.2"))["sufficient"])
        self.assertEqual(reservation_check(p,D(100))["shortfall"],D(".2"))
    def test_input_validation(self):
        for rate in (D("NaN"),D("-1"),D(1)):
            with self.assertRaises(ValueError):open_position(1,D(1),D(100),D(2),rate)
        with self.assertRaises(ValueError):self.open().accrue(D("-.1"),D(0))
    def test_flat_price_round_trip(self):
        for side in (-1,1):
            self.assertEqual(self.open(side).settle(D(100),D(".001"))["pnl"],D("-.4"))
