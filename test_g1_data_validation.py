import unittest
from okx_data import validate

class DataValidation(unittest.TestCase):
    def test_nonfinite_candle_fields(self):
        for i in range(1,8):
            row=["0","100","100","100","100","1","1","1","1"]
            row[i]="Infinity"
            with self.assertRaises(ValueError):validate([row],"5m",0,300000)
    def test_bad_width(self):
        with self.assertRaises(ValueError):validate([["0","100","100","100","100","1","1","1","1","extra"]],"5m",0,300000)
