import unittest
from threading import Event
import test_paper_cycle as base

class PollIsolation(unittest.TestCase):
    def test_slow_peer_does_not_delay_tick(self):
        fixture=base.CycleTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        c=fixture.c; c.specs['ETH']=c.specs['BTC']; ticked=Event(); old=c.runtime.tick
        def tick(*args,**kwargs):
            result=old(*args,**kwargs); ticked.set(); return result
        c.runtime.tick=tick
        def get(path,args):
            if args['instId']=='ETH':
                if not ticked.wait(2): raise AssertionError('BTC blocked by ETH')
                raise OSError('ETH unavailable')
            return fixture.get(path,args)
        c.get=get; report=c.step()
        self.assertIn('ETH unavailable',report['error']); self.assertNotIn('AssertionError',report['error'])
        self.assertTrue(report['halted']); self.assertTrue(ticked.is_set())
