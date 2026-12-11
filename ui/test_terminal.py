import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from terminal import snapshot

def envelope(state):
    raw=json.dumps(state,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    return {"state":state,"sha256":hashlib.sha256(raw).hexdigest()}

class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def write(self,name,data):
        (self.root/name).write_text(json.dumps(data))
    def report(self,t=1000000):
        self.write("report.json",{"mode":"offline_paper","timestamp":t,"halted":False,"error":None,"account":{"equity":"100"},"positions":{"BTC-USDT-SWAP":"0.001"},"audit":[["id","accepted"]]})
    def test_missing(self):
        s=snapshot(self.root,1000000)
        self.assertEqual(s["state"],"unknown")
        self.assertIsNone(s["positions"])
        self.assertFalse(s["order_commands"])
    def test_fresh(self):
        self.report()
        s=snapshot(self.root,1001000)
        self.assertEqual(s["state"],"fresh")
        self.assertEqual(s["account"]["equity"],"100")
        self.assertIsNone(s["paused"])
    def test_stale(self):
        self.report()
        self.assertEqual(snapshot(self.root,1121000)["state"],"stale")
    def test_invalid(self):
        self.report(2000000)
        self.assertEqual(snapshot(self.root,1000000)["state"],"invalid")
    def test_verified_fills(self):
        sim=envelope({"version":1,"orders":[{"id":"id","instrument":"BTC-USDT-SWAP","side":1}],"fills":[{"order_id":"id","quantity":"1","price":"100","fee":"0.1","timestamp_ms":99}]})
        self.write("state.json",envelope({"version":1,"sim":json.dumps(sim)}))
        s=snapshot(self.root,1000000)
        self.assertEqual(s["checkpoint_state"],"checksum_ok")
        self.assertEqual(s["fills"][0]["price"],"100")
    def test_corrupt_checkpoint(self):
        self.write("state.json",{"state":{"version":1},"sha256":"bad"})
        self.assertEqual(snapshot(self.root,1000000)["checkpoint_state"],"invalid")

    def test_coherent_report_does_not_mix_checkpoint(self):
        self.report()
        report=json.loads((self.root/"report.json").read_text())
        report.update(snapshot_version=1,peak="100",fills=[])
        report["snapshot_sha256"]=hashlib.sha256(json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        self.write("report.json",report)
        sim=envelope({"version":1,"orders":[{"id":"id","instrument":"BTC-USDT-SWAP","side":1}],"fills":[{"order_id":"id","quantity":"1","price":"100","fee":"0.1","timestamp_ms":99}]})
        self.write("state.json",envelope({"version":1,"sim":json.dumps(sim)}))
        s=snapshot(self.root,1001000)
        self.assertEqual(s["snapshot_consistency"],"verified")
        self.assertEqual(s["fills"],[])
        report["account"]["equity"]="999"
        self.write("report.json",report)
        s=snapshot(self.root,1001000)
        self.assertEqual(s["state"],"invalid")
        self.assertIsNone(s["fills"])
        self.assertIsNone(s["account"])
    def test_checksummed_but_invalid_report_rejected(self):
        self.report()
        report=json.loads((self.root/"report.json").read_text())
        report.update(snapshot_version=1,peak="100",fills=[])
        fill={"order_id":"a","instrument":"BTC","side":1,"quantity":"1","price":"100","fee":"0.1","timestamp_ms":99}
        for changes in ({"account":{}},{"peak":"99"},{"fills":[{**fill,"quantity":"-1"}]},
                        {"fills":[{**fill,"side":True}]},{"fills":[{**fill,"fee":"-1"}]},
                        {"fills":[{**fill,"order_id":""}]}):
            with self.subTest(changes=changes):
                invalid={**report,**changes}
                invalid["snapshot_sha256"]=envelope(invalid)["sha256"]
                self.write("report.json",invalid)
                self.assertEqual(snapshot(self.root,1001000)["state"],"invalid")
        self.write("state.json",envelope({"version":True,"sim":""}))
        self.assertEqual(snapshot(self.root,1001000)["checkpoint_state"],"invalid")
    def test_legacy_report_does_not_mix_checkpoint(self):
        self.report()
        sim=envelope({"version":1,"orders":[],"fills":[]})
        self.write("state.json",envelope({"version":1,"sim":json.dumps(sim)}))
        s=snapshot(self.root,1001000)
        self.assertEqual(s["snapshot_consistency"],"legacy_unverified")
        self.assertIsNone(s["fills"])
    def test_history_cannot_be_newer_than_observation(self):
        self.report()
        self.write("equity_history.json",[[999999,"100","100"],[1000001,"101","101"]])
        self.assertEqual(len(snapshot(self.root,1001000)["equity_history"]),1)

    def test_linked_report_detects_advanced_checkpoint(self):
        self.report()
        checkpoint=envelope({"version":1,"sim":json.dumps(envelope({"version":1,"orders":[],"fills":[]}))})
        self.write("state.json",checkpoint)
        report=json.loads((self.root/"report.json").read_text())
        report.update(snapshot_version=1,peak="100",fills=[],checkpoint_sha256=checkpoint["sha256"])
        report["snapshot_sha256"]=envelope(report)["sha256"]
        self.write("report.json",report)
        current=snapshot(self.root,1001000)
        self.assertTrue(current["checkpoint_match"])
        self.assertEqual(current["snapshot_consistency"],"verified")
        self.write("state.json",envelope({**checkpoint["state"],"peak":"101"}))
        advanced=snapshot(self.root,1001000)
        self.assertFalse(advanced["checkpoint_match"])
        self.assertEqual(advanced["snapshot_consistency"],"checkpoint_mismatch")
        self.assertEqual(advanced["fills"],[])
        self.assertEqual(advanced["checkpoint_state"],"checksum_ok")

    def test_segmented_checkpoint_verifies_head_and_preview(self):
        import sqlite3
        data=b'{"parent":null,"orders":[],"fills":[]}'
        head=hashlib.sha256(data).hexdigest()
        with sqlite3.connect(self.root/"state.json.history.sqlite") as db:
            db.execute("CREATE TABLE segments(digest TEXT PRIMARY KEY,payload BLOB)")
            db.execute("INSERT INTO segments VALUES (?,?)",(head,data))
        self.write("state.json",envelope({"version":2,"history_head":head,"history_preview":[]}))
        current=snapshot(self.root,1000000)
        self.assertEqual(current["checkpoint_state"],"checksum_ok")
        self.assertEqual(current["checkpoint_format"],2)
        with sqlite3.connect(self.root/"state.json.history.sqlite") as db:
            db.execute("UPDATE segments SET payload=?",(b"corrupt",))
        self.assertEqual(snapshot(self.root,1000000)["checkpoint_state"],"invalid")

    def test_invalid_equity_history_is_not_exposed(self):
        self.report()
        for history in ({}, [[-1,"100","100"]], [[True,"100","100"]],
                        [[1,"100","0"]], [[1,"101","100"]],
                        [[1,"100","100"],[1,"99","100"]],
                        [[2,"100","100"],[1,"99","100"]]):
            with self.subTest(history=history):
                self.write("equity_history.json",history)
                s=snapshot(self.root,1001000)
                self.assertIsNone(s["equity_history"])
                self.assertEqual(s["state"],"fresh")
        self.write("equity_history.json",[[1,"-1","100"],[2,"100","100"]])
        self.assertEqual(len(snapshot(self.root,1001000)["equity_history"]),2)
