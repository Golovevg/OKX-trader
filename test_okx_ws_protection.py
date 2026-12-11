import unittest
from decimal import Decimal as D
from okx_ws_protocol import Session
from okx_credentials import Credentials
from okx_protection import Position,audit
from market_adapters import Market

class EmptyLedger:
    def entries(self):return []

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.t=0
        self.s=Session("wspap.okx.com",EmptyLedger(),lambda:self.t)
    def connect(self):
        self.s.login(Credentials("k","s","p"),1)
        self.s.receive({"event":"login","code":"0"})
        for arg in self.s.subscriptions()["args"]:self.s.receive({"event":"subscribe","arg":arg})
    def test_not_reconciled(self):
        self.connect()
        self.assertEqual(self.s.status()["state"],"observing_unreconciled")
        self.assertFalse(self.s.status()["trading_enabled"])
    def test_timeout(self):
        self.connect();self.t=21
        self.assertEqual(self.s.heartbeat(),"ping")
        self.t=32;self.s.heartbeat()
        self.assertEqual(self.s.state,"fault")
    def test_unknown_order(self):
        self.connect()
        with self.assertRaises(ValueError):self.s.receive({"arg":{"channel":"orders"},"data":[{"clOrdId":"unknown"}]})
        self.assertEqual(self.s.state,"fault")
    def test_storage_fault_invalidates_stream_evidence(self):
        import sqlite3
        class BrokenLedger:
            def entries(self):return [{"client_id":"known","id":"a"}]
            def observe(self,ident,row):raise sqlite3.OperationalError("disk unavailable")
        self.s.ledger=BrokenLedger()
        self.connect()
        cursor=self.s.cursor()
        with self.assertRaises(sqlite3.OperationalError):
            self.s.receive({"arg":{"channel":"orders"},"data":[{"clOrdId":"known"}]})
        self.assertEqual(self.s.status()["state"],"fault")
        self.assertFalse(self.s.status()["trading_enabled"])
        with self.assertRaises(ValueError):self.s.evidence_since(cursor)
    def test_bad_login(self):
        self.s.login(Credentials("k","s","p"),1)
        with self.assertRaises(ValueError):self.s.receive({"event":"login","code":"1"})
        self.assertEqual(self.s.state,"fault")

class ProtectionTests(unittest.TestCase):
    def setUp(self):
        self.p=Position("BTC-USDT-SWAP",Market.SWAP,D(2),D(100),D(90))
        self.r=dict(instId=self.p.instrument,algoId="1",state="live",ordType="conditional",side="sell",posSide="net",tdMode="isolated",reduceOnly=True,slTriggerPxType="mark",slTriggerPx="90",slOrdPx="-1",sz="2")
    def test_exact(self):
        self.assertTrue(audit(self.p,[self.r],snapshot_complete=True)["coverage_observed"])
    def test_malformed_protection_inventory_not_verified(self):
        from dataclasses import replace
        from okx_protection import audit_inventory
        for positions,orders in (({},{}),("",[]),([],{}),([self.p],[None])):
            with self.subTest(positions=positions,orders=orders):
                self.assertFalse(audit_inventory(positions,orders,snapshot_complete=True)["coverage_observed"])
        for position,order in ((replace(self.p,quantity=D(1)),{**self.r,"sz":True}),
                               (self.p,{**self.r,"algoId":1}),
                               (replace(self.p,instrument=""),{**self.r,"instId":""}),
                               (replace(self.p,market="SWAP"),self.r)):
            with self.subTest(position=position,order=order):
                self.assertFalse(audit(position,[order],snapshot_complete=True)["coverage_observed"])
        self.assertTrue(audit_inventory([],[],snapshot_complete=True)["coverage_observed"])
        self.assertTrue(audit_inventory([self.p],[self.r],snapshot_complete=True)["coverage_observed"])
    def test_partial(self):
        self.r["sz"]="1"
        self.assertFalse(audit(self.p,[self.r],snapshot_complete=True)["coverage_observed"])
    def test_incomplete(self):
        self.assertFalse(audit(self.p,[self.r])["coverage_observed"])
    def test_spot_unverified(self):
        p=Position("BTC-USDT",Market.SPOT,D(2),D(100),D(90))
        self.assertFalse(audit(p,[],snapshot_complete=True)["coverage_observed"])

    def test_crossed_and_equal_stop_is_not_protection(self):
        from dataclasses import replace
        for qty,stop,side,marks in ((D(2),D(90),'sell',(D(89),D(90))),
                                   (D(-2),D(110),'buy',(D(110),D(111)))):
            order={**self.r,'side':side,'slTriggerPx':str(stop)}
            for mark in marks:
                with self.subTest(qty=qty,mark=mark):
                    result=audit(replace(self.p,quantity=qty,stop=stop,mark=mark),[order],snapshot_complete=True)
                    self.assertFalse(result['coverage_observed'])
                    self.assertEqual(result['reason'],'stop_already_crossed')
                    self.assertFalse(result['trading_enabled'])
            mark=D(100)
            self.assertTrue(audit(replace(self.p,quantity=qty,stop=stop,mark=mark),[order],snapshot_complete=True)['coverage_observed'])

    def test_multiple_matching_stops_rejected_even_if_individually_valid(self):
        second={**self.r,'algoId':'2'}
        self.assertTrue(audit(self.p,[second],snapshot_complete=True)['coverage_observed'])
        for orders in ([self.r,second],[second,self.r]):
            result=audit(self.p,orders,snapshot_complete=True)
            self.assertFalse(result['coverage_observed'])
            self.assertEqual(result['reason'],'missing_or_multiple_stops')
            self.assertFalse(result['trading_enabled'])
