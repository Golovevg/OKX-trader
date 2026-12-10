import unittest
from parameter_grid import expand
class GridTests(unittest.TestCase):
    def test_cartesian(self):
        c=expand("momentum",["5m","15m"],{"momentum":{"lookback":{"start":10,"end":20,"step":5},"atr_mult":{"start":1,"end":2,"step":1}}})
        self.assertEqual(len(c),12)
        self.assertEqual({x[0]["params"]["lookback"] for x in c},{10,15,20})
    def test_cap(self):
        with self.assertRaises(ValueError):expand("momentum",["5m"],{"momentum":{"lookback":{"start":1,"end":65,"step":1}}})
    def test_integer(self):
        with self.assertRaises(ValueError):expand("momentum",["5m"],{"momentum":{"lookback":{"start":1,"end":3,"step":.5}}})
    def test_invalid_relation(self):
        with self.assertRaises(ValueError):expand("ema_trend",["5m"],{"ema_trend":{"fast":{"start":200,"end":201,"step":1}}})
