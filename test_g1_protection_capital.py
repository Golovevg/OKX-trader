import unittest
from dataclasses import replace
from decimal import Decimal as D
from okx_protection import audit_inventory

class ContinuousCapitalTests(unittest.TestCase):
    def setUp(self):
        from test_g1_capital_audit import G1Tests
        G1Tests.setUp(self)
    def test_peak_without_entry_signal(self):
        self.g.observe_account(replace(self.s,equity=D(120),peak=D(120)),0)
        self.assertEqual(self.g.observe_account(self.s,0).reason,"drawdown")
        self.assertTrue(self.c.status()["halted"])
    def test_disconnect_halts(self):
        self.g.observe_account(replace(self.s,connected=False),0)
        self.assertTrue(self.c.status()["halted"])

class ProtectionInventoryTests(unittest.TestCase):
    def setUp(self):
        from test_okx_ws_protection import ProtectionTests
        ProtectionTests.setUp(self)
    def test_missing_inventory(self):
        self.assertFalse(audit_inventory(None,[],snapshot_complete=True)["coverage_observed"])
    def test_unattributed_algo(self):
        self.assertFalse(audit_inventory([self.p],[self.r,{**self.r,"algoId":"2","instId":"ETH-USDT-SWAP"}],snapshot_complete=True)["coverage_observed"])
    def test_exact_inventory(self):
        self.assertTrue(audit_inventory([self.p],[self.r],snapshot_complete=True)["coverage_observed"])
