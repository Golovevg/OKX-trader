import json
import tempfile
import unittest
from pathlib import Path
from analyst import analyze

class TestAnalyst(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'result.json'
        self.payload={'mode':'scenario_only','warnings':['unverified history'],'result':{'initial':'100','final':'90','max_dd':'.16','sharpe':None,'halted':True,'equity':[],'folds':[]}}
        self.path.write_text(json.dumps(self.payload))
    def test_rules(self):
        r=analyze(self.path); self.assertTrue(r['approval_required']); self.assertEqual(len(r['analysis']['findings']),3)
    def test_provider(self):
        class P:
            def analyze(self,m):
                assert set(m)=={'initial','final','return_pct','drawdown_pct','sharpe','halted'}
                return {'findings':['test'],'suggestions':[]}
        self.assertEqual(analyze(self.path,P())['analysis']['findings'],['test'])
    def test_reject_actions(self):
        class P:
            def analyze(self,m): return {'order': 'buy'}
        with self.assertRaises(ValueError): analyze(self.path,P())
    def test_reject_live(self):
        self.payload['mode']='live'; self.path.write_text(json.dumps(self.payload))
        with self.assertRaises(ValueError): analyze(self.path)
