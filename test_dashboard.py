import unittest
from dashboard import summarize,read_result
from tempfile import TemporaryDirectory
from pathlib import Path
import json

def fixture():
    return {'mode':'scenario_only','warnings':['synthetic'],'result':{'initial':'100','final':'110','max_dd':'.15','sharpe':1.2,'halted':False,'equity':[[0,'100'],[300000,'110']],'folds':[{'test_start':0,'selected':None,'out_of_sample':None}]}}
class DashboardTest(unittest.TestCase):
    def test_summary(self):
        s=summarize(fixture()); self.assertEqual(s['return_pct'],10); self.assertEqual(s['drawdown_pct'],15); self.assertEqual(len(s['curve']),2)
    def test_mode(self):
        p=fixture();p['mode']='live'
        with self.assertRaises(ValueError): summarize(p)
    def test_nonfinite(self):
        p=fixture();p['result']['final']='NaN'
        with self.assertRaises(ValueError): summarize(p)
    def test_order(self):
        p=fixture();p['result']['equity'].reverse()
        with self.assertRaises(ValueError): summarize(p)
    def test_read(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'result.json';p.write_text(json.dumps(fixture())); self.assertEqual(read_result(p)['final'],110)
            with self.assertRaises(ValueError): read_result(p,max_bytes=1)
