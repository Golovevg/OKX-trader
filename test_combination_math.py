import unittest
from strategies import Signal
from combination_math import combine

class VotingTests(unittest.TestCase):
    def go(self, a,b,mode="AND",conflict="flat",weights=(1,1),threshold=.6):
        def seq(xs):return [Signal(i,x,2 if x else None) for i,x in enumerate(xs)]
        return [s.target for s in combine([seq(a),seq(b)],weights,mode,threshold,conflict)]
    def test_and(self):self.assertEqual(self.go([1,1,-1],[1,0,-1]),[1,0,-1])
    def test_or(self):self.assertEqual(self.go([1,0,1],[0,-1,-1],"OR"),[1,-1,0])
    def test_weighted(self):self.assertEqual(self.go([1,1,-1],[0,-1,1],"weighted",weights=(4,1)),[1,1,-1])
    def test_hold(self):self.assertEqual(self.go([1,1,0],[1,-1,0],"OR","hold"),[1,1,0])
    def test_no_initial_hold(self):self.assertEqual(self.go([1],[-1],"OR","hold"),[0])
    def test_prefix(self):
        for mode in ("AND","OR","weighted"):
            self.assertEqual(self.go([1,-1],[1,1],mode),self.go([1,-1,1],[1,1,0],mode)[:2])
    def test_invalid(self):
        with self.assertRaises(ValueError):combine([[Signal(1,1,2)],[Signal(2,1,2)]],[1,1],"OR",.6,"flat")
