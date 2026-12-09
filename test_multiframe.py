import unittest
from multiframe import aggregate, align, build_series, simulate_multiframe
from strategies import Signal
from test_portfolio import SPEC
from test_strategies import rows

class MultiFrameTests(unittest.TestCase):
    def test_aggregate(self):
        rr=rows([100,101,102,103,104,105,106]); a=aggregate(rr,'15m')
        self.assertEqual(len(a),2); self.assertEqual(float(a[0][4]),102)
    def test_partial_boundary(self):
        rr=rows([100]*9)[1:-1]; a=aggregate(rr,'15m'); self.assertEqual(len(a),1)
    def test_missing(self):
        rr=rows([100]*9); del rr[4]
        with self.assertRaises(ValueError): aggregate(rr,'15m')
    def test_close_only(self):
        rr=rows([100]*6); t=int(rr[0][0]); aligned=align(rr,[Signal(t,1,1)],'15m')
        self.assertEqual([x.target for x in aligned],[0,0,1,1,1,1])
    def test_prefix_independent(self):
        rr=rows([100+i for i in range(90)]); cfg={('15m','momentum'):{'lookback':2,'atr_n':2}}
        a=build_series(SPEC,rr,[0]*90,cfg); b=build_series(SPEC,rr[:43],[0]*43,cfg)
        self.assertEqual(a.signals['15m:momentum'][:43],b.signals['15m:momentum'])
    def test_shared_capital(self):
        rr=rows([100+i*.2 for i in range(90)]); cfg={(b,'momentum'):{'lookback':2,'atr_n':2} for b in ('5m','15m')}
        s=build_series(SPEC,rr,[0]*90,cfg); r=simulate_multiframe({'A':s,'B':s})
        self.assertTrue(r['trades']); self.assertAlmostEqual(r['final']-100,sum(t['net'] for t in r['trades']))
    def test_all_frames(self):
        rr=rows([100]*288); self.assertEqual([len(aggregate(rr,b)) for b in ('5m','15m','1H','4H','1Dutc')],[288,96,24,6,1])
