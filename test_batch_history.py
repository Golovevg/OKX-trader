import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from batch_history import run_batch

class BatchTests(unittest.TestCase):
    def test_partial_failure_continues(self):
        calls=[]
        def runner(args,check):
            calls.append(args); return SimpleNamespace(returncode=2 if len(calls)==1 else 0)
        with tempfile.TemporaryDirectory() as d:
            r=run_batch('2026-01-01','2026-01-02',d,assets=('BTC','ETH'),runner=runner)
            self.assertEqual(len(calls),4); self.assertFalse(r['complete'])
            self.assertEqual(r,json.loads((Path(d)/'batch_status.json').read_text()))
            self.assertEqual(len({a[-1] for a in calls}),4)
    def test_success(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(run_batch('2026-01-01','2026-01-02',d,assets=('BTC',),runner=lambda *a,**k:SimpleNamespace(returncode=0))['complete'])
    def test_bad_selection(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): run_batch('2026-01-01','2026-01-02',d,assets=('BTC','BTC'))
