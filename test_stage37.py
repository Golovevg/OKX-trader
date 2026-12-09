from test_multi_runtime import MultiTests, MultiRuntime, D
from test_paper_cycle import CycleTests
import unittest
class RecoveryRegression(MultiTests):
    def test_recovered_exit(self):
        self.enter(); self.r.persist(); self.p.write_bytes(b'broken')
        r=MultiRuntime(self.p,self.store,D(10000))
        r.tick('BTC',2,D(99),D(100),D(100)); r.tick('BTC',3,D(99),D(100),D(100))
        self.assertNotIn('BTC',r.meta); self.assertTrue(r.risk.halted)
        self.assertFalse(r.submit(self.req('X'),D(120),3).accepted)
    def test_partial_exit_restart(self):
        self.enter(); self.r.tick('BTC',2,D(120),D(121),D(100)); self.r.tick('BTC',3,D(119),D(120),D(1))
        r=MultiRuntime(self.p,self.store,D(10000)); r.tick('BTC',4,D(119),D(120),D(100)); r.tick('BTC',5,D(119),D(120),D(100)); self.assertNotIn('BTC',r.meta)
class PollRegression(CycleTests):
    def test_candle_failure_keeps_quotes(self):
        old=self.c.get
        def get(path,args):
            if path.endswith('candles'): raise OSError('candles')
            return old(path,args)
        self.c.get=get; self.assertTrue(self.c.step()['halted']); self.assertEqual(self.rt.sim.last['BTC'],self.now)
