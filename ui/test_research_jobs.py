import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from experiments import Experiment,save_experiment
from research_jobs import enqueue,jobs,claim,finish,manifest_for,cancel,retry,recover,checkpoint,Cancelled,events

class ResearchJobsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        env=patch.dict(os.environ,{"OKX_UI_DB":str(self.root/"db.sqlite"),"OKX_RESEARCH_INPUTS":str(self.root),"OKX_RESEARCH_RESULTS":str(self.root/"results")})
        env.start();self.addCleanup(env.stop)
        self.plan=save_experiment(Experiment(name="scenario",strategy="momentum",assets=["BTC"],timeframes=["5m"],markets=["MARGIN"],risks_pct=[0.5]))
        self.config={"instruments":{"BTC-USDT":{"spec":{"market":"margin","group":"crypto","leverage":"1","fee":"0.001","slippage":"0.001","lot_step":"0.001","min_lots":"0.001","base_per_lot":"1"},"candles":"candles.csv","borrow_per_bar":"0.000001"}}}
    def prepare(self):
        (self.root/"candles.csv").touch()
        (self.root/"scenario.json").write_text(json.dumps(self.config))
    def test_missing_inputs(self):
        with self.assertRaises(ValueError):enqueue(self.plan["id"])
    def test_queue(self):
        self.prepare()
        j=enqueue(self.plan["id"])
        self.assertEqual(claim(),j["id"])
        self.assertIsNone(claim())
        finish(j["id"],"failed","test")
        self.assertEqual(jobs()[0]["status"],"failed")
    def test_holdout(self):
        self.prepare()
        m=manifest_for(self.plan)
        self.assertEqual(m["end"],self.plan["holdout_start"])
        self.assertEqual(m["settings"]["train"]+m["settings"]["warmup"],266*288)
    def test_path_escape(self):
        self.prepare()
        self.config["instruments"]["BTC-USDT"]["candles"]="/etc/passwd"
        (self.root/"scenario.json").write_text(json.dumps(self.config))
        with self.assertRaises(ValueError):enqueue(self.plan["id"])
    def test_multi_risk_rejected(self):
        self.prepare()
        with self.assertRaises(ValueError):manifest_for({**self.plan,"risks_pct":[0.5,1]})

    def test_batch(self):
        self.prepare()
        p=save_experiment(Experiment(name="batch",strategy="momentum",assets=["BTC"],timeframes=["5m"],markets=["MARGIN"],risks_pct=[0.25,0.5,1,1.5,2]))
        j=enqueue(p["id"])
        self.assertEqual(len(j["job_ids"]),5)
        risks={json.loads((self.root/"results"/i/"manifest.json").read_text())["limits"]["risk"] for i in j["job_ids"]}
        self.assertEqual({float(v) for v in risks},{.0025,.005,.01,.015,.02})

    def test_scale_all(self):
        self.prepare()
        from copy import deepcopy
        assets=["BTC","ETH","SOL","BNB","XRP","DOT","LINK"]
        for a in assets:
            for market in ("SWAP","MARGIN"):
                e=deepcopy(self.config["instruments"]["BTC-USDT"])
                if market=="SWAP":
                    e["spec"]["market"]="swap"
                    e.update(funding="candles.csv",calendar="candles.csv")
                self.config["instruments"][a+"-USDT"+("-SWAP" if market=="SWAP" else "")]=e
        (self.root/"scenario.json").write_text(json.dumps(self.config))
        p=save_experiment(Experiment(name="all",strategy="all",assets=assets,markets=["SWAP","MARGIN"],timeframes=["5m","15m","1H","4H","1Dutc"]))
        j=enqueue(p["id"])
        self.assertEqual(len(j["job_ids"]),70)
        self.assertEqual(len({x["instruments"][0] for x in jobs()}),14)
    def test_cancel_retry(self):
        self.prepare()
        ident=enqueue(self.plan["id"])["id"]
        self.assertEqual(cancel(ident)["status"],"cancelled")
        new=retry(ident)["id"]
        self.assertNotEqual(new,ident)
        self.assertEqual(claim(),new)
        checkpoint(new,1,3,"training")
        self.assertEqual(cancel(new)["status"],"cancelling")
        with self.assertRaises(Cancelled):checkpoint(new,2,3,"training")
        finish(new,"cancelled")
        self.assertEqual(events(new)[-1]["status"],"cancelled")
    def test_recover(self):
        self.prepare()
        ident=enqueue(self.plan["id"])["id"]
        self.assertEqual(claim(),ident)
        recover()
        self.assertEqual(jobs()[0]["status"],"interrupted")
        self.assertIsNone(claim())
        self.assertEqual(retry(ident)["status"],"queued")


    def test_batch_rollback_removes_only_new_directories(self):
        self.prepare()
        p=save_experiment(Experiment(name="rollback",strategy="momentum",assets=["BTC"],timeframes=["5m"],markets=["MARGIN"],risks_pct=[0.5,1]))
        existing=enqueue(self.plan["id"])["id"]
        root=self.root/"results"
        from research_jobs import event
        def fail_second(c, ident, status, detail=None):
            event(c,ident,status,detail)
            if c.execute("SELECT COUNT(*) FROM research_jobs").fetchone()[0]==3:
                raise RuntimeError("injected queue failure")
        with patch("research_jobs.event",side_effect=fail_second):
            with self.assertRaises(RuntimeError):enqueue(p["id"])
        self.assertEqual({x["id"] for x in jobs()},{existing})
        self.assertEqual({x.name for x in root.iterdir()},{existing})

    def test_retry_rollback_removes_new_directory(self):
        self.prepare()
        ident=enqueue(self.plan["id"])["id"]
        cancel(ident)
        with patch("research_jobs.event",side_effect=RuntimeError("injected event failure")):
            with self.assertRaises(RuntimeError):retry(ident)
        self.assertEqual({x["id"] for x in jobs()},{ident})
        self.assertEqual({x.name for x in (self.root/"results").iterdir()},{ident})

    def test_recover_orphan_manifest(self):
        self.prepare()
        ident=enqueue(self.plan["id"])["id"]
        root=self.root/"results"
        orphan=root/("a"*32)
        orphan.mkdir()
        (orphan/"manifest.json").write_text("{}")
        unknown=root/("b"*32)
        unknown.mkdir()
        (unknown/"result.json").write_text("{}")
        recover()
        self.assertFalse(orphan.exists())
        self.assertTrue((root/ident/"manifest.json").is_file())
        self.assertTrue((unknown/"result.json").is_file())

    def test_joint_risk_uses_one_capital_per_risk_level(self):
        from copy import deepcopy
        self.prepare()
        for asset in ('ETH','SOL'):
            self.config['instruments'][asset+'-USDT']=deepcopy(self.config['instruments']['BTC-USDT'])
        (self.root/'scenario.json').write_text(json.dumps(self.config))
        p=save_experiment(Experiment(name='joint',strategy='momentum',assets=['BTC','ETH','SOL'],markets=['MARGIN'],timeframes=['5m'],risks_pct=[0.5,1],joint_risk=True))
        result=enqueue(p['id'])
        self.assertEqual(len(result['job_ids']),2)
        for ident in result['job_ids']:
            m=json.loads((self.root/'results'/ident/'manifest.json').read_text())
            self.assertEqual(set(m['instruments']),{'BTC-USDT','ETH-USDT','SOL-USDT'})
            self.assertEqual(float(m['settings']['initial']),100)
            self.assertEqual(m['limits']['total_risk'],'0.02')
    def test_joint_risk_rejects_duplicate_spot_book(self):
        with self.assertRaises(ValueError):
            Experiment(name='duplicate',strategy='momentum',assets=['BTC'],markets=['SPOT','MARGIN'],timeframes=['5m'],joint_risk=True)

    def test_durable_holdout_seal_blocks_retry_despite_changed_manifest(self):
        from contextlib import closing
        from research_jobs import db
        self.prepare()
        for table in ("evaluation_seals","holdout_windows"):
            with self.subTest(table=table):
                ident=enqueue(self.plan["id"])["id"]
                cancel(ident)
                with closing(db()) as c,c:
                    if table=="evaluation_seals":
                        c.execute("CREATE TABLE IF NOT EXISTS evaluation_seals (lock_hash TEXT PRIMARY KEY, job_id TEXT NOT NULL)")
                        c.execute("INSERT INTO evaluation_seals VALUES (?,?)",("a"*64,ident))
                    else:
                        c.execute("CREATE TABLE IF NOT EXISTS holdout_windows (instrument TEXT NOT NULL,start_ms INTEGER NOT NULL,end_ms INTEGER NOT NULL,job_id TEXT NOT NULL,PRIMARY KEY(instrument,start_ms,end_ms))")
                        c.execute("INSERT INTO holdout_windows VALUES (?,?,?,?)",("BTC-USDT",1,2,ident))
                manifest=self.root/"results"/ident/"manifest.json"
                self.assertNotIn("evaluation",json.loads(manifest.read_text()))
                before={p.name for p in (self.root/"results").iterdir()}
                with self.assertRaisesRegex(ValueError,"Holdout cannot be retried"):
                    retry(ident)
                self.assertEqual({p.name for p in (self.root/"results").iterdir()},before)
                self.assertEqual(next(j["status"] for j in jobs() if j["id"]==ident),"cancelled")

    def test_verified_result_rejects_changed_bytes(self):
        import hashlib
        from research_jobs import verified_result,job_dir
        self.prepare()
        ident=enqueue(self.plan['id'])['id']
        path=job_dir()/ident/'result.json'
        raw=b'{"mode":"scenario_only","final":"100"}'
        path.write_bytes(raw)
        summary={'result_sha256':hashlib.sha256(raw).hexdigest()}
        self.assertEqual(verified_result(ident,summary),json.loads(raw))
        path.write_bytes(b'{"mode":"scenario_only","final":"200"}')
        with self.assertRaisesRegex(ValueError,'integrity mismatch'):
            verified_result(ident,summary)
