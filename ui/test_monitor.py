import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from monitor import history, START, END, EXPECTED

class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.stem=self.root/"BTC-USDT-SWAP_5m"
    def tearDown(self):
        self.temp.cleanup()
    def test_unknown(self):
        h=history(self.root)
        self.assertEqual(len(h["items"]),14)
        self.assertEqual(h["expected_rows"],2943360)
        self.assertEqual(h["known_instruments"],0)
        self.assertIsNone(h["items"][0]["rows"])
    def checkpoint(self,inst="BTC-USDT-SWAP"):
        with sqlite3.connect(str(self.stem)+".csv.sqlite") as c:
            c.execute("CREATE TABLE state (id TEXT,cursor INTEGER)")
            c.execute("CREATE TABLE candles (ts INTEGER PRIMARY KEY,row TEXT)")
            c.execute("INSERT INTO state VALUES (?,?)",(json.dumps([inst,"5m",START,END]),END))
            c.execute("INSERT INTO candles VALUES (?,?)",(START,"[]"))
    def test_checkpoint(self):
        self.checkpoint()
        h=history(self.root)
        self.assertEqual(h["observed_rows"],1)
        self.assertEqual(h["known_instruments"],1)
        self.assertEqual(h["items"][0]["state"],"checkpoint")
    def test_wrong_identity(self):
        self.checkpoint("ETH-USDT-SWAP")
        self.assertEqual(history(self.root)["items"][0]["state"],"invalid")
    def test_quality(self):
        Path(str(self.stem)+".quality.json").write_text(json.dumps(dict(instrument="BTC-USDT-SWAP",bar="5m",start=START,end=END,rows=EXPECTED,expected=EXPECTED,missing=0,complete=True)))
        Path(str(self.stem)+".csv").touch()
        h=history(self.root)
        self.assertEqual(h["reported_complete"],1)
        self.assertFalse(h["items"][0]["quality_verified"])
    def test_incomplete_export(self):
        Path(str(self.stem)+".quality.json").write_text(json.dumps(dict(instrument="BTC-USDT-SWAP",bar="5m",start=START,end=END,rows=EXPECTED,expected=EXPECTED,missing=0,complete=True)))
        self.assertEqual(history(self.root)["reported_complete"],0)

    def test_queue_database_unavailable(self):
        from unittest.mock import patch
        from operational_reports import queue_report
        with patch('operational_reports.db',side_effect=sqlite3.OperationalError('unavailable')):
            self.assertEqual(queue_report()['state'],'unavailable')
    def test_future_heartbeat_invalid(self):
        from unittest.mock import patch
        from operational_reports import queue_report
        import os,time
        path=self.root/'.heartbeat'; path.touch()
        t=time.time()+3600; os.utime(path,(t,t))
        with patch.dict(os.environ,{'OKX_UI_DB':str(self.root/'ui.sqlite'),'OKX_RESEARCH_RESULTS':str(self.root)}):
            result=queue_report()
        self.assertEqual(result['state'],'invalid')
        self.assertIsNone(result['heartbeat_age_seconds'])

    def test_observation_consistency_and_checkpoint(self):
        from monitor import engine_observation
        s=dict(state='fresh',halted=False,error_present=False,paused=False,checkpoint_state='checksum_ok',timestamp=1000,age_seconds=1,snapshot_consistency='verified',checkpoint_match=True)
        for changes,expected in [({},'recent_report'),({'paused':True},'paused'),({'snapshot_consistency':'legacy_unverified'},'unverified_report'),({'checkpoint_match':None},'unverified_report'),({'checkpoint_match':False},'checkpoint_mismatch'),({'checkpoint_state':'unknown'},'checkpoint_unavailable'),({'checkpoint_state':'invalid'},'invalid'),({'halted':True,'snapshot_consistency':'legacy_unverified'},'halted'),({'state':'stale'},'stale')]:
            with self.subTest(expected=expected):
                o=engine_observation({**s,**changes})
                self.assertEqual(o['state'],expected)
                self.assertFalse(o['liveness_verified'])

    def test_authenticated_process_separate_from_report(self):
        from monitor import engine_observation
        s=dict(state='fresh',halted=False,error_present=False,paused=False,checkpoint_state='checksum_ok',timestamp=1000,age_seconds=1,snapshot_consistency='verified',checkpoint_match=True)
        b=dict(mode='offline_paper',live_trading=False,paused=False,halted=False,worker_alive=True,shutdown_requested=False,error_present=False,cycle_in_progress=False,cycle_elapsed_ms=None,last_cycle_age_ms=1000,last_cycle_duration_ms=25,interval_ms=5000)
        for changes,expected in [({},'responding'),({'worker_alive':False},'worker_stopped'),({'shutdown_requested':True},'shutdown_requested'),({'halted':True},'risk_halted'),({'archive_ok':False},'archive_unavailable'),({'error_present':True},'worker_error'),({'last_cycle_age_ms':None,'last_cycle_duration_ms':None},'awaiting_first_cycle'),({'paused':True},'report_disagreement'),({'worker_alive':'true'},'invalid_bridge'),({'cycle_in_progress':True},'invalid_bridge'),({'interval_ms':True},'invalid_bridge')]:
            with self.subTest(expected=expected):
                o=engine_observation(s,{**b,**changes})
                self.assertEqual(o['process_state'],expected)
                self.assertEqual(o['report_state'],'recent_report')
                self.assertEqual(o['liveness_verified'],expected!='invalid_bridge')
        self.assertEqual(engine_observation(s,None,'bridge_unconfirmed')['process_state'],'bridge_unconfirmed')
        self.assertEqual(engine_observation({**s,'state':'stale'},b)['report_state'],'stale')

    def test_performance_validation_does_not_invent_unavailable_metrics(self):
        from monitor import validated_performance
        p=dict(window=256,checkpoint_successes=3,checkpoint_failures=1,checkpoint_samples=3,checkpoint_p95_ms=2.5,checkpoint_bytes=1234,process_sample_age_ms=100,process=dict(cpu_seconds=2.0,peak_rss_bytes=20000000,rss_bytes=None,write_bytes=None,output_blocks=10,cpu_percent_one_core=None,write_bytes_per_second=None))
        v=validated_performance(p)
        self.assertIsNone(v['process']['rss_bytes'])
        self.assertIsNone(v['process']['write_bytes'])
        self.assertEqual(v['checkpoint_bytes'],1234)
        for changes in ({'checkpoint_samples':4},{'checkpoint_p95_ms':float('nan')},{'checkpoint_bytes':True},{'process':dict(cpu_seconds=-1)},{'process':dict(cpu_seconds=10**1000)}):
            self.assertIsNone(validated_performance({**p,**changes}))

    def test_market_observation_validation_rejects_false_freshness(self):
        from monitor import validated_market
        m=dict(state='book_observed',expected=2,observed=2,fresh=2,errors=0,oldest_age_ms=20,max_age_ms=100)
        self.assertEqual(validated_market(m),m)
        for changes in ({'fresh':1},{'oldest_age_ms':101},{'errors':1},{'expected':True},{'observed':3}):
            self.assertIsNone(validated_market({**m,**changes}))
        self.assertIsNone(validated_market(None))
