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
        return [dict(instId='BTC',ts=str(self.now),bidPx='99',askPx='100',bidSz='1',askSz='1')]
    def test_poll(self):
        self.assertIsNone(self.c.step()['error']); self.assertEqual(self.rt.sim.last['BTC'],self.now)
        self.assertIsNone(self.c.step()['error'])
    def test_failure(self):
        self.c.get=lambda *a: (_ for _ in ()).throw(OSError('offline'))
        self.assertTrue(self.c.step()['halted']); self.assertFalse(self.rt.sim.last)

    def test_history_paginates_beyond_300(self):
        self.now=401*300000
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
            return [dict(instId='BTC',ts=str(initial),bidPx='99',askPx='100',bidSz='1',askSz='1')]
        self.c.get=get
        self.assertTrue(self.c.step()['halted'])
