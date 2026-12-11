import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from decimal import Decimal as D
from multi_runtime import MultiRuntime
from strategy_router import Rule, Quote
from paper_cycle import PaperCycle
class Store:
    def status(self): return dict(mode='research',paused=False)
class CycleTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory(); self.addCleanup(t.cleanup); p=Path(t.name)
        self.rt=MultiRuntime(p/'state',Store(),D(10000)); self.now=61*300000
        self.c=PaperCycle(self.rt,[Rule('BTC','momentum',300000)],{'BTC':Quote(0,D(1),D(1),'crypto',D(1),D(1),D(1),D(1))},p/'report',self.get,lambda:self.now)
    def get(self,path,params):
        if path.endswith('candles'): return [[str(i),'100','101','99','100','1','1','1','1'] for i in range(0,61*300000,300000)]
        return [dict(instId='BTC',ts=str(self.now),bids=[['99','1','0','1']],asks=[['100','1','0','1']])]
    def test_poll(self):
        self.assertIsNone(self.c.step()['error']); self.assertEqual(self.rt.sim.last['BTC'],self.now)
        self.assertIsNone(self.c.step()['error'])
    def test_failure(self):
        self.c.get=lambda *a: (_ for _ in ()).throw(OSError('offline'))
        self.assertTrue(self.c.step()['halted']); self.assertFalse(self.rt.sim.last)

    def test_history_paginates_beyond_300(self):
        # Three pages may return 500 bars: keep synthetic exchange timestamps nonnegative.
        self.now=501*300000
        calls=[]
        def get(path,params):
            calls.append((path,params))
            end=int(params.get('after',self.now))
            count=100 if 'after' in params else 300
            return [[str(i),'100','101','99','100','1','1','1','1']
                    for i in range(end-count*300000,end,300000)]
        self.c.get=get
        rows=self.c.history('BTC',300000,401)
        self.assertGreaterEqual(len(rows),401)
        self.assertEqual(int(rows[-1][0])+300000,self.now)
        self.assertEqual(len(calls),3)
    def test_history_missing_latest_rejected(self):
        self.c.get=lambda path,params:self.get(path,params)[:-1]
        with self.assertRaises(ValueError):
            self.c.history('BTC',300000,60)
    def test_slow_history_refreshes_quote(self):
        calls=[]
        def get(path,params):
            if path.endswith('candles'):
                self.now+=16000
                return self.get(path,params)
            calls.append(self.now)
            return self.get(path,params)
        self.c.get=get
        self.assertIsNone(self.c.step()['error'])
        self.assertEqual(len(calls),2)
        self.assertEqual(self.rt.sim.last['BTC'],self.now)
    def test_stale_refreshed_quote_halts(self):
        initial=self.now
        def get(path,params):
            if path.endswith('candles'):
                self.now+=16000
                return self.get(path,params)
            return [dict(instId='BTC',ts=str(initial),bids=[['99','1','0','1']],asks=[['100','1','0','1']])]
        self.c.get=get
        self.assertTrue(self.c.step()['halted'])

    def test_book_depth_reaches_runtime(self):
        from unittest.mock import patch
        from dataclasses import replace
        self.c.specs['BTC']=replace(self.c.specs['BTC'],base_per_lot=D('.1'))
        old=self.c.get
        def get(path,params):
            if path.endswith('books'):
                self.assertEqual(params,{'instId':'BTC','sz':'20'})
                return [dict(ts=str(self.now),bids=[['99','2','0','1'],['98','3','0','1']],asks=[['100','4','0','1'],['101','5','0','1']])]
            return old(path,params)
        self.c.get=get
        with patch.object(self.rt,'tick',wraps=self.rt.tick) as tick:
            self.assertIsNone(self.c.step()['error'])
            self.assertEqual(tick.call_args.kwargs['book'],(((D(99),D('.2')),(D(98),D('.3'))),((D(100),D('.4')),(D(101),D('.5')))))
    def test_fractional_book_timestamp_halts_without_tick(self):
        self.c.get=lambda path,params:[dict(ts=self.now+0.5,bids=[['99','1','0','1']],asks=[['100','1','0','1']])]
        self.assertTrue(self.c.step()['halted'])
        self.assertFalse(self.rt.sim.last)

    def test_bad_book_halts_without_tick(self):
        self.c.get=lambda path,params:[dict(ts=str(self.now),bids=[['101','1','0','1']],asks=[['100','1','0','1']])]
        self.assertTrue(self.c.step()['halted'])
        self.assertFalse(self.rt.sim.last)

    def test_report_references_committed_checkpoint(self):
        import json
        report=self.c.step()
        checkpoint=json.loads(self.rt.path.read_bytes())
        self.assertEqual(report['checkpoint_sha256'],checkpoint['sha256'])
        self.rt.tick('BTC',self.now+1,D(99),D(100),D(1))
        self.assertNotEqual(report['checkpoint_sha256'],json.loads(self.rt.path.read_bytes())['sha256'])
        updated=self.c.write_report(None)
        self.assertEqual(updated['checkpoint_sha256'],json.loads(self.rt.path.read_bytes())['sha256'])

    def test_market_observation_does_not_infer_freshness_from_control_report(self):
        self.assertEqual(self.c.market_observation()['state'],'unknown')
        self.c.write_report(None)
        self.assertEqual(self.c.market_observation()['state'],'unknown')
        self.c.step()
        m=self.c.market_observation()
        self.assertEqual(m['state'],'book_observed')
        self.assertEqual(m['fresh'],1)
        self.now+=self.rt.risk.limits.max_age_ms+1
        self.c.write_report(None)
        self.assertEqual(self.c.market_observation()['state'],'book_stale')
        self.c.get=lambda *a: (_ for _ in ()).throw(OSError('offline'))
        self.c.step()
        self.assertEqual(self.c.market_observation()['state'],'book_poll_error')
