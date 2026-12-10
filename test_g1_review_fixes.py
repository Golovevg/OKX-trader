import unittest
from decimal import Decimal as D
from tempfile import TemporaryDirectory
from pathlib import Path
import sqlite3
from position_ledger import Ledger
from execution_sim import Order,Fill
from portfolio_walkforward_v3 import daily_sharpe
from deployment_diagnostics import inspect_db

class ReviewFixes(unittest.TestCase):
    def test_overfill(self):
        l=Ledger(D(100));o=Order("a","BTC",1,D(1),0)
        l.apply(o,Fill("a",D(".75"),D(10),D(0),1))
        with self.assertRaises(ValueError):l.apply(o,Fill("a",D(".5"),D(10),D(0),2))
        self.assertEqual(l.positions["BTC"].quantity,D(".75"))
    def test_first_complete_day(self):
        from statistics import mean,stdev
        from math import sqrt
        curve=[(i*86400000,D(v)) for i,v in enumerate((110,99,108.9))]
        returns=[.1,-.1,.1]
        self.assertAlmostEqual(daily_sharpe(curve,D(100),step=86400000),mean(returns)/stdev(returns)*sqrt(365))
    def test_missing_schema(self):
        with TemporaryDirectory() as t:
            p=Path(t)/"db";c=sqlite3.connect(p);c.execute("CREATE TABLE unrelated(id)");c.close()
            self.assertEqual(inspect_db(p)["state"],"schema_incomplete")
